import zipfile
from pathlib import Path
import torch
from transformers import pipeline
from uuid import uuid4
from sentence_transformers import SentenceTransformer, util
from app.schemas.report import AnalysisCategory, ValenceType, Annotation
from app.core.labels import (
    SYMPTOM_DEFINITIONS,
    COMPETENCE_DEFINITIONS,
)
from spacy.matcher import Matcher
from spacy.language import Language
from spacy.tokens import Doc

# Custom component to merge <...> tags
@Language.component("merge_tags")
def merge_tags(doc: Doc) -> Doc:
    matcher = Matcher(doc.vocab)
    # Pattern: < + (one or more IsAlpha) + >
    # This matches <NAME>, <DATE>, etc.
    pattern = [{"ORTH": "<"}, {"IS_ALPHA": True, "OP": "+"}, {"ORTH": ">"}]
    matcher.add("TAG_PATTERN", [pattern])
    
    matches = matcher(doc)
    with doc.retokenize() as retokenizer:
        for match_id, start, end in matches:
            retokenizer.merge(doc[start:end])
    return doc

# Get the directory of this file
_SCRIPT_DIR = Path(__file__).parent
_MODELS_DIR = _SCRIPT_DIR / "models"

# Model configuration
MODELS_CONFIG = {
    #"adhs_symptom_eval_v1": "https://bwsyncandshare.kit.edu/s/m5cJstxqRiGgPr4/download",
    "adhs_symptom_eval_v2": "https://bwsyncandshare.kit.edu/s/ezNbRYwQotRJ499/download",
    "finetuned_adhd_model_symp_subtype": "https://bwsyncandshare.kit.edu/s/sQMHXLZmxpzjK2j/download",
    "finetuned_adhd_model_comp_subtype": "https://bwsyncandshare.kit.edu/s/oCXyqrXiTmDt8pJ/download",
}

MODEL_PATH = _MODELS_DIR / list(MODELS_CONFIG.keys())[0]
SYMP_MODEL_PATH = _MODELS_DIR / "finetuned_adhd_model_symp_subtype"
COMP_MODEL_PATH = _MODELS_DIR / "finetuned_adhd_model_comp_subtype"



class ModelManager:
    """Handles model presence checking and automatic download for multiple models."""


    @staticmethod
    def _download_and_extract(url: str, target_dir: Path) -> None:
        """Download zip from url and extract to target_dir."""
        import requests
        import time
        import os
        from tqdm import tqdm

        print(f"Downloading model to {target_dir.name} from {url}...")
        
        # Create temporary file for zip
        zip_path = _MODELS_DIR / f"{target_dir.name}.zip"
        _MODELS_DIR.mkdir(parents=True, exist_ok=True)
        
        def safe_unlink(path: Path):
            if not path.exists():
                return
            for i in range(5):
                try:
                    path.unlink()
                    return
                except PermissionError:
                    time.sleep(1)
            # Last attempt logic or ignore? better to fail if we needs to write
            if path.exists():
                 path.unlink() # Let it raise if it must

        max_retries = 3
        for attempt in range(max_retries):
            try:
                # If we are retrying, clean up previous attempt
                safe_unlink(zip_path)

                # Stream the download
                with requests.get(
                    url, 
                    stream=True, 
                    headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'},
                    timeout=30 # 30 seconds connect timeout
                ) as response:
                    response.raise_for_status()

                    # Get total size
                    total_size = int(response.headers.get('content-length', 0))
                    
                    # Check if text/html (likely an error page)
                    content_type = response.headers.get('content-type', '')
                    if 'text/html' in content_type:
                        raise RuntimeError(f"Server returned HTML instead of file. Content-Type: {content_type}")

                    with open(zip_path, 'wb') as file, tqdm(
                        desc=f"{target_dir.name} (Attempt {attempt+1}/{max_retries})",
                        total=total_size,
                        unit='iB',
                        unit_scale=True,
                        unit_divisor=1024,
                    ) as bar:
                        for data in response.iter_content(chunk_size=1024*1024): # 1MB chunks
                            size = file.write(data)
                            bar.update(size)
                    
                    # verify size
                    if total_size != 0 and zip_path.stat().st_size != total_size:
                        raise RuntimeError(f"Incomplete download. Expected {total_size} bytes, got {zip_path.stat().st_size} bytes.")

                print("Download complete. Extracting...")

                target_dir.mkdir(parents=True, exist_ok=True)
                
                if not zipfile.is_zipfile(zip_path):
                     raise zipfile.BadZipFile(f"File {zip_path} is not a valid zip file. Content-Type was {content_type}")

                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(target_dir)

                safe_unlink(zip_path)
                print(f"Model ready: {target_dir.name}")
                return # Success, exit function

            except Exception as e:
                print(f"Attempt {attempt+1} failed: {e}")
                
                safe_unlink(zip_path)
                
                # Clean up partially created directory
                import shutil
                if target_dir.exists():
                    shutil.rmtree(target_dir)
                
                if attempt == max_retries - 1:
                    raise RuntimeError(f"Failed to download/extract {target_dir.name} after {max_retries} attempts: {e}")
                
                time.sleep(2) # Wait before retry

    @staticmethod
    def ensure_models() -> None:
        """Ensure all required models are present, downloading if necessary."""
        for model_name, url in MODELS_CONFIG.items():
            target_path = _MODELS_DIR / model_name
            
            # Simple check: if directory exists and is not empty
            if target_path.exists() and any(target_path.iterdir()):
                print(f"Model already present: {model_name}")
                continue
                
            ModelManager._download_and_extract(url, target_path)



# Ensure models are available before loading
ModelManager.ensure_models()

# Use centralized spacy loader
from app.ml.spacy_setup import ensure_spacy_model
nlp = ensure_spacy_model("de_core_news_sm")

# Add custom component to pipeline
if "merge_tags" not in nlp.pipe_names:
    nlp.add_pipe("merge_tags", first=True)


class ADHDBertInference:
    def __init__(self):
        device = 0 if torch.cuda.is_available() else -1
        self.detail_device = "cuda" if torch.cuda.is_available() else "cpu"

        # Primary text classification model (sentence-level)
        self.model = pipeline(
            "text-classification",
            model=str(MODEL_PATH),
            device=device,
            top_k=None,
            truncation=True,
            max_length=512,
        )

        self.detail_encoder_symptom = SentenceTransformer(
            str(SYMP_MODEL_PATH),
            device=self.detail_device,
        )
        self.detail_encoder_comp = SentenceTransformer(
            str(COMP_MODEL_PATH),
            device=self.detail_device,
        )

        self.symptom_labels = list(SYMPTOM_DEFINITIONS.keys())
        self.symptom_defs = [SYMPTOM_DEFINITIONS[lbl] for lbl in self.symptom_labels]
        self.symptom_label_emb = self.detail_encoder_symptom.encode(
            self.symptom_defs,
            convert_to_tensor=True,
            device=self.detail_device,
            normalize_embeddings=False,
        )

        self.comp_labels = list(COMPETENCE_DEFINITIONS.keys())
        self.comp_defs = [COMPETENCE_DEFINITIONS[lbl] for lbl in self.comp_labels]
        self.comp_label_emb = self.detail_encoder_comp.encode(
            self.comp_defs,
            convert_to_tensor=True,
            device=self.detail_device,
            normalize_embeddings=False,
        )

        self.label_map = {
            "LABEL_0": 0,  # Competence
            "LABEL_1": 1,  # Symptom (Severity 1)
            "LABEL_2": 2,  # Symptom (Severity 2)
            "LABEL_3": 3  # Irrelevant
        }

    def predict(self, full_text: str, on_progress=None):
        doc = nlp(full_text)

        spans = []
        segments = []
        for sent in doc.sents:
            text_segment = sent.text.strip()
            if len(text_segment) < 5:
                continue
            spans.append(sent)
            segments.append(text_segment)

        if not segments:
            return []

        if on_progress:
            on_progress(0.1)

        results_batch = self.model(segments, batch_size=16)

        if on_progress:
            on_progress(0.4)

        annotations = []
        total = len(segments)

        for idx, (sent, text_segment, results) in enumerate(zip(spans, segments, results_batch)):
            top_result = max(results, key=lambda x: x["score"])
            label_id = self.label_map.get(top_result["label"], 3)
            confidence = float(top_result["score"])

            base_kwargs = {
                "id": str(uuid4()),
                "start_offset": sent.start_char,
                "end_offset": sent.end_char,
                "text_segment": text_segment,
                "confidence": confidence,
            }

            if label_id == 3:
                # Case: Irrelevant
                annotations.append(
                    Annotation(
                        **base_kwargs,
                        category=AnalysisCategory.IRRELEVANT,
                        type=ValenceType.IRRELEVANT,
                        severity=0,
                    )
                )
            else:
                # Case: Competence or Symptom
                is_comp = (label_id == 0)
                
                category = AnalysisCategory.COMPETENCE if is_comp else AnalysisCategory.SYMPTOM
                valence_type = ValenceType.COMPETENCE if is_comp else ValenceType.SYMPTOM
                severity = 1 if is_comp else (1 if label_id == 1 else 2)
                
                # Fetch subtyp embeddings and names based on competence vs. symptom
                encoder = self.detail_encoder_comp if is_comp else self.detail_encoder_symptom
                label_names = self.comp_labels if is_comp else self.symptom_labels
                label_emb = self.comp_label_emb if is_comp else self.symptom_label_emb
                
                topk_res = self._detail_topk(
                    text_segment,
                    encoder=encoder,
                    label_names=label_names,
                    label_emb=label_emb,
                )
                
                if topk_res:
                    mapped = [f"{lbl} ({score}%)" for lbl, score in topk_res]
                    subcategory = mapped[0]
                    subtype_candidates = mapped
                else:
                    subcategory = "-"
                    subtype_candidates = []
                
                annotations.append(
                    Annotation(
                        **base_kwargs,
                        category=category,
                        subcategory=subcategory,
                        subtype_candidates=subtype_candidates,
                        type=valence_type,
                        severity=severity,
                    )
                )

            if on_progress and total > 0:
                on_progress(0.4 + 0.6 * (idx + 1) / total)

        return annotations

    def _detail_topk(
        self,
        text: str,
        encoder: SentenceTransformer = None,
        label_names=None,
        label_emb=None,
    ):

        if not text:
            return []

        query_emb = encoder.encode(
            [text],
            convert_to_tensor=True,
            device=self.detail_device,
            normalize_embeddings=False,
        )
        sim = util.cos_sim(query_emb, label_emb)[0]
        k = len(label_names) 
        top_scores, top_indices = torch.topk(sim, k)
        result = []
        for score, idx in zip(top_scores, top_indices):
            label = label_names[int(idx)]
            # NEW: Format as Percentage
            # e.g. "Ablenkung (84%)" instead of "Ablenkung (0.84)"
            score_val = float(score)
            percent = int(round(score_val * 100))
            result.append((label, percent))
        return result


bert_engine = ADHDBertInference()
