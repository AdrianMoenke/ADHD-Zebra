import torch
import torch.nn as nn

class SpanClassifier(nn.Module):
    def __init__(self, hidden_size):
        super().__init__()
        # 4 separate Köpfe
        self.category_head = nn.Linear(hidden_size, 3)      # INATTENTION/HYPERACTIVITY/IMPULSIVITY
        self.subcategory_head = nn.Linear(hidden_size, 11)  # A1a–A1i + General
        self.type_head = nn.Linear(hidden_size, 2)          # SYMPTOM / COMPETENCE
        self.severity_head = nn.Linear(hidden_size, 3)      # 3 Klassen (Symptom: 0-2), später 2 bei Kompetenz

    def forward(self, span_embeddings):
        """
        span_embeddings: Tensor [num_spans, hidden_size]
        """
        category_logits = self.category_head(span_embeddings)
        subcategory_logits = self.subcategory_head(span_embeddings)
        type_logits = self.type_head(span_embeddings)
        severity_logits = self.severity_head(span_embeddings)
        return category_logits, subcategory_logits, type_logits, severity_logits
