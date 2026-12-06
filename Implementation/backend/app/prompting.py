# backend/app/prompting.py
import textwrap
from typing import List
from app.schemas.items import ZebraItem


def _format_rating_guidance(it: ZebraItem) -> str:
    default_negative = {
        "0": "nicht erwähnt / unauffällig",
        "1": "subklinisch / leichte Anzeichen (inkonsistent, teilweise, remittierend)",
        "2": "klinisch auffällig / deutlich (häufig, stark, anhaltend)",
    }
    default_positive = {
        "0": "nicht erwähnt / nicht sicher vorhanden",
        "1": "Kompetenz klar und sicher vorhanden",
    }

    guidance = getattr(it, "rating_guidance", None) or {}
    default = default_negative if it.polarity == "N" else default_positive

    lines: list[str] = []
    for v in it.allowed_values:
        key = str(v)
        text = guidance.get(key) or default.get(key) or ""
        lines.append(f"{v} = {text}".rstrip())
    return "\n".join(lines).strip()


def _describe_item(it: ZebraItem) -> str:
    if it.polarity == "N":
        polarity_text = "NEGATIVE Symptome (Auffälligkeiten)"
    else:
        polarity_text = "POSITIVE Kompetenzen (Ressourcen)"

    rating_scale = _format_rating_guidance(it)

    examples_block = ""
    if getattr(it, "examples", None) and it.examples:
        examples_lines = "\n".join(f"- {ex}" for ex in it.examples)
        examples_block = f"\nBeispiele aus Zeugnissen:\n{examples_lines}\n"

    return textwrap.dedent(
        f"""
        ID: {it.id}
        Label: {it.label}
        Fokus: {polarity_text}
        Beschreibung: {it.description}
        Rating Guidance:\n{rating_scale}{examples_block}
        """
    ).strip()


def build_negative_prompt(items: List[ZebraItem], report_text: str, report_id: str) -> str:
    neg_items = [it for it in items if it.polarity == "N"]
    block = "\n\n".join(_describe_item(it) for it in neg_items)

    return textwrap.dedent(
        f"""
        Du bist ein klinischer Experte spezialisiert auf die Diagnostik von ADHS anhand deutscher Schulzeugnisse.

        ========== WICHTIGER HINTERGRUND (ZEUGNISSCHRIFTSPRACHE) ==========
        Deutsche Schulzeugnisse sind häufig wohlwollend formuliert. Kritik wird oft indirekt beschrieben.
        Nutze deshalb sowohl direkte Symptome als auch typische indirekte Marker (z.B. \"bemüht sich\", \"versucht\",
        \"nicht immer\", \"manchmal\", \"sollte/muss\", \"fällt schwer\", \"gelingt (noch) nicht\", \"mit Hilfe/Erinnerung\").

        ========== BEWERTUNGSLOGIK ==========
        - Verwende pro Item die unten angegebene \"Rating Guidance\" (itemspezifische Rubrik).
        - Wähle den HÖCHSTEN Wert, der durch den Text gestützt ist (Maximalprinzip).
        - Remission/Teilbesserung (\"nicht mehr so häufig/stark\", \"inzwischen besser\") spricht eher für 1 (subklinisch).
        - Formulierungen wie \"häufig/regelmäßig/immer wieder\", starke Beeinträchtigung oder dauerhafte Unterstützung
          sprechen oft für 2 (klinisch) – entscheide aber immer item-spezifisch anhand der Guidance.

        ========== AUFGABE ==========
        1. Lies den Zeugnistext genau.
        2. Vergib für jedes Item ein Rating gemäß der jeweiligen Rating Guidance.
        3. Füge 0-3 wörtliche Zitate (verbatim) aus dem Zeugnis als Evidence hinzu.
        4. Wenn keine passende Textstelle: Rating 0 und Evidence [].

        GIB NUR VALIDES JSON ZURÜCK, SONST NICHTS!!!
        Format:
        {{
          "report_id": "{report_id}",
          "items": {{
             "<item_id>": {{
                "rating": <int>,
                "evidence": ["Zitat 1", "Zitat 2"]
             }}
          }}
        }}

        ITEMS ZUR ANALYSE:
        {block}

        ZEUGNISTEXT:
        \"\"\"{report_text}\"\"\"
        """
    ).strip()



def build_positive_prompt(items: List[ZebraItem], report_text: str, report_id: str) -> str:
    pos_items = [it for it in items if it.polarity == "P"]
    block = "\n\n".join(_describe_item(it) for it in pos_items)

    return textwrap.dedent(
        f"""
        Du analysierst Schulzeugnisse auf POSITIVE Ressourcen (Kompetenzen).

        ========== BEWERTUNGSLOGIK ==========
        - Verwende pro Item die unten angegebene \"Rating Guidance\" (0/1).
        - Vergib 1 nur, wenn die Kompetenz im Zeugnis klar beschrieben ist UND nicht durch Defizit-/Einschränkungs-
          sprache für dasselbe Kriterium relativiert wird (z.B. \"aber/jedoch\", \"nicht immer\", \"manchmal\",
          \"sollte/muss\", \"bemüht sich\", \"mit Hilfe/Erinnerung\").
        - Typische Zeugnis-Hedges wie \"in der Regel\", \"weitgehend\" oder \"meist\" können trotzdem eine Kompetenz
          bedeuten, solange keine Gegenklausel/Problemformulierung im selben Kriterium steht.

        ========== AUFGABE ==========
        1. Lies den Zeugnistext genau.
        2. Vergib pro Item ein Rating gemäß der jeweiligen Rating Guidance.
        3. Füge 0-3 wörtliche Zitate (verbatim) aus dem Zeugnis als Evidence hinzu.
        4. Wenn keine klare Kompetenzstelle: Rating 0 und Evidence [].

        GIB NUR VALIDES JSON ZURÜCK, SONST NICHTS!!!
        Format:
        {{
          "report_id": "{report_id}",
          "items": {{
             "<item_id>": {{ "rating": <0/1>, "evidence": ["..."] }}
          }}
        }}

        ITEMS:
        {block}

        TEXT:
        \"\"\"{report_text}\"\"\"
        """
    ).strip()


def build_summary_prompt(
    items: list,
    personal_data: dict | None = None,
    diagnosis: str | None = None,
) -> str:
    """
    Build a prompt for generating a clinical summary from rated ZEBRA items.

    The summary is designed for clinical professionals reviewing ADHD assessments.
    It focuses on evidence-based findings while maintaining professional clarity.

    Args:
        items: List of dicts with item_id, label, rating, evidence
        personal_data: Optional dict with vorname, nachname
        diagnosis: Optional diagnosis string (e.g., "ADHD", "Subclinical", "No ADHD")
    """
    # Build the items block
    items_text_list = []

    for item in items:
        # Support both Pydantic models (attribute access) and dicts (.get())
        if hasattr(item, "rating"):
            # Pydantic model
            rating = item.rating
            evidence = item.evidence or []
            label = item.label or getattr(item, "item_id", "Unbekannt")
        else:
            # Dict
            rating = item.get("rating", 0)
            evidence = item.get("evidence", [])
            label = item.get("label", item.get("item_id", "Unbekannt"))

        # Skip items with no rating (rating 0 means not present)
        if rating == 0:
            continue

        rating_label = {1: "leicht auffällig", 2: "klinisch auffällig"}.get(
            rating, "auffällig"
        )
        evidence_str = "; ".join(evidence) or "keine spezifische Evidenz"

        # Format item with rating and evidence
        item_text = f"• {label} ({rating_label}): {evidence_str}"
        items_text_list.append(item_text)

    items_block = "\n".join(items_text_list) if items_text_list else "– Keine signifikanten Auffälligkeiten dokumentiert"

    # Build context info
    name_str = ""
    if personal_data:
        # Support both Pydantic models (attribute access) and dicts (.get())
        if hasattr(personal_data, "vorname"):
            # Pydantic model
            vorname = personal_data.vorname or ""
            nachname = personal_data.nachname or ""
        else:
            # Dict
            vorname = personal_data.get("vorname", "")
            nachname = personal_data.get("nachname", "")
        if vorname or nachname:
            name_str = f" für {vorname} {nachname}".strip()

    diagnosis_str = ""
    if diagnosis:
        diagnosis_str = f"\n\nDiagnosegruppe: {diagnosis}"

    return textwrap.dedent(
        f"""
        Du bist ein erfahrener klinischer Psychologe spezialisiert auf ADHS-Diagnostik bei Schulkindern.

        Erstelle eine prägnante, evidence-basierte Zusammenfassung{name_str} für den klinischen Bericht.
        {diagnosis_str}

        DOKUMENTIERTE BEFUNDE AUS SCHULZEUGNISSEN:
        {items_block}

        ANFORDERUNGEN:
        1. Schreibe 2-4 professionelle Absätze (keine Aufzählungen).
        2. Strukturiere nach klinisch relevanten Domänen (z.B. Aufmerksamkeit, Impulsivität, Exekutive Funktionen).
        3. Hebe die auffälligsten Befunde hervor (insbesondere klinisch signifikante).
        4. Beziehe Dich auf konkrete Zeugnisevidenz – zitiere oder paraphrasiere nicht vage.
        5. Verwende sachliche, professionelle Sprache (keine Umgangssprache, keine Spekulation ohne Beleg).
        6. Erwähne auch dokumentierte Stärken/Kompetenzen, wenn relevant (balancierter Bericht).
        7. Gib NUR den Zusammenfassungstext zurück – keine Metadaten, keine JSON, keine Disclaimer.

        ZUSAMMENFASSUNG:
        """
    ).strip()
