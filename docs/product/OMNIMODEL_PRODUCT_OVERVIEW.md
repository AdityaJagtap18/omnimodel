# OmniModel Product Overview

**One platform. Your enterprise models.**

OmniModel is a local-first enterprise AI model engineering platform where teams register models,
customize them using their own data, evaluate them scientifically, deploy the best-performing
versions, and observe their real-world behavior — on their own infrastructure, with their own GPU.

This is the renamed and repositioned successor to "DocuTune." The underlying Angular/FastAPI
application, its database, and its existing working features (document ingestion/RAG chat,
fine-tuning via full/LoRA/QLoRA, experiment tracking via MLflow, model deployment, Quick
Comparison) are unchanged by the rename — see
[REBRANDING_MIGRATION.md](REBRANDING_MIGRATION.md) for exactly what was and was not touched, and
why. What's new in this phase is the **Evaluation Lab** (see
[OMNIMODEL_EVALUATION_FRAMEWORK.md](OMNIMODEL_EVALUATION_FRAMEWORK.md)): a reproducible,
dataset-driven, statistically-rigorous benchmark evaluation engine, sitting alongside the
pre-existing ad hoc Quick Comparison tool.

## Capabilities

| Capability | Where | Status |
|---|---|---|
| Model Hub (base + fine-tuned model inventory) | `/admin/models` | Existing feature, renamed from "Model Registry." Lineage shown is whatever metadata the registration/training flow already captured (base model, adaptation method, experiment ID, dataset) — no new lineage fields were added this phase. |
| Dataset Hub | `/admin/datasets` | Existing training-dataset feature, renamed from "Datasets." Unrelated to the new Evaluation Lab's own dataset upload, which is a separate entity (`EvaluationDataset`), deliberately not merged with training datasets since their schemas and purposes differ. |
| Model Studio (fine-tuning) | `/admin/finetuning` | Existing feature, renamed from "Fine-Tuning Studio." |
| Experiments | `/admin/experiments` | Existing MLflow-backed experiment comparison. |
| Evaluation Lab | `/admin/comparison` | **Quick Comparison** (existing, unchanged, ephemeral) + **Benchmark Evaluation** (new this phase: persisted, dataset-driven, statistically compared). |
| Model Deployment | `/admin/deployments` | Existing pointer-based single-active-deployment feature, renamed from "Deployment." |
| Observability | `/admin/observability` | Existing feature. |
| Enterprise Knowledge (RAG chat) | `/app/chat`, sidebar "Knowledge Base" | Existing document ingestion + retrieval-augmented chat. |
| Users & Access / Platform Settings | `/admin/users`, `/admin/settings` | Existing admin features, renamed. |

Two navigation items suggested in the original rebrand spec — a dedicated "Job Queue" screen and
an "Audit Logs" screen — have no backing endpoint or screen and were deliberately **not added** to
the sidebar this phase, rather than fabricated as empty pages. This is a disclosed, known gap.

## What Changed vs. What Didn't

Renamed: product name, tagline, sidebar labels, page titles, FastAPI app title, log-logger names,
the `platform_settings` default value, and the live MLflow experiment (`docutune` → `omnimodel`,
renamed via MLflow's own API so the same `experiment_id` and all historical runs are preserved,
not recreated).

Deliberately left alone: the Postgres database name/user/password (`docutune`), the Docker image
name `docutune-worker-gpu`, and any already-written historical document (the original PRD, the
independent audit, phase reports) — these are infra identifiers or point-in-time records, not
product branding, and renaming them would be either destructive or provenance-destroying for no
user-facing benefit. Full reasoning in [REBRANDING_MIGRATION.md](REBRANDING_MIGRATION.md).

## Honesty Constraints This Phase Operated Under

- Never fabricate a metric value; use an explicit non-calculated status instead of a silent zero.
- Never claim a statistical test ran on too little data; report `test_method=null` with a stated
  reason instead.
- Never silently degrade a refused capability (end-to-end RAG evaluation) into a weaker one and
  call it the same thing.
- Never claim "complete" from code existing alone — every claim in
  [IMPLEMENTATION_ACCEPTANCE_REPORT.md](IMPLEMENTATION_ACCEPTANCE_REPORT.md) was checked against a
  real test run or a real GPU execution, not inferred from the presence of a file.
