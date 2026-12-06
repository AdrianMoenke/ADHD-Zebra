import spacy

_cache: dict[str, spacy.Language] = {}

def ensure_spacy_model(model_name: str = "de_core_news_sm"):
    """
    Ensures the specified Spacy model is loaded.
    The model should be installed via requirements.txt.
    Returns a cached instance on repeated calls with the same model_name.
    """
    if model_name in _cache:
        return _cache[model_name]

    print(f"Loading spacy model '{model_name}'...")
    try:
        _cache[model_name] = spacy.load(model_name)
        return _cache[model_name]
    except OSError:
        raise RuntimeError(
            f"Spacy model '{model_name}' not found. "
            f"Please make sure it is installed via requirements.txt "
            f"(e.g., pip install -r requirements.txt)"
        )
