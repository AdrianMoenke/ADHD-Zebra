from transformers import pipeline

model_path = "gbert_adhd_finetuned"

# Load fine-tuned model
print("Loading model...")
# top_k=None returns scores for all labels instead of only the best one
classifier = pipeline("text-classification", model=model_path, top_k=None)

# Example sentences to test the model
test_sentences = [
    "war zur Zusammenarbeit mit anderen bereit und fähig.",
    "Mit seiner derben Ausdrucksweise stieß er bei seinen Mitschülern nicht auf Sympathie.",
    "Er springt im Unterricht auf und schreit laut herum.",
]

label_map = {
    "LABEL_0": "Kompetenz",
    "LABEL_1": "Subklinisch",
    "LABEL_2": "Klinisch",
}

print("-" * 30)
for text in test_sentences:
    # a list of dicts (one dict per class) when top_k=None
    results = classifier(text)[0]

    # Pick the label with the highest score
    top_result = max(results, key=lambda x: x["score"])
    label_code = top_result["label"]
    score = top_result["score"]

    print(f"Sentence: {text}")
    print(f"Prediction: {label_map.get(label_code, label_code)}")
    print(f"Confidence: {score:.4f}")
    print("-" * 30)
