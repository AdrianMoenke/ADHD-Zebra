"""
Fine-tune a German BERT model (deepset/gbert-base) for 4-way classification
of ADHD-related comments.

Pipeline:
1. Load and merge labeled CSV files from ./data
2. Clean data and split into train/validation sets
3. Tokenize texts with a BERT tokenizer
4. Define a Dataset wrapper for PyTorch
5. Use a custom Trainer with class-weighted cross-entropy loss
6. Track accuracy and macro/weighted F1 during evaluation
7. Save the fine-tuned model and tokenizer to disk
"""
import pandas as pd
import torch
import glob
import os
import numpy as np
from sklearn.utils.class_weight import compute_class_weight
from torch.utils.data import Dataset
from transformers import BertTokenizer, BertForSequenceClassification, Trainer, TrainingArguments
from sklearn.model_selection import train_test_split
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from torch import nn


# --- 1. Dataset definition ----------------------------------------------------
class GermanCommentsDataset(Dataset):
    """
    PyTorch Dataset for German ADHD-related comments.

    It:
    - stores raw texts and integer labels
    - tokenizes each text with a provided BERT tokenizer
    - returns input_ids, attention_mask and labels tensors for each sample
    """

    def __init__(self, texts, labels, tokenizer, max_len: int = 128):
        """
        Args:
            texts: List of raw comment strings.
            labels: List of integer labels (0, 1, 2, 3).
            tokenizer: A Hugging Face tokenizer instance.
            max_len: Maximum sequence length for padding/truncation.
        """
        self.texts = texts
        self.labels = labels
        self.tokenizer = tokenizer
        self.max_len = max_len

    def __len__(self):
        """Return the number of samples in the dataset."""
        return len(self.texts)

    def __getitem__(self, item):
        """
        Tokenize a single text sample and return model inputs.

        Returns:
            dict with:
              - input_ids: Token ids tensor of shape (max_len,)
              - attention_mask: Attention mask tensor of shape (max_len,)
              - labels: Label tensor (scalar)
        """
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


# --- 2. Metrics for evaluation -----------------------------------------------
def compute_metrics(pred):
    """
    Compute evaluation metrics for the Trainer.

    Returns:
        dict with:
          - accuracy
          - f1_macro: F1 averaged over classes (all classes weighted equally)
          - f1_weighted: F1 weighted by class frequency
          - precision_macro
          - recall_macro
    """
    labels = pred.label_ids
    preds = pred.predictions.argmax(-1)

    # Macro: each class has equal weight
    precision_macro, recall_macro, f1_macro, _ = precision_recall_fscore_support(
        labels, preds, average="macro", zero_division=0
    )

    # Weighted: classes are weighted by their frequency in the dataset
    precision_weighted, recall_weighted, f1_weighted, _ = precision_recall_fscore_support(
        labels, preds, average="weighted", zero_division=0
    )

    acc = accuracy_score(labels, preds)

    return {
        "accuracy": acc,
        "f1_macro": f1_macro,
        "f1_weighted": f1_weighted,
        "precision_macro": precision_macro,
        "recall_macro": recall_macro,
    }


if __name__ == "__main__":
    # --- 3. Device and data discovery ----------------------------------------
    # Automatically use GPU if available, otherwise fall back to CPU.
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Using device: {device}")

    # Look for all CSV files under ./data
    data_path = os.path.join("data", "*.csv")
    print(f"Looking for data files with pattern: {data_path}")

    csv_files = glob.glob(data_path)

    if not csv_files:
        print("Error: No .csv files found in the 'data' folder.")
        print(f"Current working directory: {os.getcwd()}")
        exit()

    print(f"Found {len(csv_files)} file(s): {[os.path.basename(f) for f in csv_files]}")

    # --- 4. Load and concatenate all CSVs ------------------------------------
    # Each CSV must contain columns 'text' and 'number' (label column).
    df_list = []
    for filename in csv_files:
        try:
            temp_df = pd.read_csv(filename)

            # Normalize column names by stripping whitespace.
            temp_df.columns = [c.strip() for c in temp_df.columns]

            # Require 'text' and 'number' columns.
            if "text" not in temp_df.columns or "number" not in temp_df.columns:
                print(f"Skipping file {filename}: missing 'text' or 'number' column")
                continue

            df_list.append(temp_df)
        except Exception as e:
            print(f"Error reading file {filename}: {e}")

    if df_list:
        df = pd.concat(df_list, ignore_index=True)
    else:
        print("No valid data loaded. Exiting.")
        exit()

    # --- 5. Clean and prepare the dataframe ----------------------------------
    # Standardize label column name and drop invalid rows.
    df.rename(columns={"number": "label"}, inplace=True)
    df.dropna(subset=["text", "label"], inplace=True)
    df["label"] = df["label"].astype(int)

    print(f"Total number of samples: {len(df)}")

    # Split into train and validation sets (80/20 split, fixed random seed).
    train_texts, val_texts, train_labels, val_labels = train_test_split(
        df["text"].tolist(), df["label"].tolist(), test_size=0.2, random_state=42
    )

    # --- 6. Load tokenizer and base model ------------------------------------
    model_name = "deepset/gbert-base"
    tokenizer = BertTokenizer.from_pretrained(model_name)

    train_dataset = GermanCommentsDataset(train_texts, train_labels, tokenizer)
    val_dataset = GermanCommentsDataset(val_texts, val_labels, tokenizer)

    # num_labels=4 because this is a 4-class classification problem (0/1/2/3).
    model = BertForSequenceClassification.from_pretrained(model_name, num_labels=4)
    model.to(device)


    classes = np.unique(train_labels)
    weights = compute_class_weight(class_weight='balanced', classes=classes, y=train_labels)


    class_weights = torch.tensor(weights, dtype=torch.float).to(device)

    print(f"Weight calculation: {class_weights}")

    # --- 7. Custom Trainer with weighted loss --------------------------------
    class CustomTrainer(Trainer):
        """
        Hugging Face Trainer subclass using class-weighted cross-entropy loss.

        This ensures that minority classes receive higher loss and thus
        more influence during training.
        """

        def compute_loss(self, model, inputs, return_outputs=False, num_items_in_batch=None):
            labels = inputs.get("labels")
            outputs = model(**inputs)
            logits = outputs.get("logits")

            loss_fct = nn.CrossEntropyLoss(weight=class_weights)
            loss = loss_fct(
                logits.view(-1, self.model.config.num_labels),
                labels.view(-1),
            )

            return (loss, outputs) if return_outputs else loss

    # --- 8. Training configuration -------------------------------------------
    training_args = TrainingArguments(
        output_dir="./results",          # Directory to store checkpoints and logs.
        num_train_epochs=3,              # Number of training epochs.

        per_device_train_batch_size=8,   # Batch size per device for training.
        per_device_eval_batch_size=16,   # Batch size per device for evaluation.
        logging_dir="./logs",            # Directory for TensorBoard logs.
        eval_strategy="epoch",           # Run evaluation at the end of each epoch.
        save_strategy="epoch",           # Save checkpoints at the end of each epoch.

        metric_for_best_model="f1_macro",  # Use macro F1 as selection metric.
        greater_is_better=True,            # Higher F1 is better.
        load_best_model_at_end=True,       # Restore best checkpoint at the end.
    )

    trainer = CustomTrainer(
        model=model,
        args=training_args,
        train_dataset=train_dataset,
        eval_dataset=val_dataset,
        compute_metrics=compute_metrics,
    )

    # --- 9. Train and save the fine-tuned model ------------------------------
    print("Starting training...")
    trainer.train()

    save_path = "gbert_adhd_finetuned"
    model.save_pretrained(save_path)
    tokenizer.save_pretrained(save_path)
    print(f"Training finished. Model saved to: {save_path}")