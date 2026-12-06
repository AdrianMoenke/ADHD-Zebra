import spacy
import torch
from transformers import pipeline
from typing import List, Dict, Optional


class ADHDScorer:
    """
    Score ADHD-related traits for a person based on multiple text paragraphs.

    The class:
    - splits German text into sentences using spaCy
    - classifies each sentence with a fine-tuned BERT model
    - aggregates category-specific points (Kompetenz / Subklinisch / Klinisch)
    - normalizes scores per paragraph and computes a combination score
    """

    def __init__(self, model_path: str = "./gbert_adhd_finetuned"):
        """
        Initialize the scorer by loading the German spaCy model and
        the fine-tuned text-classification pipeline.

        Args:
            model_path: Path to the fine-tuned model directory
                        (must be compatible with transformers.pipeline).
        """
        print("Initializing ADHD scoring system...")

        # Load spaCy model for German sentence segmentation
        from app.ml.spacy_setup import ensure_spacy_model
        self.nlp = ensure_spacy_model("de_core_news_sm")

        # Choose computation device for the pipeline (0 = first GPU, -1 = CPU)
        device = 0 if torch.cuda.is_available() else -1
        print(f"Loading classification model (device: {'GPU' if device == 0 else 'CPU'})...")

        # Initialize the Hugging Face text-classification pipeline.
        # top_k=None → return scores for all labels; we will use the top-1 prediction.
        self.classifier = pipeline(
            "text-classification",
            model=model_path,
            device=device,
            top_k=None,
        )

        # Map model output labels to integer category IDs used in the scoring logic:
        #   0 → Kompetenz (resources / strengths)
        #   1 → Subklinisch (mild symptoms)
        #   2 → Klinisch (clear clinical symptoms, counted double)
        self.label_map = {"LABEL_0": 0, "LABEL_1": 1, "LABEL_2": 2}

    def calculate_scores(self, paragraphs: List[str]) -> Optional[Dict[str, float]]:
        """
        Compute ADHD-related scores from a list of paragraphs belonging to one person.

        Scoring concept (per sentence):
            - Kompetenz  → +1 Kompetenz point
            - Subklinisch → +1 symptom point
            - Klinisch   → +2 symptom points (weighted stronger)

        Aggregation:
            - Sum all Kompetenz points and symptom points across sentences
            - Normalize by number of paragraphs (points per paragraph)
            - Derive a combination score: Symptoms - Kompetenz

        Args:
            paragraphs: List of text paragraphs (e.g. several comments for one person)

        Returns:
            A dictionary with raw counts and normalized scores, or None if input is empty.
            Keys:
                - "Kompetenz_Points": total Kompetenz points (int)
                - "Symptom_Points": total symptom points (Subklinisch + Klinisch, int)
                - "Num_Paragraphs": number of paragraphs considered (int)
                - "Kompetenz_Score": Kompetenz points per paragraph (float)
                - "Symptom_Score": symptom points per paragraph (float)
                - "Kombinations_Score": Symptom_Score - Kompetenz_Score (float)
        """
        if not paragraphs:
            return None

        # Accumulators for raw point totals
        total_kompetenz_points = 0
        total_subklinisch_points = 0
        total_klinisch_points = 0

        num_paragraphs = len(paragraphs)
        print(f"\nStarting analysis of {num_paragraphs} paragraphs...")

        for i, text in enumerate(paragraphs):
            # Sentence segmentation (German) via spaCy
            doc = self.nlp(text)

            # Filter out very short artifacts (e.g. stray punctuation, 1–2 character tokens)
            sentences = [
                sent.text.strip()
                for sent in doc.sents
                if len(sent.text.strip()) > 3
            ]

            print(f"  > Paragraph {i + 1} contains {len(sentences)} sentences")

            for sent in sentences:
                # Rough safeguard for very long inputs; model will still apply its own truncation.
                # Pipeline output shape: [[{'label': ..., 'score': ...}, ...]]
                pred = self.classifier(sent[:512])[0][0]
                category = self.label_map.get(pred["label"], 0)

                # Accumulate points with category-specific weights
                if category == 0:  # Kompetenz
                    total_kompetenz_points += 1
                elif category == 1:  # Subklinisch
                    total_subklinisch_points += 1
                elif category == 2:  # Klinisch (weighted double)
                    total_klinisch_points += 2

        # --- Final aggregation and normalization ---

        # Total symptom burden: sum of subclinical and clinical contributions
        total_symptom_points = total_subklinisch_points + total_klinisch_points

        # Normalize by number of paragraphs (points per paragraph)
        kompetenz_score = total_kompetenz_points / num_paragraphs
        symptom_score = total_symptom_points / num_paragraphs

        # Combination score: “net symptom burden” after considering competence
        kombinations_score = symptom_score - kompetenz_score

        return {
            "Kompetenz_Points": total_kompetenz_points,
            "Symptom_Points": total_symptom_points,
            "Num_Paragraphs": num_paragraphs,
            "Kompetenz_Score": round(kompetenz_score, 4),
            "Symptom_Score": round(symptom_score, 4),
            "Kombinations_Score": round(kombinations_score, 4),
        }
