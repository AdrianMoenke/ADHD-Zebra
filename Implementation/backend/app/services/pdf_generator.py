# backend/app/services/pdf_generator.py
"""
Professional PDF generator for ZEBRA ADHD Analysis Reports.

This module creates clinical-grade PDF documents with proper medical
document formatting, including headers, footers, and professional styling.

The generated reports include:
    - Patient demographic information
    - ADHD assessment scores (symptom, competence, combination)
    - Clinical interpretations and cutoff comparisons
    - Detailed appendix with per-report item analyses
    - Signature area for clinical sign-off

Architecture
------------
The PDF is built using ReportLab's PLATYPUS (Page Layout and Typography
Using Scripts) framework. Key components:

    - ``MedicalDocTemplate``: Custom BaseDocTemplate with header/footer
    - ``MedicalColors``: Professional color palette for consistent styling
    - ``create_custom_styles()``: ParagraphStyle definitions for typography
    - ``generate_pdf_report()``: Main entry point that assembles the document

Font Handling
-------------
To properly render German characters (ä, ö, ü, ß), this module attempts to
register Unicode-compatible fonts at import time:

    1. DejaVu Sans (preferred, common on Linux)
    2. Arial (fallback for macOS/Windows)
    3. Helvetica (built-in fallback, limited Unicode)

Text Sanitization
-----------------
The ``_sanitize_text()`` function normalizes problematic Unicode characters
(smart quotes, special dashes, zero-width characters) to ensure consistent
rendering across different PDF viewers.
"""
from io import BytesIO
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Callable, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    HRFlowable,
)
from reportlab.platypus.doctemplate import PageTemplate, BaseDocTemplate, Frame
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from app.schemas.report_pdf import PDFReportRequest


# Font Registration for Unicode Support (German characters: äöüß)
_FONTS_REGISTERED = False


def _register_unicode_fonts() -> Optional[str]:
    """
    Register a Unicode-compatible font family for German character support.

    Returns the base font name to use, or None if registration failed
    (in which case we fall back to built-in Helvetica).
    """
    global _FONTS_REGISTERED
    if _FONTS_REGISTERED:
        return "DejaVuSans"

    # Common font paths on different operating systems
    font_search_paths = [
        # macOS system fonts
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
        Path("/System/Library/Fonts/Helvetica.ttc"),
        Path("/Library/Fonts/Arial.ttf"),
        # Linux common paths (DejaVu is widely available)
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
        Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        # Windows
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/DejaVuSans.ttf"),
    ]

    # Try to find DejaVu fonts first (best Unicode support)
    dejavu_paths = {
        "regular": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans.ttf"),
        ],
        "bold": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"),
        ],
        "italic": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans-Oblique.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans-Oblique.ttf"),
        ],
        "bolditalic": [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"),
            Path("/usr/share/fonts/TTF/DejaVuSans-BoldOblique.ttf"),
            Path("/usr/share/fonts/dejavu/DejaVuSans-BoldOblique.ttf"),
        ],
    }

    def find_font(paths: List[Path]) -> Optional[Path]:
        for p in paths:
            if p.exists():
                return p
        return None

    # Try DejaVu first
    regular = find_font(dejavu_paths["regular"])
    if regular:
        try:
            bold = find_font(dejavu_paths["bold"])
            italic = find_font(dejavu_paths["italic"])
            bolditalic = find_font(dejavu_paths["bolditalic"])

            pdfmetrics.registerFont(TTFont("DejaVuSans", str(regular)))
            if bold:
                pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(bold)))
            if italic:
                pdfmetrics.registerFont(TTFont("DejaVuSans-Oblique", str(italic)))
            if bolditalic:
                pdfmetrics.registerFont(TTFont("DejaVuSans-BoldOblique", str(bolditalic)))

            # Register font family for automatic bold/italic switching
            from reportlab.pdfbase.pdfmetrics import registerFontFamily
            registerFontFamily(
                "DejaVuSans",
                normal="DejaVuSans",
                bold="DejaVuSans-Bold" if bold else "DejaVuSans",
                italic="DejaVuSans-Oblique" if italic else "DejaVuSans",
                boldItalic="DejaVuSans-BoldOblique" if bolditalic else "DejaVuSans",
            )

            _FONTS_REGISTERED = True
            return "DejaVuSans"
        except Exception:
            pass

    # Fallback: try to use Arial on macOS/Windows
    arial_paths = {
        "regular": [
            Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
            Path("/Library/Fonts/Arial.ttf"),
            Path("C:/Windows/Fonts/arial.ttf"),
        ],
        "bold": [
            Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
            Path("/Library/Fonts/Arial Bold.ttf"),
            Path("C:/Windows/Fonts/arialbd.ttf"),
        ],
        "italic": [
            Path("/System/Library/Fonts/Supplemental/Arial Italic.ttf"),
            Path("/Library/Fonts/Arial Italic.ttf"),
            Path("C:/Windows/Fonts/ariali.ttf"),
        ],
    }

    regular = find_font(arial_paths["regular"])
    if regular:
        try:
            bold = find_font(arial_paths["bold"])
            italic = find_font(arial_paths["italic"])

            pdfmetrics.registerFont(TTFont("ArialUnicode", str(regular)))
            if bold:
                pdfmetrics.registerFont(TTFont("ArialUnicode-Bold", str(bold)))
            if italic:
                pdfmetrics.registerFont(TTFont("ArialUnicode-Italic", str(italic)))

            from reportlab.pdfbase.pdfmetrics import registerFontFamily
            registerFontFamily(
                "ArialUnicode",
                normal="ArialUnicode",
                bold="ArialUnicode-Bold" if bold else "ArialUnicode",
                italic="ArialUnicode-Italic" if italic else "ArialUnicode",
            )

            _FONTS_REGISTERED = True
            return "ArialUnicode"
        except Exception:
            pass

    # If all else fails, we'll use Helvetica (may not render German chars properly)
    return None


# Try to register fonts at module load time
_UNICODE_FONT = _register_unicode_fonts()

def _get_font_name(style: str = "normal") -> str:
    """
    Get the registered font name for the requested style variant.

    Args:
        style: One of "normal", "bold", "italic", or "bolditalic".

    Returns:
        The ReportLab font name string to use in styles and canvas operations.
    """
    if _UNICODE_FONT == "DejaVuSans":
        return {
            "normal": "DejaVuSans",
            "bold": "DejaVuSans-Bold",
            "italic": "DejaVuSans-Oblique",
            "bolditalic": "DejaVuSans-BoldOblique",
        }.get(style, "DejaVuSans")
    elif _UNICODE_FONT == "ArialUnicode":
        return {
            "normal": "ArialUnicode",
            "bold": "ArialUnicode-Bold",
            "italic": "ArialUnicode-Italic",
        }.get(style, "ArialUnicode")
    else:
        # Fallback to Helvetica
        return {
            "normal": "Helvetica",
            "bold": "Helvetica-Bold",
            "italic": "Helvetica-Oblique",
            "bolditalic": "Helvetica-BoldOblique",
        }.get(style, "Helvetica")



# Text Sanitization for PDF (handle special Unicode characters)
def _sanitize_text(text: str) -> str:
    """
    Normalize special Unicode characters that may not render in all fonts.

    This handles:
    - Smart/curly quotes → straight quotes
    - German quotation marks → straight quotes
    - Special dashes → regular hyphen/dash
    - Non-breaking spaces → regular spaces
    - Ellipsis → three dots
    - Other problematic characters
    - Any remaining non-printable or unusual Unicode → removed/replaced
    """
    if not text:
        return text

    replacements = {
        # German and smart quotation marks
        '„': '"',      # U+201E DOUBLE LOW-9 QUOTATION MARK
        '"': '"',      # U+201C LEFT DOUBLE QUOTATION MARK
        '"': '"',      # U+201D RIGHT DOUBLE QUOTATION MARK
        '‚': "'",      # U+201A SINGLE LOW-9 QUOTATION MARK
        ''': "'",      # U+2018 LEFT SINGLE QUOTATION MARK
        ''': "'",      # U+2019 RIGHT SINGLE QUOTATION MARK
        '«': '"',      # U+00AB LEFT-POINTING DOUBLE ANGLE QUOTATION MARK
        '»': '"',      # U+00BB RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK
        '‹': "'",      # U+2039 SINGLE LEFT-POINTING ANGLE QUOTATION MARK
        '›': "'",      # U+203A SINGLE RIGHT-POINTING ANGLE QUOTATION MARK

        # Dashes
        '–': '-',      # U+2013 EN DASH
        '—': '-',      # U+2014 EM DASH
        '‒': '-',      # U+2012 FIGURE DASH
        '―': '-',      # U+2015 HORIZONTAL BAR
        '‐': '-',      # U+2010 HYPHEN
        '‑': '-',      # U+2011 NON-BREAKING HYPHEN
        '⁃': '-',      # U+2043 HYPHEN BULLET
        '﹘': '-',      # U+FE58 SMALL EM DASH
        '﹣': '-',      # U+FE63 SMALL HYPHEN-MINUS
        '－': '-',      # U+FF0D FULLWIDTH HYPHEN-MINUS

        # Spaces
        '\u00A0': ' ', # NON-BREAKING SPACE
        '\u2002': ' ', # EN SPACE
        '\u2003': ' ', # EM SPACE
        '\u2004': ' ', # THREE-PER-EM SPACE
        '\u2005': ' ', # FOUR-PER-EM SPACE
        '\u2006': ' ', # SIX-PER-EM SPACE
        '\u2007': ' ', # FIGURE SPACE
        '\u2008': ' ', # PUNCTUATION SPACE
        '\u2009': ' ', # THIN SPACE
        '\u200A': ' ', # HAIR SPACE
        '\u200B': '',  # ZERO WIDTH SPACE (remove)
        '\u200C': '',  # ZERO WIDTH NON-JOINER (remove)
        '\u200D': '',  # ZERO WIDTH JOINER (remove)
        '\u202F': ' ', # NARROW NO-BREAK SPACE
        '\u205F': ' ', # MEDIUM MATHEMATICAL SPACE
        '\u2060': '',  # WORD JOINER (remove)
        '\u3000': ' ', # IDEOGRAPHIC SPACE
        '\uFEFF': '',  # ZERO WIDTH NO-BREAK SPACE / BOM (remove)

        # Other punctuation
        '…': '...',    # U+2026 HORIZONTAL ELLIPSIS
        '•': '-',      # U+2022 BULLET
        '‣': '-',      # U+2023 TRIANGULAR BULLET
        '⁃': '-',      # U+2043 HYPHEN BULLET
        '◦': '-',      # U+25E6 WHITE BULLET
        '·': '.',      # U+00B7 MIDDLE DOT
        '․': '.',      # U+2024 ONE DOT LEADER
        '‥': '..',     # U+2025 TWO DOT LEADER
        '′': "'",      # U+2032 PRIME
        '″': '"',      # U+2033 DOUBLE PRIME
        '‴': '"',      # U+2034 TRIPLE PRIME
        '⁄': '/',      # U+2044 FRACTION SLASH
        '∕': '/',      # U+2215 DIVISION SLASH
        '⧸': '/',      # U+29F8 BIG SOLIDUS
        '−': '-',      # U+2212 MINUS SIGN
        '×': 'x',      # U+00D7 MULTIPLICATION SIGN
        '÷': '/',      # U+00F7 DIVISION SIGN
        '±': '+/-',    # U+00B1 PLUS-MINUS SIGN
        '≈': '~',      # U+2248 ALMOST EQUAL TO
        '≠': '!=',     # U+2260 NOT EQUAL TO
        '≤': '<=',     # U+2264 LESS-THAN OR EQUAL TO
        '≥': '>=',     # U+2265 GREATER-THAN OR EQUAL TO
        '→': '->',     # U+2192 RIGHTWARDS ARROW
        '←': '<-',     # U+2190 LEFTWARDS ARROW
        '↔': '<->',    # U+2194 LEFT RIGHT ARROW
        '⇒': '=>',     # U+21D2 RIGHTWARDS DOUBLE ARROW
        '™': '(TM)',   # U+2122 TRADE MARK SIGN
        '©': '(c)',    # U+00A9 COPYRIGHT SIGN
        '®': '(R)',    # U+00AE REGISTERED SIGN
        '°': ' Grad',  # U+00B0 DEGREE SIGN
        '№': 'Nr.',    # U+2116 NUMERO SIGN
        '†': '*',      # U+2020 DAGGER
        '‡': '**',     # U+2021 DOUBLE DAGGER
        '§': 'Par.',   # U+00A7 SECTION SIGN (keep for German legal refs)
        '¶': 'Abs.',   # U+00B6 PILCROW SIGN
        '‖': '||',     # U+2016 DOUBLE VERTICAL LINE
        '¦': '|',      # U+00A6 BROKEN BAR
        '¬': '-',      # U+00AC NOT SIGN
        '¡': '!',      # U+00A1 INVERTED EXCLAMATION MARK
        '¿': '?',      # U+00BF INVERTED QUESTION MARK
        'ﬁ': 'fi',     # U+FB01 LATIN SMALL LIGATURE FI
        'ﬂ': 'fl',     # U+FB02 LATIN SMALL LIGATURE FL
        'ﬀ': 'ff',     # U+FB00 LATIN SMALL LIGATURE FF
        'ﬃ': 'ffi',    # U+FB03 LATIN SMALL LIGATURE FFI
        'ﬄ': 'ffl',    # U+FB04 LATIN SMALL LIGATURE FFL
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    # Don't use aggressive whitelist filtering - it removes too many valid characters
    # Just return the text with explicit replacements applied
    return text


def _insert_break_opportunities(text: str, *, max_run: int = 40, break_char: str = "\u200b") -> str:
    """
    Insert invisible break opportunities into very long "words" to prevent PDF layout overflow.

    ReportLab wraps on whitespace, but long unbroken runs (e.g. URLs, IDs, OCR artifacts)
    can overflow table cells and margins. We insert a zero-width space every `max_run`
    characters *within a run*.
    """
    if not text:
        return text

    out: List[str] = []
    run_len = 0

    # Characters after which a line break is usually acceptable (helps URLs/paths).
    break_after = {"/", "\\", "-", "_", ".", ",", ":", ";", ")", "]", "}"}

    for ch in text:
        out.append(ch)

        if ch.isspace():
            run_len = 0
            continue

        run_len += 1
        if ch in break_after:
            run_len = 0
            continue

        if run_len >= max_run:
            out.append(break_char)
            run_len = 0

    return "".join(out)


def _escape_for_paragraph(text: str) -> str:
    """
    Sanitize text and escape XML characters for ReportLab Paragraph.

    Combines _sanitize_text() with XML entity escaping.
    Essential for preventing crashes with characters like '&' and '<'.
    """
    if not text:
        return ""
    # 1. Typography normalization
    clean = _sanitize_text(text)
    # 1b. Prevent layout overflow on long unbroken strings (URLs, OCR artifacts)
    clean = _insert_break_opportunities(clean)
    # 2. XML escaping (must replace & first)
    clean = clean.replace("&", "&amp;")
    clean = clean.replace("<", "&lt;")
    clean = clean.replace(">", "&gt;")
    return clean



# Color Palette


class MedicalColors:
    """
    Professional color palette for clinical documents.

    This palette follows medical document conventions with muted, professional
    tones. Colors are organized by purpose:

    Attributes:
        PRIMARY: Dark blue for main headings and emphasis.
        SECONDARY: Medium blue for subheadings.
        ACCENT: Light blue for highlights and links.
        HEADER_BG: Light gray-blue background for table headers.
        ROW_ALT: Very light gray for alternating table rows.
        BORDER/BORDER_DARK: Gray tones for table borders.
        TEXT_PRIMARY/SECONDARY/MUTED: Text color hierarchy.
        SUCCESS/WARNING/DANGER: Semantic colors for status indicators.
    """

    PRIMARY = colors.HexColor("#1a365d")       # Dark blue - headers
    SECONDARY = colors.HexColor("#2c5282")     # Medium blue - subheaders
    ACCENT = colors.HexColor("#3182ce")        # Light blue - highlights

    HEADER_BG = colors.HexColor("#e2e8f0")     # Light gray-blue - table headers
    ROW_ALT = colors.HexColor("#f7fafc")       # Very light gray - alternating rows
    BORDER = colors.HexColor("#cbd5e0")        # Medium gray - borders
    BORDER_DARK = colors.HexColor("#a0aec0")   # Darker gray - outer borders

    TEXT_PRIMARY = colors.HexColor("#1a202c")  # Near black - main text
    TEXT_SECONDARY = colors.HexColor("#4a5568") # Gray - secondary text
    TEXT_MUTED = colors.HexColor("#718096")    # Light gray - muted text

    SUCCESS = colors.HexColor("#38a169")       # Green - positive indicators
    WARNING = colors.HexColor("#d69e2e")       # Yellow - warnings
    DANGER = colors.HexColor("#c53030")        # Red - alerts


# PDF Translations
PDF_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "de": {
        "title": "ZEBRA ADHS-Analyse",
        "subtitle": "Zeugnis-basierte Einschätzung von ADHS-bezogenen Auffälligkeiten",
        "personal_data": "Personenbezogene Daten",
        "first_name": "Vorname",
        "last_name": "Nachname",
        "patient_id": "Patienten-ID",
        "class": "Klasse",
        "school": "Schule",
        "support_focus": "Förderschwerpunkt",
        "gender": "Geschlecht",
        "gender_male": "männlich",
        "gender_female": "weiblich",
        "gender_diverse": "divers",
        "class_repeated": "Klasse wiederholt",
        "yes": "Ja",
        "no": "Nein",
        "diagnosis": "Resultat",
        "clinical_summary": "Klinische Zusammenfassung",
        "raw_scores": "1. Bildung Rohwerte",
        "raw_sum": "Rohsumme",
        "num_reports": "Anzahl Zeugnisse",
        "score": "Score",
        "symptom_score": "Symptomscore",
        "competence_score": "Kompetenzscore",
        "combination_score": "Kombinationsscore",
        "sum_clinical": "Summe klinische Kriterien",
        "sum_subclinical": "Summe subklinische Kriterien",
        "sum_symptoms": "Summe Symptome",
        "sum": "Summe",
        "sum_neurotypical": "Summe neurotypische Kriterien",
        "raw_value": "Rohwert",
        "result": "Ergebnis",
        "cutoff_interpretation": "2. Cut-off-Werte und Interpretation",
        "cutoff": "Cut-off",
        "criterion_met": "Kriterium erfüllt",
        "symptoms": "Symptome",
        "competences": "Kompetenzen",
        "combination": "Kombination",
        "criterion_yes": "Ja",
        "criterion_no": "Nein",
        "school_report": "Schulzeugnis",
        "report_type": "Zeugnisart",
        "semester": "Halbjahr",
        "school_year": "Schuljahr",
        "original_text": "Zeugnistext",
        "item": "Item",
        "rating": "Bewertung",
        "evidence": "Evidenz",
        "notes": "Klinische Anmerkungen",
        "prediction_model": "Analysemethode",
        "page": "Seite",
        "of": "von",
        "generated": "Erstellt am",
        "confidential": "Vertraulich – Nur für klinische Verwendung",
        "signature_area": "Unterschrift / Stempel",
        "date_location": "Ort, Datum",
        "examiner": "Untersuchende Person",
        "report_details": "Zeugnisdetails",
        "analysis_results": "Analyseergebnisse",
        "appendix": "Anhang: Zeugnisanalysen",
    },
    "en": {
        "title": "ZEBRA ADHD Analysis",
        "subtitle": "Report-based Assessment of ADHD-related Characteristics",
        "personal_data": "Personal Information",
        "first_name": "First Name",
        "last_name": "Last Name",
        "patient_id": "Patient ID",
        "class": "Class",
        "school": "School",
        "support_focus": "Support Focus",
        "gender": "Gender",
        "gender_male": "male",
        "gender_female": "female",
        "gender_diverse": "diverse",
        "class_repeated": "Class Repeated",
        "yes": "Yes",
        "no": "No",
        "diagnosis": "Result",
        "clinical_summary": "Clinical Summary",
        "raw_scores": "1. Raw Score Calculation",
        "raw_sum": "Raw Sum",
        "num_reports": "Number of Reports",
        "score": "Score",
        "symptom_score": "Symptom Score",
        "competence_score": "Competence Score",
        "combination_score": "Combination Score",
        "sum_clinical": "Sum clinical criteria",
        "sum_subclinical": "Sum subclinical criteria",
        "sum_symptoms": "Sum symptoms",
        "sum": "Sum",
        "sum_neurotypical": "Sum neurotypical criteria",
        "raw_value": "Raw value",
        "result": "Result",
        "cutoff_interpretation": "2. Cut-off Values and Interpretation",
        "cutoff": "Cut-off",
        "criterion_met": "Criterion Met",
        "symptoms": "Symptoms",
        "competences": "Competences",
        "combination": "Combination",
        "criterion_yes": "Yes",
        "criterion_no": "No",
        "school_report": "School Report",
        "report_type": "Report Type",
        "semester": "Semester",
        "school_year": "School Year",
        "original_text": "Report Text",
        "item": "Item",
        "rating": "Rating",
        "evidence": "Evidence",
        "notes": "Clinical Notes",
        "prediction_model": "Analysis Method",
        "page": "Page",
        "of": "of",
        "generated": "Generated on",
        "confidential": "Confidential – For Clinical Use Only",
        "signature_area": "Signature / Stamp",
        "date_location": "Location, Date",
        "examiner": "Examiner",
        "report_details": "Report Details",
        "analysis_results": "Analysis Results",
        "appendix": "Appendix: Report Analyses",
    },
}


# Custom PDF Styles

def create_custom_styles() -> Dict[str, ParagraphStyle]:
    """
    Create the complete set of paragraph styles for ZEBRA reports.

    Returns:
        Dictionary mapping style names to ParagraphStyle objects:
            - DocTitle/DocSubtitle: Document header styles
            - SectionHeader/SubsectionHeader: Hierarchical headings
            - BodyText/Summary/ReportText: Content text styles
            - Diagnosis: Highlighted box for assessment result
            - TableHeader/TableCell/Evidence: Table content styles
            - FieldLabel/FieldValue: Form-style label/value pairs
            - Meta/Footer/Confidential: Supporting text styles
    """
    base_styles = getSampleStyleSheet()

    # Get font names based on what's available
    font_normal = _get_font_name("normal")
    font_bold = _get_font_name("bold")

    custom = {}

    # Document title
    custom["DocTitle"] = ParagraphStyle(
        "DocTitle",
        parent=base_styles["Title"],
        fontSize=20,
        textColor=MedicalColors.PRIMARY,
        spaceAfter=2*mm,
        alignment=TA_CENTER,
        fontName=font_bold,
    )

    # Document subtitle
    custom["DocSubtitle"] = ParagraphStyle(
        "DocSubtitle",
        parent=base_styles["Normal"],
        fontSize=11,
        textColor=MedicalColors.TEXT_SECONDARY,
        spaceAfter=6*mm,
        alignment=TA_CENTER,
        fontName=font_normal,
    )

    # Section headers (Heading1 equivalent)
    custom["SectionHeader"] = ParagraphStyle(
        "SectionHeader",
        parent=base_styles["Heading1"],
        fontSize=14,
        textColor=MedicalColors.PRIMARY,
        spaceBefore=8*mm,
        spaceAfter=4*mm,
        fontName=font_bold,
        borderPadding=(0, 0, 2*mm, 0),
    )

    # Subsection headers
    custom["SubsectionHeader"] = ParagraphStyle(
        "SubsectionHeader",
        parent=base_styles["Heading2"],
        fontSize=12,
        textColor=MedicalColors.SECONDARY,
        spaceBefore=5*mm,
        spaceAfter=3*mm,
        fontName=font_bold,
    )

    # Normal body text
    custom["BodyText"] = ParagraphStyle(
        "BodyText",
        parent=base_styles["Normal"],
        fontSize=10,
        textColor=MedicalColors.TEXT_PRIMARY,
        spaceBefore=1*mm,
        spaceAfter=2*mm,
        leading=14,
        fontName=font_normal,
    )

    # Emphasized/important text
    custom["Emphasis"] = ParagraphStyle(
        "Emphasis",
        parent=base_styles["Normal"],
        fontSize=11,
        textColor=MedicalColors.PRIMARY,
        fontName=font_bold,
        spaceBefore=2*mm,
        spaceAfter=2*mm,
    )

    # Diagnosis text - prominent display
    custom["Diagnosis"] = ParagraphStyle(
        "Diagnosis",
        parent=base_styles["Normal"],
        fontSize=12,
        textColor=MedicalColors.PRIMARY,
        fontName=font_bold,
        spaceBefore=3*mm,
        spaceAfter=3*mm,
        borderWidth=1,
        borderColor=MedicalColors.BORDER,
        borderPadding=8,
        backColor=MedicalColors.ROW_ALT,
    )

    # Clinical summary text
    custom["Summary"] = ParagraphStyle(
        "Summary",
        parent=base_styles["Normal"],
        fontSize=10,
        textColor=MedicalColors.TEXT_PRIMARY,
        leading=15,
        spaceBefore=2*mm,
        spaceAfter=4*mm,
        leftIndent=5*mm,
        rightIndent=5*mm,
        fontName=font_normal,
    )

    # Report text (original Zeugnis text)
    custom["ReportText"] = ParagraphStyle(
        "ReportText",
        parent=base_styles["Normal"],
        fontSize=9,
        textColor=MedicalColors.TEXT_SECONDARY,
        leading=13,
        spaceBefore=2*mm,
        spaceAfter=3*mm,
        leftIndent=3*mm,
        borderLeftWidth=2,
        borderLeftColor=MedicalColors.BORDER,
        borderPadding=(3*mm, 0, 0, 3*mm),
        fontName=font_normal,
    )

    # Table header style
    custom["TableHeader"] = ParagraphStyle(
        "TableHeader",
        parent=base_styles["Normal"],
        fontSize=9,
        textColor=MedicalColors.PRIMARY,
        fontName=font_bold,
        alignment=TA_LEFT,
    )

    # Table cell style
    custom["TableCell"] = ParagraphStyle(
        "TableCell",
        parent=base_styles["Normal"],
        fontSize=9,
        textColor=MedicalColors.TEXT_PRIMARY,
        fontName=font_normal,
        leading=12,
    )

    # Evidence text in tables
    custom["Evidence"] = ParagraphStyle(
        "Evidence",
        parent=base_styles["Normal"],
        fontSize=8,
        textColor=MedicalColors.TEXT_SECONDARY,
        fontName=font_normal,
        leading=11,
        leftIndent=2*mm,
    )

    # Meta information (dates, model info, etc.)
    custom["Meta"] = ParagraphStyle(
        "Meta",
        parent=base_styles["Normal"],
        fontSize=9,
        textColor=MedicalColors.TEXT_MUTED,
        fontName=font_normal,  # Use normal font - italic variants may not be available
    )

    # Footer/Header text
    custom["Footer"] = ParagraphStyle(
        "Footer",
        parent=base_styles["Normal"],
        fontSize=8,
        textColor=MedicalColors.TEXT_MUTED,
        fontName=font_normal,
    )

    # Confidential notice
    custom["Confidential"] = ParagraphStyle(
        "Confidential",
        parent=base_styles["Normal"],
        fontSize=8,
        textColor=MedicalColors.TEXT_MUTED,
        fontName=font_normal,  # Use normal font - italic variants may not be available
        alignment=TA_CENTER,
    )

    # Label in forms
    custom["FieldLabel"] = ParagraphStyle(
        "FieldLabel",
        parent=base_styles["Normal"],
        fontSize=9,
        textColor=MedicalColors.TEXT_SECONDARY,
        fontName=font_bold,
    )

    # Value in forms
    custom["FieldValue"] = ParagraphStyle(
        "FieldValue",
        parent=base_styles["Normal"],
        fontSize=10,
        textColor=MedicalColors.TEXT_PRIMARY,
        fontName=font_normal,
    )

    return custom


# Custom PDF Table Styles
def get_professional_table_style(has_header: bool = True, alternate_rows: bool = True) -> TableStyle:
    """
    Create a general-purpose table style with professional formatting.

    Args:
        has_header: If True, applies distinct styling to the first row.
        alternate_rows: Reserved for future alternating row colors.

    Returns:
        TableStyle with borders, padding, and optional header formatting.
    """
    font_bold = _get_font_name("bold")

    commands = [
        # Outer border
        ("BOX", (0, 0), (-1, -1), 1, MedicalColors.BORDER_DARK),
        # Inner grid - lighter
        ("INNERGRID", (0, 0), (-1, -1), 0.5, MedicalColors.BORDER),
        # Padding
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        # Alignment
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]

    if has_header:
        commands.extend([
            ("BACKGROUND", (0, 0), (-1, 0), MedicalColors.HEADER_BG),
            ("TEXTCOLOR", (0, 0), (-1, 0), MedicalColors.PRIMARY),
            ("FONTNAME", (0, 0), (-1, 0), font_bold),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
            ("TOPPADDING", (0, 0), (-1, 0), 8),
            # Slightly thicker line below header
            ("LINEBELOW", (0, 0), (-1, 0), 1, MedicalColors.BORDER_DARK),
        ])

    return TableStyle(commands)


def get_scores_table_style() -> TableStyle:
    """
    Create table style optimized for numerical score displays.

    Features centered value columns, bold labels in the first column,
    and consistent padding for readability.
    """
    font_bold = _get_font_name("bold")

    return TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, MedicalColors.BORDER_DARK),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, MedicalColors.BORDER),
        ("BACKGROUND", (0, 0), (-1, 0), MedicalColors.HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), MedicalColors.PRIMARY),
        ("FONTNAME", (0, 0), (-1, 0), font_bold),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("LINEBELOW", (0, 0), (-1, 0), 1, MedicalColors.BORDER_DARK),
        # First column (labels) bold
        ("FONTNAME", (0, 1), (0, -1), font_bold),
        ("TEXTCOLOR", (0, 1), (0, -1), MedicalColors.TEXT_PRIMARY),
    ])


def get_personal_data_table_style() -> TableStyle:
    """
    Create table style for the patient demographics section.

    Uses a 4-column layout with alternating label/value columns,
    where label columns have a subtle background highlight.
    """
    font_bold = _get_font_name("bold")

    return TableStyle([
        ("BOX", (0, 0), (-1, -1), 1, MedicalColors.BORDER_DARK),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, MedicalColors.BORDER),
        # Label columns (0, 2) - gray background
        ("BACKGROUND", (0, 0), (0, -1), MedicalColors.HEADER_BG),
        ("BACKGROUND", (2, 0), (2, -1), MedicalColors.HEADER_BG),
        ("FONTNAME", (0, 0), (0, -1), font_bold),
        ("FONTNAME", (2, 0), (2, -1), font_bold),
        ("TEXTCOLOR", (0, 0), (0, -1), MedicalColors.TEXT_SECONDARY),
        ("TEXTCOLOR", (2, 0), (2, -1), MedicalColors.TEXT_SECONDARY),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        # Padding
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ])


# Custom PDF Document Template
class MedicalDocTemplate(BaseDocTemplate):
    """
    Custom ReportLab document template with clinical header and footer.

    Each page includes:
        - Header: Document title (left) and patient name (right)
        - Footer: Confidentiality notice, generation date, and page number

    Args:
        filename: Output file path or BytesIO buffer.
        patient_name: Patient's full name for the header.
        doc_title: Document title shown in header.
        translations: Dictionary of localized UI strings.
        **kwargs: Additional arguments passed to BaseDocTemplate.
    """

    def __init__(self, filename, patient_name: str, doc_title: str, translations: Dict[str, str], **kwargs):
        self.patient_name = patient_name
        self.doc_title = doc_title
        self.t = translations
        self.generation_date = datetime.now().strftime("%d.%m.%Y %H:%M")
        super().__init__(filename, **kwargs)

        # Create frame for content
        frame = Frame(
            self.leftMargin,
            self.bottomMargin + 15*mm,  # Leave space for footer
            self.width,
            self.height - 25*mm,  # Leave space for header and footer
            id="main",
        )

        template = PageTemplate(
            id="medical",
            frames=[frame],
            onPage=self._add_header_footer,
        )
        self.addPageTemplates([template])

    def _add_header_footer(self, canvas, doc):
        """
        Render the header and footer elements on the current page.

        Called automatically by ReportLab during document build via the
        PageTemplate's onPage callback.
        """
        canvas.saveState()

        # Get appropriate fonts
        font_normal = _get_font_name("normal")
        font_bold = _get_font_name("bold")

        page_width, page_height = A4

        # --- Header ---
        # Top line
        canvas.setStrokeColor(MedicalColors.PRIMARY)
        canvas.setLineWidth(2)
        canvas.line(
            self.leftMargin,
            page_height - 15*mm,
            page_width - self.rightMargin,
            page_height - 15*mm,
        )

        # Document title (left)
        canvas.setFont(font_bold, 9)
        canvas.setFillColor(MedicalColors.PRIMARY)
        canvas.drawString(self.leftMargin, page_height - 12*mm, self.doc_title)

        # Patient name (right)
        if self.patient_name:
            canvas.setFont(font_normal, 9)
            canvas.setFillColor(MedicalColors.TEXT_SECONDARY)
            canvas.drawRightString(
                page_width - self.rightMargin,
                page_height - 12*mm,
                self.patient_name,
            )

        # --- Footer ---
        footer_y = 12*mm

        # Bottom line
        canvas.setStrokeColor(MedicalColors.BORDER)
        canvas.setLineWidth(0.5)
        canvas.line(
            self.leftMargin,
            footer_y + 5*mm,
            page_width - self.rightMargin,
            footer_y + 5*mm,
        )

        # Confidential notice (center)
        canvas.setFont(font_normal, 7)
        canvas.setFillColor(MedicalColors.TEXT_MUTED)
        canvas.drawCentredString(
            page_width / 2,
            footer_y,
            self.t["confidential"],
        )

        # Generation date (left)
        canvas.setFont(font_normal, 7)
        canvas.drawString(
            self.leftMargin,
            footer_y - 4*mm,
            f"{self.t['generated']}: {self.generation_date}",
        )

        # Page number (right)
        page_num = canvas.getPageNumber()
        canvas.drawRightString(
            page_width - self.rightMargin,
            footer_y - 4*mm,
            f"{self.t['page']} {page_num}",
        )

        canvas.restoreState()


# Custom PDF Section Divider
def create_section_divider() -> HRFlowable:
    """Create a horizontal rule flowable for visual section separation."""
    return HRFlowable(
        width="100%",
        thickness=0.5,
        color=MedicalColors.BORDER,
        spaceBefore=4*mm,
        spaceAfter=4*mm,
    )


# Main PDF Generation Function
def generate_pdf_report(data: PDFReportRequest) -> BytesIO:
    """
    Generate a complete ZEBRA ADHD analysis report as a PDF document.

    This is the main entry point for PDF generation. It assembles all report
    sections into a professional clinical document.

    Args:
        data: PDFReportRequest containing:
            - personal_data: Patient demographics (optional)
            - summary: Assessment scores, cutoffs, and diagnosis
            - reports: List of analyzed school reports with item ratings
            - language: "de" or "en" for localization

    Returns:
        BytesIO buffer containing the complete PDF, ready for streaming
        to the client or saving to disk.

    Document Structure:
        1. Title and subtitle
        2. Personal data table (if provided)
        3. Diagnosis result (highlighted)
        4. Clinical summary (if available)
        5. Score tables (raw scores and cutoff interpretation)
        6. Clinical notes (if any)
        7. Appendix: Detailed per-report analyses
        8. Signature area
    """
    # Get translations for the requested language (default to German)
    lang = data.language if data.language in PDF_TRANSLATIONS else "de"
    t = PDF_TRANSLATIONS[lang]
    styles = create_custom_styles()

    buf = BytesIO()

    # Determine patient name for header
    patient_name = ""
    if data.personal_data:
        pd = data.personal_data
        parts = []
        if pd.nachname:
            parts.append(_sanitize_text(pd.nachname))
        if pd.vorname:
            parts.append(_sanitize_text(pd.vorname))
        patient_name = ", ".join(parts) if parts else ""
        if pd.patient_id:
            pid = _sanitize_text(pd.patient_id)
            patient_name = f"{patient_name} (ID: {pid})" if patient_name else f"ID: {pid}"

    # Create document with custom template
    doc = MedicalDocTemplate(
        buf,
        patient_name=patient_name,
        doc_title=t["title"],
        translations=t,
        pagesize=A4,
        leftMargin=20*mm,
        rightMargin=20*mm,
        topMargin=25*mm,
        bottomMargin=25*mm,
    )

    story: List[object] = []
    summary = data.summary

    # Title Block
    story.append(Paragraph(t["title"], styles["DocTitle"]))
    story.append(Paragraph(t["subtitle"], styles["DocSubtitle"]))
    story.append(Spacer(1, 3*mm))

    # Personal Data Section
    if data.personal_data:
        pd = data.personal_data
        story.append(Paragraph(t["personal_data"], styles["SectionHeader"]))

        personal_table_data = [
            [
                Paragraph(f"<b>{t['last_name']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.nachname) or "–", styles["TableCell"]),
                Paragraph(f"<b>{t['first_name']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.vorname) or "–", styles["TableCell"]),
            ],
            [
                Paragraph(f"<b>{t['patient_id']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.patient_id) or "–", styles["TableCell"]),
                "",
                "",
            ],
            [
                Paragraph(f"<b>{t['school']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.schule) or "–", styles["TableCell"]),
                Paragraph(f"<b>{t['class']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.klasse) or "–", styles["TableCell"]),
            ],
            [
                Paragraph(f"<b>{t['gender']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.geschlecht) or "–", styles["TableCell"]),
                Paragraph(f"<b>{t['support_focus']}</b>", styles["TableCell"]),
                Paragraph(_escape_for_paragraph(pd.foerderschwerpunkt) or "–", styles["TableCell"]),
            ],
            [
                Paragraph(f"<b>{t['class_repeated']}</b>", styles["TableCell"]),
                Paragraph(t["yes"] if pd.klasse_wiederholt else t["no"], styles["TableCell"]),
                "",
                "",
            ],
        ]

        personal_tbl = Table(
            personal_table_data,
            colWidths=[35*mm, 50*mm, 35*mm, 50*mm],
            hAlign="LEFT",
        )
        personal_tbl.setStyle(get_personal_data_table_style())
        story.append(personal_tbl)

    # Diagnosis - Prominent Display
    story.append(Spacer(1, 5*mm))
    diagnosis_text = f"<b>{t['diagnosis']}:</b>  {_escape_for_paragraph(summary.diagnosis)}"
    story.append(Paragraph(diagnosis_text, styles["Diagnosis"]))

    # Clinical Summary (if available)
    llm_summary = _escape_for_paragraph((summary.llm_summary or "").strip())
    if llm_summary:
        story.append(Spacer(1, 4*mm))
        story.append(Paragraph(t["clinical_summary"], styles["SubsectionHeader"]))
        story.append(Paragraph(
            llm_summary.replace("\n", "<br/>"),
            styles["Summary"],
        ))

    story.append(create_section_divider())

    # Analysis Results Section
    story.append(Paragraph(t["analysis_results"], styles["SectionHeader"]))

    # --- Raw Scores Table (ZEBRA Template Format) ---
    story.append(Paragraph(t["raw_scores"], styles["SubsectionHeader"]))

    # Correct formula: clinical items count double
    symptom_raw = 2 * summary.clinical_count + summary.subclinical_count
    competence_raw = summary.neurotypical_count

    # Build template-style table with formulas
    raw_table_data = [
        # Symptom-score row (spanning multiple cells for formula)
        [
            t["symptom_score"],
            Paragraph(
                f'2 × <b>{summary.clinical_count}</b> + <b>{summary.subclinical_count}</b> = <b>{symptom_raw}</b><br/>'
                f'<font size="8">({t["sum_clinical"]}) + ({t["sum_subclinical"]}) = ({t["sum_symptoms"]})</font>',
                styles["TableCell"]
            ),
            Paragraph(
                f'<b>{symptom_raw}</b> / <b>{summary.num_reports}</b> = <b>{summary.symptom_score:.2f}</b><br/>'
                f'<font size="8">({t["sum"]}) / ({t["num_reports"]}) = ({t["symptom_score"]})</font>',
                styles["TableCell"]
            ),
        ],
        # Competence-score row
        [
            t["competence_score"],
            "",
            Paragraph(
                f'<b>{competence_raw}</b> / <b>{summary.num_reports}</b> = <b>{summary.competence_score:.2f}</b><br/>'
                f'<font size="8">({t["sum_neurotypical"]}) / ({t["num_reports"]}) = ({t["competence_score"]})</font>',
                styles["TableCell"]
            ),
        ],
        # Combination-score row
        [
            t["combination_score"],
            "",
            Paragraph(
                f'<b>{summary.symptom_score:.2f}</b> − <b>{summary.competence_score:.2f}</b> = <b>{summary.combination_score:.2f}</b><br/>'
                f'<font size="8">({t["symptom_score"]}) − ({t["competence_score"]}) = ({t["combination_score"]})</font>',
                styles["TableCell"]
            ),
        ],
    ]

    raw_tbl = Table(
        raw_table_data,
        colWidths=[35*mm, 65*mm, 70*mm],
        hAlign="LEFT",
    )
    raw_style = TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), MedicalColors.ROW_ALT),
        ("FONTNAME", (0, 0), (-1, -1), _get_font_name("normal")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), MedicalColors.TEXT_PRIMARY),
        ("ALIGN", (0, 0), (0, -1), "LEFT"),
        ("ALIGN", (1, 0), (-1, -1), "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.5, MedicalColors.BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ])
    raw_tbl.setStyle(raw_style)
    story.append(raw_tbl)
    story.append(Spacer(1, 6*mm))

    # --- Cutoff Values and Interpretation (Template Format) ---
    story.append(Paragraph(t["cutoff_interpretation"], styles["SubsectionHeader"]))

    symptom_flag = summary.symptom_score > summary.symptom_cutoff
    competence_flag = summary.competence_score < summary.competence_cutoff
    combination_flag = summary.combination_score > summary.combination_cutoff

    def format_criterion(met: bool) -> str:
        """Format criterion result with color indicator."""
        if met:
            return f'<font color="{MedicalColors.SUCCESS.hexval()}">{t["criterion_yes"]} ✓</font>'
        else:
            return f'<font color="{MedicalColors.TEXT_MUTED.hexval()}">{t["criterion_no"]}</font>'

    # Template format: columns are Symptoms, Competences, Combination
    # Rows are: header, Rohwert (raw value), Cut-Off, Ergebnis (result)
    cutoff_table_data = [
        # Header row
        ["", t["symptoms"], t["competences"], t["combination"]],
        # Rohwert (raw value) row
        [
            t["raw_value"],
            f"{summary.symptom_score:.2f}",
            f"{summary.competence_score:.2f}",
            f"{summary.combination_score:.2f}",
        ],
        # Cut-Off row
        [
            t["cutoff"],
            f"> {summary.symptom_cutoff:.2f}",
            f"< {summary.competence_cutoff:.2f}",
            f"> {summary.combination_cutoff:.2f}",
        ],
        # Ergebnis (result) row
        [
            t["result"],
            Paragraph(format_criterion(symptom_flag), styles["TableCell"]),
            Paragraph(format_criterion(competence_flag), styles["TableCell"]),
            Paragraph(format_criterion(combination_flag), styles["TableCell"]),
        ],
    ]

    cutoff_tbl = Table(
        cutoff_table_data,
        colWidths=[30*mm, 40*mm, 40*mm, 40*mm],
        hAlign="LEFT",
    )
    cutoff_style = get_scores_table_style()
    # Add conditional column coloring based on criterion met
    cutoff_style.add("BACKGROUND", (1, 1), (1, 3),
                     MedicalColors.ROW_ALT if symptom_flag else colors.white)
    cutoff_style.add("BACKGROUND", (2, 1), (2, 3),
                     MedicalColors.ROW_ALT if competence_flag else colors.white)
    cutoff_style.add("BACKGROUND", (3, 1), (3, 3),
                     MedicalColors.ROW_ALT if combination_flag else colors.white)
    cutoff_tbl.setStyle(cutoff_style)
    story.append(cutoff_tbl)

    # Clinical Notes
    notes = _escape_for_paragraph((summary.notes or "").strip())
    if notes:
        story.append(Spacer(1, 6*mm))
        story.append(Paragraph(t["notes"], styles["SubsectionHeader"]))
        story.append(Paragraph(
            notes.replace("\n", "<br/>"),
            styles["Summary"],
        ))

    # Appendix: Detailed Report Analyses
    if data.reports:
        story.append(PageBreak())
        story.append(Paragraph(t["appendix"], styles["SectionHeader"]))

        for idx, rep in enumerate(data.reports):
            if idx > 0:
                story.append(Spacer(1, 8*mm))
                story.append(create_section_divider())

            # Report title
            report_name_esc = _escape_for_paragraph(rep.name) if rep.name else ""
            report_title = report_name_esc if report_name_esc else f"{t['school_report']} {idx + 1}"
            story.append(Paragraph(report_title, styles["SubsectionHeader"]))

            # Meta information
            if rep.meta:
                meta = rep.meta
                meta_parts = []

                zeugnisart = meta.zeugnisart
                if zeugnisart == "Sonstige" and meta.zeugnisart_custom:
                    zeugnisart = meta.zeugnisart_custom
                if zeugnisart:
                    meta_parts.append(f"{t['report_type']}: {_escape_for_paragraph(zeugnisart)}")

                if meta.halbjahr:
                    meta_parts.append(f"{t['semester']}: {_escape_for_paragraph(meta.halbjahr)}")

                schuljahr = meta.schuljahr
                if schuljahr == "Sonstige" and meta.schuljahr_custom:
                    schuljahr = meta.schuljahr_custom
                if schuljahr:
                    meta_parts.append(f"{t['school_year']}: {_escape_for_paragraph(schuljahr)}")

                if meta_parts:
                    meta_text = "  |  ".join(meta_parts)
                    story.append(Paragraph(meta_text, styles["Meta"]))
                    story.append(Spacer(1, 3*mm))

            # Original report text
            story.append(Paragraph(f"<b>{t['original_text']}</b>", styles["FieldLabel"]))
            escaped_text = _escape_for_paragraph(rep.text)
            story.append(Paragraph(
                escaped_text.replace("\n", "<br/>"),
                styles["ReportText"],
            ))
            story.append(Spacer(1, 4*mm))

            # Items table - only show items with ratings > 0 or with evidence
            items_with_data = [
                (item_id, item)
                for item_id, item in rep.items.items()
                if item.rating > 0 or item.evidence
            ]

            if items_with_data:
                story.append(Paragraph(f"<b>{t['report_details']}</b>", styles["FieldLabel"]))
                story.append(Spacer(1, 2*mm))

                table_data: List[list] = [[t["item"], t["rating"], t["evidence"]]]

                for item_id, item in items_with_data:
                    if item.evidence:
                        # Sanitize each evidence snippet
                        escaped_evidence = [_escape_for_paragraph(e) for e in item.evidence]
                        # Use a plain hyphen for maximum font compatibility across systems/viewers.
                        ev_html = "<br/>".join(f"- {e}" for e in escaped_evidence)
                    else:
                        ev_html = "–"

                    evidence_para = Paragraph(ev_html, styles["Evidence"])

                    # Color-code ratings
                    rating_color = MedicalColors.TEXT_PRIMARY
                    if item.rating == 2:
                        rating_color = MedicalColors.DANGER
                    elif item.rating == 1:
                        rating_color = MedicalColors.WARNING

                    rating_para = Paragraph(
                        f'<font color="{rating_color.hexval()}">{item.rating}</font>',
                        styles["TableCell"],
                    )

                    table_data.append([item_id, rating_para, evidence_para])

                tbl = Table(
                    table_data,
                    colWidths=[25*mm, 20*mm, 125*mm],
                    hAlign="LEFT",
                )
                tbl.setStyle(get_professional_table_style())
                story.append(tbl)


    # Signature Area
    story.append(Spacer(1, 15*mm))
    story.append(create_section_divider())
    story.append(Spacer(1, 8*mm))

    # Signature table
    sig_table_data = [
        [
            Paragraph(f"<b>{t['date_location']}</b>", styles["FieldLabel"]),
            "",
            Paragraph(f"<b>{t['signature_area']}</b>", styles["FieldLabel"]),
        ],
        [
            "_" * 35,
            "",
            "_" * 35,
        ],
    ]

    sig_tbl = Table(
        sig_table_data,
        colWidths=[70*mm, 20*mm, 70*mm],
        hAlign="CENTER",
    )
    sig_tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    story.append(sig_tbl)

    # Model Information (footer note)
    model_used = _escape_for_paragraph((summary.model_used or "").strip())
    if model_used:
        story.append(Spacer(1, 10*mm))
        story.append(Paragraph(
            f"{t['prediction_model']}: {model_used}",
            styles["Meta"],  # Meta style is already italic
        ))

    # Build the document
    doc.build(story)
    buf.seek(0)
    return buf
