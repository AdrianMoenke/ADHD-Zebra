# ADHD-Tool Backend

FastAPI backend for ZEBRA-based ADHD symptom detection from German school reports.

## Setup

```bash
uv sync                   # Create venv and install all dependencies
cp .env.example .env      # Configure API keys
uv run uvicorn app.main:app --reload --port 8000
```

## Project Structure

```
backend/
├── app/
│   ├── main.py              # FastAPI app, all endpoints
│   ├── llm_client.py        # LLM API clients (OpenAI, KIT)
│   ├── prompting.py         # Prompt templates for LLM predictors
│   ├── predictors/          # ZEBRA prediction implementations
│   │   ├── base.py          # Abstract ZebraPredictor interface
│   │   ├── qwen_predictor.py    # Local Qwen GGUF model
│   │   ├── llm_predictor.py     # Cloud LLM (OpenAI, KIT)
│   │   ├── encoder_predictor.py # Fine-tuned encoder model
│   │   └── ...
│   ├── services/
│   │   ├── document_extraction.py  # PDF/image text extraction, OCR
│   │   └── pdf_generator.py        # Clinical report PDF generation
│   ├── schemas/             # Pydantic models
│   │   ├── prediction.py    # Prediction request/response
│   │   ├── items.py         # ZEBRA item definitions
│   │   └── ...
│   └── data/
│       └── zebra_items.json # ZEBRA symptom/competency definitions
├── models/                  # GGUF model files (gitignored)
│   └── qwen-adhd-q4_k_m.gguf
├── pyproject.toml          # Dependencies (managed by uv)
├── uv.lock                 # Lockfile
└── .env
```

## Environment Variables

```env
# Cloud LLM APIs
OPENAI_API_KEY=sk-...
KIT-AI-KEY=...

# Model selection (optional)
OPENAI_MODEL=gpt-5-mini
OPENAI_MINI_MODEL=gpt-5-mini

# Qwen local model (optional, auto-detects from models/)
QWEN_MODEL_PATH=/path/to/model.gguf
QWEN_N_CTX=4096
QWEN_N_THREADS=4

# Encoder model tuning (optional)
ENCODER_MAX_EVIDENCE_PER_ITEM=2
ENCODER_THRESHOLD_1=0.5
ENCODER_THRESHOLD_2=0.7
ENCODER_PASSES=1
ENCODER_MC_DROPOUT=false
```

## API Endpoints

### Models & Capabilities

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /models` | GET | List available prediction & OCR models |
| `GET /capabilities` | GET | Check OCR/PDF support status |
| `GET /schema/items` | GET | Get ZEBRA item definitions |

### Prediction

| Endpoint | Method | Description |
|----------|--------|-------------|
| `POST /predict` | POST | Predict ZEBRA scores from report text |
| `POST /predict-stream` | POST | Stream prediction with token-by-token output |

Request body:
```json
{
  "reports": [{"id": "1", "text": "Der Schüler..."}],
  "model": "qwen"
}
```

### Document Processing

| Endpoint | Method | Description |
|----------|--------|-------------|
| `POST /extract` | POST | Extract text from PDF/image (multipart form) |
| `POST /summary` | POST | Generate clinical summary from predictions |
| `POST /report/pdf` | POST | Generate PDF clinical report |

## Predictors

### QwenZebraPredictor (`qwen`)

Local inference using fine-tuned Qwen model via llama-cpp-python.

- Loads GGUF file from `models/` directory
- CPU-only, optimized with OpenBLAS
- Returns confidence scores via logprobs

### LLMZebraPredictor (`openai:*`, `KIT-*`)

Cloud-based prediction using OpenAI or KIT APIs.

- Parallel processing of negative/positive items
- JSON parsing with error recovery

### EncoderZebraPredictor (`encoder`)

Fine-tuned BERT-style encoder for classification.

- Requires model from `06_Experimentation/custom-model-training/`
- Fastest inference, lowest resource usage

## OCR Providers

Located in `services/document_extraction.py`:

| Provider | ID | Description |
|----------|---|-------------|
| Hybrid | `hybrid` | Tesseract + TrOCR fallback (default) |
| Tesseract | `tesseract` | Fast, for printed text |
| TrOCR German | `trocr-german` | Handwritten German |
| Qwen-VL | `qwen-vl` | Vision-language model |
| OpenAI Vision | `openai:gpt-5-mini` | Cloud API |
| KIT GPT-OSS | `KIT-GPT-OSS-120b` | Cloud API |

## Adding a New Predictor

1. Create `app/predictors/my_predictor.py`:

```python
from app.predictors.base import ZebraPredictor

class MyZebraPredictor(ZebraPredictor):
    name = "my-predictor"

    def predict(self, reports, items):
        # Return List[ReportPrediction]
        pass
```

2. Register in `app/main.py`

## ZEBRA Items

Defined in `app/data/zebra_items.json`:

- **18 Negative Items** (symptoms): Rated 0 (not mentioned), 1 (subclinical), 2 (clinical)
- **9 Positive Items** (competencies): Rated 0 (not mentioned), 1 (present)

Items follow DSM-5/ICD-10 criteria (A1a-A1i for inattention, A2a-A2i for hyperactivity/impulsivity).

## Testing

```bash
# Health check
curl http://localhost:8000/

# List models
curl http://localhost:8000/models

# Predict
curl -X POST http://localhost:8000/predict \
  -H "Content-Type: application/json" \
  -d '{"reports":[{"id":"1","text":"Der Schüler arbeitet unkonzentriert."}],"model":"qwen"}'
```
