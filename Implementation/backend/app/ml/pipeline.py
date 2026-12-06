import spacy
import torch
from uuid import uuid4
from transformers import AutoTokenizer, AutoModel
from collections import Counter

nlp = spacy.load("de_core_news_md")

tokenizer = AutoTokenizer.from_pretrained("bert-base-german-cased")
model = AutoModel.from_pretrained("bert-base-german-cased")
model.eval()

ID2LABEL = {0: "O", 1: "B-SPAN", 2: "I-SPAN"}

# Pipeline step 1
# Input: Freeform text
# Output: Tokens, Mapping, Attention masks
def preprocess_input(text):
    doc = nlp(text)
    sentences = [sent.text.strip() for sent in doc.sents]

    results = []
    for idx, sent in enumerate(sentences):
        enc = tokenizer(
            sent,
            return_offsets_mapping=True,
            return_tensors="pt",
            truncation=True,
        )

        tokens = tokenizer.convert_ids_to_tokens(enc["input_ids"][0])

        results.append({
            "sentence_index": idx,
            "sentence_text": sent,
            "input_ids": enc["input_ids"][0].tolist(),
            "attention_mask": enc["attention_mask"][0].tolist(),
            "offset_mapping": enc["offset_mapping"][0].tolist(),
            "tokens": tokens,
        })

    return results

# Pipeline step 2
# Input: Tokens, Mapping, Attention masks
# Output: Token embeddings
# TODO: replace auto model with our trained BERT model
def compute_embeddings(preprocessed_sentences):
    all_sentence_results = []

    for item in preprocessed_sentences:
        input_ids = torch.tensor([item["input_ids"]])
        attention_mask = torch.tensor([item["attention_mask"]])

        with torch.no_grad():
            outputs = model(
                input_ids=input_ids,
                attention_mask=attention_mask
            )

        token_embeddings = outputs.last_hidden_state[0]

        pooled_embedding = outputs.pooler_output[0] \
            if hasattr(outputs, "pooler_output") and outputs.pooler_output is not None \
            else None

        all_sentence_results.append({
            **item,
            "token_embeddings": token_embeddings,  # T x H
            "sentence_embedding": pooled_embedding  # optional
        })

    return all_sentence_results

# Pipeline step 3
# Input: Token embeddings
# Output: Spans
# TODO: train span detector
def detect_spans(self, preprocessed_sentences):
    """
    preprocessed_sentences: Output von Schritt 1+2
    Liefert: Liste von Spans mit start/end und Textsegment
    """
    all_spans = []

    for item in preprocessed_sentences:
        input_ids = torch.tensor([item["input_ids"]])
        attention_mask = torch.tensor([item["attention_mask"]])

        # --- Forward Pass ---
        with torch.no_grad():
            logits = self.span_detector(input_ids=input_ids, attention_mask=attention_mask)[0]

        # --- Decode Spans ---
        spans = self.decode_spans(logits, item["offset_mapping"], item["sentence_text"])
        all_spans.extend(spans)

    return all_spans

# --- Hilfsfunktion: logits -> echte Textspans ---
def decode_spans(self, logits, offset_mapping, sentence_text):
    ID2LABEL = {0: "O", 1: "B-SPAN", 2: "I-SPAN"}
    preds = logits.argmax(dim=-1).tolist()

    spans = []
    current_span = None

    for i, label_id in enumerate(preds):
        label = ID2LABEL[label_id]
        start_char, end_char = offset_mapping[i]

        if label == "B-SPAN":
            if current_span:
                spans.append(current_span)
            current_span = {"start_offset": start_char, "end_offset": end_char}
        elif label == "I-SPAN" and current_span:
            current_span["end_offset"] = end_char
        else:
            if current_span:
                spans.append(current_span)
                current_span = None

    if current_span:
        spans.append(current_span)

    # Textsegment hinzufügen
    for span in spans:
        span["text_segment"] = sentence_text[span["start_offset"]:span["end_offset"]]

    return spans

def get_token_embeddings(self, item):
    return item["token_embeddings"]

# Pipeline step 4
# Input: spans
# Output: categories, subcategories, type, severity
def classify_spans(self, preprocessed_sentences, spans):
    """
    preprocessed_sentences: Output aus Schritt 1+2
    spans: Output aus Schritt 3
    """
    results = []

    for item in preprocessed_sentences:
        token_embeddings = self.get_token_embeddings(item)  # z.B. Schritt 2 Output

        for span in spans:
            # --- Span Pooling (Mean over token embeddings in the span) ---
            start_idx, end_idx = self.char_to_token_indices(span, item["offset_mapping"])
            span_embeds = token_embeddings[start_idx:end_idx].mean(dim=0, keepdim=True)  # 1 x H

            # --- Forward Pass ---
            cat_logits, subcat_logits, type_logits, sev_logits = self.span_classifier(span_embeds)

            # --- Softmax + Argmax ---
            category = torch.argmax(cat_logits, dim=-1).item()
            subcategory = torch.argmax(subcat_logits, dim=-1).item()
            span_type = torch.argmax(type_logits, dim=-1).item()
            severity = torch.argmax(sev_logits, dim=-1).item()

            results.append({
                "start_offset": span["start_offset"],
                "end_offset": span["end_offset"],
                "text_segment": span["text_segment"],
                "category": category,       # mappe ID → Enum später
                "subcategory": subcategory,
                "type": span_type,
                "severity": severity
            })

    return results

def char_to_token_indices(self, span, offset_mapping):
    """
    Wandelt Char-Offsets in Token-Indizes um
    """
    start_char = span["start_offset"]
    end_char = span["end_offset"]
    start_idx = next(i for i, (s, e) in enumerate(offset_mapping) if s <= start_char < e)
    end_idx = next(i for i, (s, e) in enumerate(offset_mapping) if s < end_char <= e)
    return start_idx, end_idx

# Pipeline step 5
# Input: labeled spans
# Output: aggregated score
def aggregate_scores(self, classified_spans):
    """
    classified_spans: Output von Schritt 4
    Gibt AnalysisMetrics zurück
    """
    symptom_spans = [s for s in classified_spans if s['type'] == 1]
    competence_spans = [s for s in classified_spans if s['type'] == 0]

    # Score Berechnung
    symptom_score = sum(s['severity'] for s in symptom_spans) / max(len(symptom_spans), 1)
    competence_score = sum(s['severity'] for s in competence_spans) / max(len(competence_spans), 1)
    integrated_index = competence_score - symptom_score

    # Begründungen sammeln
    symptom_reasons = [s['text_segment'] for s in symptom_spans]
    competence_reasons = [s['text_segment'] for s in competence_spans]

    # Timeline kann optional implementiert werden
    timeline = [
        {"year": 1, "symptom_score": symptom_score, "competence_score": competence_score},
        {"year": 2, "symptom_score": symptom_score, "competence_score": competence_score},
    ]

    metrics = {
        "integrated_index": integrated_index,
        "dominant_subtype": self.get_dominant_subtype(classified_spans),
        "timeline": timeline,
        "symptom_reasons": symptom_reasons,
        "competence_reasons": competence_reasons
    }

    return metrics

def get_dominant_subtype(self, classified_spans):
    """
    Bestimmt den häufigsten Subtype aus den Symptom-Spans
    """
    symptom_subtypes = [s['subcategory'] for s in classified_spans if s['type'] == 1]
    if not symptom_subtypes:
        return None
    counter = Counter(symptom_subtypes)
    return counter.most_common(1)[0][0]

# Pipeline step 6
# Input: aggregated score
# Output: JSON file for viewing
def prepare_user_output(self, classified_spans, metrics, filename: str):
    """
    Bereitet das finale Ergebnis auf für den Nutzer:
    - Spans + Kategorien + Severity
    - Scores + Begründungen
    - Optional: Timeline
    """
    file_id = uuid4()

    # Spans für die Nutzeranzeige
    annotated_spans = []
    for span in classified_spans:
        annotated_spans.append({
            "id": str(uuid4()),
            "start_offset": span["start_offset"],
            "end_offset": span["end_offset"],
            "text_segment": span["text_segment"],
            "category": span["category"],
            "subcategory": span["subcategory"],
            "type": span["type"],
            "severity": span["severity"]
        })

    # YearMetric – Beispiel für ein Jahr (kann erweitert werden)
    file_metrics = {
        "year": 1,
        "symptom_score": sum(s["severity"] for s in classified_spans if s["type"] == 1)/max(len([s for s in classified_spans if s["type"]==1]),1),
        "competence_score": sum(s["severity"] for s in classified_spans if s["type"] == 0)/max(len([s for s in classified_spans if s["type"]==0]),1)
    }

    # Finales Response
    response = {
        "file_id": file_id,
        "filename": filename,
        "content": {
            "full_text": " ".join([s["text_segment"] for s in classified_spans]),
            "annotations": annotated_spans
        },
        "file_metrics": file_metrics,
        "aggregated_metrics": metrics
    }

    return response
