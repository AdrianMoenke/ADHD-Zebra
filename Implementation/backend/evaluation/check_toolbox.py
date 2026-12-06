"""Synthetic API/model/JSON/embedding diagnostics; never reads study data."""
import argparse
import json
import os
from pathlib import Path


def run(args):
    if args.model:
        os.environ["KI_TOOLBOX_MODEL"] = args.model
    # Imports only after argument parsing. inference_llm loads backend/.env.
    from app.ml.inference_llm import KiToolboxClient
    from app.ml.report_v31_adapter import configured_report_pipeline, get_v31_demo_adapter
    client = KiToolboxClient()
    report = {"model": client.model, "base_url": client.base_url,
              "thinking_style": client.thinking_style, "json_mode": client.json_mode,
              "configured_pipeline": configured_report_pipeline(), "tests": {}}
    failures = 0
    try:
        report["models"] = client.list_models()
    except Exception as exc:
        # Some gateways support chat without exposing aliases in /models.
        report["models_warning"] = str(exc)
    try:
        raw = client.chat([{"role": "user", "content": 'Antworte ausschliesslich mit diesem JSON-Objekt: {"ok": true}'}],
                          max_tokens=args.max_tokens, json_mode=True, enable_thinking=False)
        data = json.loads(raw)
        if data != {"ok": True}:
            raise ValueError("Unerwartetes synthetisches JSON-Testergebnis.")
        report["tests"]["json_chat"] = {"ok": True, **client.last_response_metadata}
    except Exception as exc:
        report["tests"]["json_chat"] = {"ok": False, "error": str(exc)}
        failures += 1
    need_embeddings = args.embeddings or report["configured_pipeline"] == "v31_demo"
    if need_embeddings:
        try:
            vectors = client.embed(["Synthetischer Verbindungstest eins.", "Synthetischer Verbindungstest zwei."])
            report["tests"]["embedding"] = {"ok": True, "dimension": len(vectors[0]),
                                               "model": os.getenv("KI_TOOLBOX_EMBEDDING_MODEL", "kit.qwen3-embedding-8b"),
                                               "base_url": client.embedding_base_url}
        except Exception as exc:
            report["tests"]["embedding"] = {"ok": False, "error": str(exc)}
            failures += 1
    if report["configured_pipeline"] == "v31_demo":
        try:
            report["adapter"] = get_v31_demo_adapter().validate_configuration()
        except Exception as exc:
            report["tests"]["adapter"] = {"ok": False, "error": str(exc)}
            failures += 1
    report["status"] = "ok" if not failures else "error"
    report["note"] = "Technischer Verbindungstest. Keine Guetepruefung oder Uebertragung frueherer CV-Werte."
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return int(bool(failures))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", help="Nur fuer diesen Test ein anderes Modell verwenden")
    p.add_argument("--embeddings", action="store_true")
    p.add_argument("--max-tokens", type=int, default=2048)
    p.add_argument("--out")
    args = p.parse_args()
    raise SystemExit(run(args))


if __name__ == "__main__":
    main()
