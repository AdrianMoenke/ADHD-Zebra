import os
from uuid import UUID, uuid4
from typing import Dict, List, Optional, Callable
from app.core.max_pool_scoring import calculate_study_score_mvp

# Neue Imports aus dem korrigierten Schema
from app.schemas.report import (
    SingleFileResult, 
    YearMetric, 
    AnalysisMetrics,
    AnalysisContent,
    Annotation,
    AnalysisCategory,
    SymptomSubtype,
    ValenceType,
    FileFormat
)

# In-Memory "Datenbank"
upload_sessions: Dict[UUID, List[UUID]] = {}
file_store: Dict[UUID, FileFormat] = {}

def extract_filename_info(file_name: str):
    # 1. Dateinamen parsen: "Original.pdf___2_h"
    try:
        # Wir splitten von RECHTS am Trenner "___"
        # Das verhindert Fehler, falls der Dateiname selbst "___" enthält
        if "___" not in file_name:
            raise ValueError("Format error: Suffix missing")

        original_name, suffix = file_name.rsplit("___", 1)
        
        # Suffix parsen: "2_h" -> klasse=2, type=h
        year_str, type_char = suffix.split("_")
        year = int(year_str)
        is_half_year = (type_char == 'h')
        
        # Validierung
        if not (1 <= year <= 4):
            raise ValueError("Year must be 1-4")
    except ValueError as e:
        # Fallback oder Fehler. Für MVP loggen wir und nehmen Defaults oder überspringen.
        print(f"Error parsing filename '{file_name}': {e}")
        # Option A: Abbrechen (streng)
        # raise HTTPException(400, f"Invalid filename format: {file_name}")
        
        # Option B: Fallback (tolerant) -> Klasse 0/Unbekannt
        original_name = file_name
        year = 0
        is_half_year = False
    return original_name, year, is_half_year

def process_file(file_id: UUID):
    if file_id not in file_store:
        return

    file_data = file_store[file_id]
    file_data.status = "running"
    file_data.progress = 2

    # --- Schritt 1: Text-Extraktion (inkl. OCR) im Background ---
    # Verschoben aus dem Upload-Request, damit der Upload nicht blockiert.
    full_text = file_data.text_content
    if not full_text:
        try:
            from app.core.document_reader import extract_uploaded_file_text

            full_text = extract_uploaded_file_text(
                data=file_data.raw_bytes or b"",
                filename=file_data.filename,
                content_type=file_data.content_type,
            )
        except ValueError as exc:
            print(f"Text extraction failed for {file_id}: {exc}")
            file_data.status = "failed"
            file_data.error_message = str(exc)
            file_data.raw_bytes = None
            return
        except Exception as exc:  # pragma: no cover
            print(f"Unexpected extraction error for {file_id}: {exc}")
            file_data.status = "failed"
            file_data.error_message = f"Unerwarteter Fehler bei der Textextraktion: {exc}"
            file_data.raw_bytes = None
            return

        if not full_text.strip():
            file_data.status = "failed"
            file_data.error_message = "Datei enthält keinen auswertbaren Text."
            file_data.raw_bytes = None
            return

        max_text_chars = int(os.getenv("MAX_TEXT_CHARS", "50000"))
        if len(full_text) > max_text_chars:
            file_data.status = "failed"
            file_data.error_message = (
                f"Der extrahierte Text ist länger als {max_text_chars:,} Zeichen."
            ).replace(",", ".")
            file_data.raw_bytes = None
            return

        file_data.text_content = full_text
        # Rohdaten werden nach der Extraktion nicht mehr benötigt -> Speicher freigeben
        file_data.raw_bytes = None

    file_data.progress = 5

    def on_progress(fraction: float):
        """fraction: 0.0 – 1.0 representing inference progress."""
        file_store[file_id].progress = 5 + int(fraction * 85)

    try:
        pipeline_version = "sentence-v1"
        model_metadata = {}
        criterion_scores = None
        if hasattr(file_data, 'model_type') and file_data.model_type == 'bert':
            # Kept as optional fallback, but imported lazily so the BERT models are
            # not downloaded/loaded when the UI always uses the Qwen LLM backend.
            print(f"Processing {file_id} using BERT Model...")
            from app.ml.inference import bert_engine

            real_annotations = bert_engine.predict(full_text, on_progress=on_progress)
            pipeline_version = "bert-legacy"
        else:
            from app.ml.report_v31_adapter import (
                REPORT_PIPELINE_V31_DEMO,
                configured_report_pipeline,
                get_v31_demo_adapter,
            )

            report_pipeline = configured_report_pipeline()
            if report_pipeline == REPORT_PIPELINE_V31_DEMO:
                print(f"Processing {file_id} using report-v3.1 demo adapter...")
                prediction = get_v31_demo_adapter().predict(
                    full_text,
                    on_progress=on_progress,
                )
                real_annotations = prediction.annotations
                pipeline_version = prediction.pipeline_version
                model_metadata = prediction.model_metadata
                criterion_scores = (
                    float(sum(prediction.symptom_predictions.values())),
                    float(sum(prediction.competence_predictions.values())),
                )
            else:
                print(f"Processing {file_id} using KIT Qwen LLM Model...")
                from app.ml.inference_llm import adhd_engine as llm_engine

                real_annotations = llm_engine.predict(
                    full_text,
                    use_uncertainty=True,
                    on_progress=on_progress,
                )

        file_store[file_id].progress = 95
        if criterion_scores is None:
            symptom_score, kompetenz_score = calculate_study_score_mvp(
                real_annotations
            )
        else:
            symptom_score, kompetenz_score = criterion_scores

        file_store[file_id].status = "done"
        file_store[file_id].progress = 100
        file_store[file_id].result = SingleFileResult(
            file_id=file_id,
            filename=file_store[file_id].filename,
            content=AnalysisContent(
                full_text=full_text,
                annotations=real_annotations,
            ),
            file_metrics=YearMetric(
                year=getattr(file_store[file_id], 'meta_year', 0),
                symptom_score=round(symptom_score, 4),
                competence_score=round(kompetenz_score, 4),
                integrated_index=round(symptom_score - kompetenz_score, 4),
            ),
            pipeline_version=pipeline_version,
            model_metadata=model_metadata,
        )

    except Exception as e:
        print(f"Error: {e}")
        file_store[file_id].status = "failed"
        file_store[file_id].error_message = str(e)


def calculate_aggregation(results: List[SingleFileResult]) -> AnalysisMetrics:
    # Guard: empty results
    if not results:
        return AnalysisMetrics(
            integrated_index=0.0,
            dominant_subtype="N/A",
            timeline=[],
            avg_symptom_score=0.0,
            avg_competence_score=0.0,
        )

    # 1. Group by Year
    year_map = {}
    for r in results:
        y = r.file_metrics.year
        if y not in year_map:
            year_map[y] = {"sym": [], "comp": []}
        year_map[y]["sym"].append(r.file_metrics.symptom_score)
        year_map[y]["comp"].append(r.file_metrics.competence_score)

    # 2. Calculate Yearly Means (Summary Scores per School Year)
    yearly_summaries_sym = []
    yearly_summaries_comp = []
    
    timeline_metrics = []

    # Sort years for timeline
    sorted_years = sorted(year_map.keys())

    for y in sorted_years:
        vals = year_map[y]
        # Average within school year
        sym_mean = sum(vals["sym"]) / len(vals["sym"])
        comp_mean = sum(vals["comp"]) / len(vals["comp"])
        
        yearly_summaries_sym.append(sym_mean)
        yearly_summaries_comp.append(comp_mean)
        
        # Add to timeline (using the calculated means)
        timeline_metrics.append(YearMetric(
            year=y,
            symptom_score=round(sym_mean, 2),
            competence_score=round(comp_mean, 2),
            integrated_index=round(sym_mean - comp_mean, 2),
        ))

    # 3. Final Aggregation (Mean of Yearly Summaries)
    n_years = len(sorted_years)
    if n_years > 0:
        avg_sym = round(sum(yearly_summaries_sym) / n_years, 2)
        avg_comp = round(sum(yearly_summaries_comp) / n_years, 2)
    else:
        avg_sym = 0.0
        avg_comp = 0.0

    integrated_index = round(avg_sym - avg_comp, 2)

    is_sym_auffaellig = avg_sym > 2.94
    is_comp_auffaellig = avg_comp < 1.93
    is_comb_auffaellig = integrated_index > 0.59

    if is_comb_auffaellig:
        subtype = "Verdacht: ADHS-Risiko"
    elif is_sym_auffaellig or is_comp_auffaellig:
        subtype = "Auffällig in Teilbereichen"
    else:
        subtype = "Unauffällig / Ressourcenorientiert"

    return AnalysisMetrics(
        integrated_index=integrated_index,
        dominant_subtype=subtype,
        timeline=timeline_metrics,
        avg_symptom_score=avg_sym,
        avg_competence_score=avg_comp,
    )

def update_annotation_in_store(file_id: UUID, annotation_id: UUID, update_data: dict):
    """
    Updates an annotation, recalculates metrics for the file and the session.
    """
    if file_id not in file_store:
        return None, None
    
    file_data = file_store[file_id]
    if not file_data.result:
        return None, None
        
    # Find annotation
    target_ann = None
    for ann in file_data.result.content.annotations:
        if str(ann.id) == str(annotation_id):
            target_ann = ann
            break
            
    if not target_ann:
        return None, None
        
    # Is it the first manual correction? If so, save original values
    is_editing_values = any(k in update_data for k in ['category', 'type', 'severity'])
    should_be_manual = getattr(target_ann, 'is_manual_correction', False) or is_editing_values
    
    if not getattr(target_ann, 'is_manual_correction', False) and is_editing_values:
        target_ann.is_manual_correction = True
        setattr(target_ann, "original_category", target_ann.category)
        if hasattr(target_ann, 'subcategory'):
            setattr(target_ann, "original_subcategory", target_ann.subcategory)
        setattr(target_ann, "original_severity", target_ann.severity)
        setattr(target_ann, "original_type", target_ann.type)
    
    # Update fields
    for k, v in update_data.items():
        if v is not None and hasattr(target_ann, k):
            setattr(target_ann, k, v)
            
    if 'is_manual_correction' in update_data and update_data['is_manual_correction'] is not None:
         target_ann.is_manual_correction = update_data['is_manual_correction']
    else:
         target_ann.is_manual_correction = should_be_manual
         
    # Validate score range (since annotation type/severity changed)
    try:
        target_ann.validate_score_range()
    except ValueError as e:
        print(f"Validation error: {e}")
        # we still proceed, but could raise HTTP error
         
    # 1. Recalculate File Metrics
    symptom_score, kompetenz_score = calculate_study_score_mvp(file_data.result.content.annotations)
    file_data.result.file_metrics.symptom_score = round(symptom_score, 4)
    file_data.result.file_metrics.competence_score = round(kompetenz_score, 4)
    file_data.result.file_metrics.integrated_index = round(symptom_score - kompetenz_score, 4)
    
    # 2. Recalculate Session Aggregation
    session_id = file_data.session_id
    aggregated = None
    if session_id and session_id in upload_sessions:
        f_ids = upload_sessions[session_id]
        finished_results = []
        for f_id in f_ids:
            fdata = file_store.get(f_id)
            if fdata and fdata.status == "done" and fdata.result:
                finished_results.append(fdata.result)
        aggregated = calculate_aggregation(finished_results)
        
    return file_data.result, aggregated

def _strip_span(text: str, start: int, end: int) -> tuple[int, int]:
    """Verkleinert [start, end) so, dass der Bereich nicht mit Leerraum beginnt oder endet."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _cut_out_of_annotations(content: AnalysisContent, start: int, end: int) -> None:
    """
    Schneidet [start, end) aus allen überlappenden Annotationen heraus, damit eine
    manuelle Annotation die Modell-Einordnung dieser Passage ersetzt, statt sich
    darüberzulegen. Die Reststücke davor und danach behalten ihre bisherigen Labels;
    Reste ohne Buchstaben/Ziffern (z. B. nur ".") werden verworfen.
    """
    text = content.full_text
    kept = []
    for ann in content.annotations:
        if ann.end_offset <= start or ann.start_offset >= end:
            kept.append(ann)
            continue
        parts = [
            _strip_span(text, part_start, part_end)
            for part_start, part_end in ((ann.start_offset, start), (end, ann.end_offset))
        ]
        parts = [(s, e) for s, e in parts if any(ch.isalnum() for ch in text[s:e])]
        for index, (s, e) in enumerate(parts):
            update = {"start_offset": s, "end_offset": e, "text_segment": text[s:e]}
            if index > 0:
                update["id"] = uuid4()
            kept.append(ann.model_copy(update=update))
    content.annotations = kept


def create_annotation_in_store(file_id: UUID, annotation_data: dict):
    if file_id not in file_store or not file_store[file_id].result:
        return None, None

    file_data = file_store[file_id]
    content = file_data.result.content
    if annotation_data["end_offset"] > len(content.full_text):
        return None, None
    start, end = _strip_span(content.full_text, annotation_data["start_offset"], annotation_data["end_offset"])
    if start >= end:
        return None, None

    _cut_out_of_annotations(content, start, end)
    annotation = Annotation(
        id=uuid4(),
        confidence=1.0,
        is_manual_correction=True,
        **{
            **annotation_data,
            "start_offset": start,
            "end_offset": end,
            "text_segment": content.full_text[start:end],
        },
    )
    content.annotations.append(annotation)
    return file_data.result, _recalculate_scores(file_data)


def delete_annotation_in_store(file_id: UUID, annotation_id: UUID):
    """Entfernt eine Annotation (Modell oder manuell); die Textstelle ist danach unmarkiert."""
    if file_id not in file_store or not file_store[file_id].result:
        return None, None

    file_data = file_store[file_id]
    content = file_data.result.content
    remaining = [ann for ann in content.annotations if str(ann.id) != str(annotation_id)]
    if len(remaining) == len(content.annotations):
        return None, None

    content.annotations = remaining
    return file_data.result, _recalculate_scores(file_data)


def _recalculate_scores(file_data: FileFormat):
    """Aktualisiert die Scores der Datei und liefert die neue Session-Aggregation."""
    symptom_score, kompetenz_score = calculate_study_score_mvp(file_data.result.content.annotations)
    file_data.result.file_metrics.symptom_score = round(symptom_score, 4)
    file_data.result.file_metrics.competence_score = round(kompetenz_score, 4)
    file_data.result.file_metrics.integrated_index = round(symptom_score - kompetenz_score, 4)

    session_id = file_data.session_id
    if not session_id or session_id not in upload_sessions:
        return None
    results = [file_store[f].result for f in upload_sessions[session_id]
               if f in file_store and file_store[f].status == "done" and file_store[f].result]
    return calculate_aggregation(results)

