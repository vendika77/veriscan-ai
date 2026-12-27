# Candidate ONNX model review (metadata only)

Reviewed 2026-12-27. No candidate model binaries were downloaded, executed, or
committed. None is approved for use; candidate metadata is not an executable
manifest. No VeriScan dataset or accuracy benchmark has been run.

| Candidate | Published artifact and size | Claimed license and lineage | Proposed preprocessing / classes | Decision |
|---|---|---|---|---|
| ONNX Community CapCheck ViT | `onnx/model.onnx`, 343 MB | Apache-2.0; conversion of CapCheck classifier derived from dima806 and Google's ViT | 224×224 RGB bilinear resize; scale to [0,1], normalize by channel mean and std of 0.5; class 0 REAL, class 1 FAKE | First reference candidate for adapter compatibility. Large file/CPU memory; CIFAKE training domain and newer-generator generalization must be evaluated. |
| Deckard618/imdet PE Tiny | `pe_tiny/model.onnx`, 12.5 MB | Per-folder Apache-2.0 claimed; Meta PE-Core T16 base | 256×256 RGB, resize shorter side bilinear then center crop; scale to [0,1]; class 0 fake, 1 real | Lightweight alternative. Reported results are domain-dependent; verify training provenance, license/NOTICE and behavior on unseen generators. |
| Deckard618/imdet ResNet 6-channel | `resnet50-6ch/model.onnx`, 98 MB | Per-folder BSD-3-Clause claimed | Six-channel forensic preprocessing, not ordinary RGB | Deferred; requires a separate adapter and evaluation. |

## Source metadata reviewed

- [CapCheck ONNX model card and lineage](https://huggingface.co/onnx-community/ai-image-detection-ONNX/blob/main/README.md)
- [CapCheck class mappings](https://huggingface.co/onnx-community/ai-image-detection-ONNX/blob/main/config.json)
- [CapCheck preprocessing](https://huggingface.co/onnx-community/ai-image-detection-ONNX/blob/main/preprocessor_config.json)
- [CapCheck artifact listing](https://huggingface.co/onnx-community/ai-image-detection-ONNX/tree/main/onnx)
- [Deckard618/imdet model card, preprocessing, artifact sizes, lineage and per-folder license declarations](https://huggingface.co/Deckard618/imdet)

This is a preliminary license/provenance review of publisher claims, not legal
approval or independent validation. Some upstream license/artifact metadata pages
were inaccessible during review. A declared permissive license does not establish
training-data rights, the integrity of an export, or a right to redistribute it.
Verify the exact revision and full license text/NOTICE, including underlying
weights, training data terms and conversion provenance before use.

## Approval checklist for a manually obtained artifact

- [ ] Record immutable full source commit hash and exact artifact path/version.
- [ ] Verify published hash independently against the locally obtained artifact,
  record the full SHA-256; if no independently trusted hash exists, do not approve.
- [ ] Review original and derivative license text, notices and dataset terms.
- [ ] Inspect graph without executing it: single self-contained standard ONNX
  opset, exact tensor names/types/shapes, two logits, no external tensor data,
  no custom ops or training/local-function graphs. Confirm CPU compatibility.
- [ ] Record preprocessing and class order from the precise source revision.
- [ ] Perform local inference smoke on generated fixtures in a restricted test
  environment. Measure peak memory/time on named hardware; model bytes do not
  determine inference memory. Compare preprocessing with the publisher reference.
- [ ] Run source-separated benchmark (#15) and calibration/abstention (#16)
  before interpreting scores as calibrated probabilities.

See `manifest.example.json` for the deliberately invalid-by-default template.
Candidate hashes, source revisions and graph properties remain unknown
until the real artifact is manually supplied and verified.
