import torch
import torch.nn as nn
from transformers import AutoModel


class SpanDetector(nn.Module):
    def __init__(self, model_name_or_path):
        super().__init__()

        # Euer finetuned BERT
        self.bert = AutoModel.from_pretrained(model_name_or_path)

        hidden_size = self.bert.config.hidden_size

        # Klassifikationskopf: 3 Token-Labels
        self.classifier = nn.Linear(hidden_size, 3)

    def forward(self, input_ids, attention_mask):
        outputs = self.bert(
            input_ids=input_ids,
            attention_mask=attention_mask
        )

        sequence_output = outputs.last_hidden_state

        logits = self.classifier(sequence_output)
        return logits