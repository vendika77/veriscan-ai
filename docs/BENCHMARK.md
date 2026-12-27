# Offline benchmark engine (issue #15)

This is an experimental evaluator, not evidence of detector accuracy. No model
or dataset is fetched automatically. The API verdict remains inconclusive.
Synthetic fixtures exercise code, not the ability to distinguish real images.

## Prepare a private dataset

Use only authorized, labeled JPEG/PNG/WebP images. Keep all actual images,
manifests and reports in a private directory outside Git. Start from
[the intentionally non-runnable template](../models/registry/dataset-manifest.example.json).
Version the manifest when its membership, labels or provenance changes.
For each source, document provenance, license/permission and explicitly attest
authorization. Do not use personal content without explicit authorization.
Record each image's exact SHA-256, ground truth, source group, split, condition,
and AI generator family (required for AI; null/omitted for real).
Use stable non-identifying group identifiers. Assign all related originals,
derivatives and acquisition batches to the same source group; assign each AI
generator family to only one split, including all its versions. Keep
validation and test sets separate, both with both labels; train is optional.

The runner rejects unknown sources, unauthorized sources, repeated paths or
hashes, cross-split source/family IDs, invalid labels, path traversal, symlinks,
oversize files, and hash mismatch. It verifies hashes of all splits before
scoring only the selected split. It does not detect perceptual duplicates,
verify legal rights or labels independently, prevent dishonest source IDs,
or prove absence of overlap with model training data. Review these manually.
Use an immutable, trusted local dataset directory during evaluation.

## Run

Install the normal backend and optional model dependencies in an isolated
environment (see model registry); provision and verify a reviewed model
manually. The runner itself performs no network access. From backend:

```sh
python -m veriscan.benchmark \
  --dataset-manifest /private/datasets/dataset.local.json \
  --model-manifest /private/models/model.local.json \
  --split validation --threshold 0.5 --warmup 1 \
  --output /private/reports/validation.benchmark.json
```

The threshold 0.5 is an illustration, **not a recommended or calibrated
threshold**. Select a threshold on validation data only; freeze it, model
revision/hash and dataset version before examining held-out test results.
Run once on the held-out test using the same arguments except
`--split test --confirm-frozen-threshold` and a new output path. The flag is
an operator attestation, not an enforcement mechanism for test reuse. Never
tune using held-out results. Create the parent output directory beforehand.
Optional `--hardware-label` should be a non-identifying CPU description.

## Report contract (benchmark v1.0.0, manifest schema 1)

- Dataset and model IDs, versions, model revision, artifact and manifest
  fingerprints, preprocessing contract, provider, environment and split sizes.
- AI is the positive class; score >= chosen cutoff predicts AI. Confusion
  matrix rows are actual and columns predicted, ordered real, AI:
  [[TN, FP], [FN, TP]].
- Accuracy, precision TP/(TP+FP), recall TP/(TP+FN), F1
  2TP/(2TP+FP+FN), FPR FP/(FP+TN), FNR FN/(FN+TP), specificity.
  Zero denominators are null (undefined), not zero.
- Subgroup counts and metrics by image condition and AI generator family.
  Generator groups contain AI only, so real-class rates are undefined.
- Counts of requested, successfully evaluated and failed samples, by label,
  plus coverage. Decode/inference failures are excluded from the matrix and
  explicitly counted; failed runs are marked incomplete (exit 2), and must
  not be used as release evidence. Integrity or warmup failure aborts (exit 2).
- Model initialization latency separately; inference timing includes model
  preprocessing, CPU inference and raw-score processing, excludes file
  I/O, decoding and warmup. Mean, median, nearest-rank p95, min, max and count
  are in milliseconds for successful predictions. Sequential batch size 1;
  default 1 untimed warmup on first sample (0-10 configurable).
- Synthetic manifests are marked synthetic_fixture_only. Report is aggregate
  JSON, exclusive new-file creation, permission 0600 on POSIX. No individual
  scores, image paths, images or source provenance text are emitted. Keep
  reports private: group IDs and aggregate metrics can still be sensitive.

A completed report means execution succeeded, not that the model passed
a quality gate. Real benchmark results, representative coverage, uncertainty
analysis and calibration remain prerequisites for model approval.
