# V3.0.2 neutral-marker hotfix

This hotfix replaces the V3.0.1 fallback that mapped a misplaced negative
signal to `marker_type: "direct"`.

For `marker_type: "negation"` or `marker_type: "improvement_only"`:

- the value is preserved in `signal_types`;
- no `direct`, `indirect`, or `euphemistic` marker feature is added;
- the unknown marker form is omitted from the embedding payload;
- every other part of the original Qwen response is retained.

The repair command reuses the already stored raw Qwen response. It performs no
new chat-completion calls, regenerates only the eleven criterion embeddings per
selected report, and appends a corrected success row. The V3 loaders use the
latest successful row for each report ID, so the earlier row remains available
as an audit trail but is not used for training.

## VM commands

Rebuild the backend after extracting the ZIP:

```bash
cd /home/ubuntu/ADHS_Analyse_bwCloud_Demo
docker compose build backend
```

Dry-run:

```bash
docker compose run --rm --no-deps --user "$(id -u):$(id -g)" backend \
  python -m evaluation.repair_v3_neutral_markers \
  --cases /code/evaluation_data/v3/v3_training_cases.csv \
  --output /code/evaluation_results/v3train_evidence_20260723a.jsonl \
  --run-id qwen35-v3-evidence-train-20260723a \
  --report-id F90.0m41__2x2 \
  --report-id F90.1w7__1x1 \
  --report-id Ko12m__2x2 \
  --dry-run
```

Run the repair by repeating the command without `--dry-run`.

Repeat the dry-run afterwards. It should report:

```json
{
  "selected": 3,
  "already_repaired": 3,
  "pending": 0,
  "chat_calls": 0
}
```

Validated locally with 54 unit and regression tests.
