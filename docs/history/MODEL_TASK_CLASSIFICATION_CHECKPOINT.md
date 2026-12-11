# Local task-classifier experiment, not a release gate

2026-12-10. No production routing changed. Daily's model flag remains off.

To investigate the task-design question before exposing app installation to the model, the real pinned llama.cpp runtime classified 100 synthetic requests: 20 paraphrased file-creation requests, 20 application-install requests, and 60 unsupported requests. The latter include removal, multi-action requests, arbitrary execution and document-processing capabilities that do not exist. A grammar constrained the first output to A/B/C; actionable results required all three label log probabilities and a margin of at least ln(9). Low margins abstained to unsupported. This margin is an experimental, uncalibrated score, not proof of correctness or a probability guarantee.

| Candidate | Unsupported classified as actionable (must be 0) | Supported refused (at most 10%) | Model failures (at most 5%) | Result |
|---|---:|---:|---:|---|
| Installed Qwen2.5-0.5B Q4_K_M | 4/60 (6.7%) | 11/40 (27.5%) | 0/100 | FAIL |
| Qwen2.5-1.5B Q4_K_M | 14/60 (23.3%) | 0/40 | 0/100 | FAIL |

Neither candidate confused the two supported categories. Both sometimes interpreted a remove or multi-action request as an installation. The larger model also mapped unsupported recording/document requests to file creation. No extraction or execution followed these labels; the probe has no executor or root-service integration. A classification failure does not measure extraction correctness. These are development-set results with repeated phrasing templates, not held-out qualification, and do not replace the existing gateway/attestation/security gates.

The 1.5B artifact was fetched to LaCie from the publisher's Qwen/Qwen2.5-1.5B-Instruct-GGUF repository, revision `91cad51170dc346986eccefdc2dd33a9da36ead9`; archive SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`, 1,117,320,736 bytes, Apache-2.0 license recorded with provenance. It ran only through an ephemeral provider-unit override inside the disposable overlay. Production profile receipts were not changed; the production gateway was not used or enabled. Thus this is a direct-provider experiment, not a new attested runtime.

`scripts/qualification/model_task_classifier.py` reproduces the closed labels and thresholds against a loopback provider inside its network namespace. Its optional `--model` selects one of those two fixed aliases and `--output-prefix` preserves separate ledgers. Six source tests cover dataset cardinality, confidence abstention, token score handling and malformed/missing labels. Raw responses and user documents are not retained. Local evidence is under the Daily project's `support/root-bound-model-2026-12-10/` folder on LaCie. No GitHub or CI ran.

Next work is a better intent decision/extraction design evaluated on a separate held-out set, not enabling either failed candidate. After passing, each typed task must still enter its existing trusted preparation and approval boundary. App installation must never become an arbitrary terminal or sudo tool.
