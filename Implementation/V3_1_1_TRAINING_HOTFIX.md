# V3.1.1 training hotfix

V3.1.1 fixes a missing import in `evaluation/train_v31.py`.

The V3.1 nested cross-validation and final model selection completed normally,
but OOF result assembly then referenced
`REPORT_V31_RESULT_SCHEMA_VERSION` without importing that already-defined
runtime contract. This caused a `NameError` before the OOF and CV report files
could be written.

The hotfix imports the V3.1 result schema constant from
`app.ml.report_v31`. It deliberately does not replace it with
`REPORT_V31_ARTIFACT_SCHEMA_VERSION`: model artifacts and prediction results
use different schemas.

No model method, feature, search space, seed, success criterion, lockbox guard,
or final-test guard is changed.
