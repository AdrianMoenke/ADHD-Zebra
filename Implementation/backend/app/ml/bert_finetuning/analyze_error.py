import pandas as pd
import torch
import glob
import os
import seaborn as sns
import matplotlib.pyplot as plt
from sklearn.metrics import confusion_matrix, classification_report
from sklearn.model_selection import train_test_split
from transformers import BertTokenizer, BertForSequenceClassification, Trainer
from torch.utils.data import Dataset


class GermanCommentsDataset(Dataset):
    """Dataset for German ADHD-related comments, consistent with training."""

    def __init__(self, texts, labels, tokenizer, max_len: int = 128):
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_len = max_len

    def __len__(self):
        return len(self.texts)

    def __getitem__(self, item):
        text = str(self.texts[item])
        label = self.labels[item]

        encoding = self.tokenizer.encode_plus(
            text,
            add_special_tokens=True,
            max_length=self.max_len,
            return_token_type_ids=False,
            padding="max_length",
            truncation=True,
            return_attention_mask=True,
            return_tensors="pt",
        )

        return {
            "input_ids": encoding["input_ids"].flatten(),
            "attention_mask": encoding["attention_mask"].flatten(),
            "labels": torch.tensor(label, dtype=torch.long),
        }


if __name__ == "__main__":
    # Select device
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # Load and merge CSVs
    data_path = os.path.join("data", "*.csv")
    csv_files = glob.glob(data_path)

    if not csv_files:
        print("Error: No CSV files found in ./data")
        exit()

    df_list = [pd.read_csv(f) for f in csv_files]
    df = pd.concat(df_list, ignore_index=True)

    df.columns = [c.strip() for c in df.columns]
    if "number" in df.columns:
        df.rename(columns={"number": "label"}, inplace=True)

    df.dropna(subset=["text", "label"], inplace=True)
    df["label"] = df["label"].astype(int)

    # Use same split as training (same random_state)
    _, val_texts, _, val_labels = train_test_split(
        df["text"].tolist(),
        df["label"].tolist(),
        test_size=0.2,
        random_state=42,
    )

    # Load fine-tuned model and tokenizer
    model_path = "gbert_adhd_finetuned"
    print(f"Loading fine-tuned model from: {model_path} ...")
    try:
        tokenizer = BertTokenizer.from_pretrained(model_path)
        model = BertForSequenceClassification.from_pretrained(model_path)
        model.to(device)
    except Exception as e:
        print(f"Failed to load model: {e}")
        exit()

    # Predict on validation set
    print("Running evaluation on validation set...")
    val_dataset = GermanCommentsDataset(val_texts, val_labels, tokenizer)
    trainer = Trainer(model=model)
    preds_output = trainer.predict(val_dataset)

    y_preds = preds_output.predictions.argmax(-1)
    y_true = preds_output.label_ids

    # Text report
    print("\n" + "=" * 40)
    print("Classification Report")
    print("=" * 40)
    target_names = ["Kompetenz (0)", "Subklinisch (1)", "Klinisch (2)"]
    print(classification_report(y_true, y_preds, target_names=target_names))

    # Confusion matrix
    print("\nPlotting confusion matrix...")
    cm = confusion_matrix(y_true, y_preds)

    plt.figure(figsize=(8, 6))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=target_names,
        yticklabels=target_names,
    )
    plt.xlabel("Predicted label")
    plt.ylabel("True label")
    plt.title("Confusion Matrix of Fine-tuned Model")
