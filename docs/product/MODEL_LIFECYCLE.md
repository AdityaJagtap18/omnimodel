# Model Lifecycle

Registration → Dataset Prep → Customization (Fine-Tuning) → Evaluation → Deployment →
Observability. This document describes what metadata OmniModel actually tracks at each stage
today, drawn directly from the live schema — it does not invent fields that aren't populated.

## 1. Registration

A base model is registered with: `id`, `name`, `family`, `parameterCount`, `quantization`,
`source` (huggingface/local), `sourceRef`, `contextWindow`, `addedAt`. This is the root of lineage
for everything fine-tuned from it.

## 2. Dataset Prep

Training datasets (`Dataset`) and evaluation datasets (`EvaluationDataset`) are two separate
entities, intentionally not merged — see
[OMNIMODEL_EVALUATION_FRAMEWORK.md](OMNIMODEL_EVALUATION_FRAMEWORK.md) for the evaluation dataset
format. Training dataset profiling/version history remains an existing, documented, not-yet-built
gap (unchanged this phase).

## 3. Customization (Fine-Tuning)

A `TrainedModel` row records: `baseModelId`/`baseModelName` (its parent), `adaptationMethod`
(full/lora/qlora — DoRA/rsLoRA remain planned, not implemented, unchanged this phase), `objective`,
`taskType`, `experimentId` (the MLflow run that produced it), `sizeOnDisk`, `status`
(deployed/ready/retired/failed), `version`, `versionHistory`, `createdAt`. This is genuine lineage
— a model's base, its training run, and its adaptation method are always known, never
reconstructed after the fact.

A model with lineage genuinely unavailable (for example, one registered outside the normal
fine-tuning flow) is shown with whatever fields are actually populated and nothing fabricated for
the rest — the Model Hub UI does not invent a base model or experiment ID it doesn't have.

## 4. Evaluation

A `TrainedModel`'s `id` (its display_id, e.g. `qwen2.5-1.5b-instruct-exp-012`) is exactly the
identifier used as `baselineModelId`/`candidateModelId` in an `EvaluationRun` — the same model
identity space as the Model Hub, not a separate one. This is how an evaluation run's result can be
traced back to the exact base model + adaptation method + experiment that produced the model being
scored. See [OMNIMODEL_EVALUATION_FRAMEWORK.md](OMNIMODEL_EVALUATION_FRAMEWORK.md) for the full
evaluation entity set (`EvaluationRun`, `EvaluationComparison`, etc.) and
[EVALUATION_METRIC_REFERENCE.md](EVALUATION_METRIC_REFERENCE.md) for what gets measured.

Parent/child model compatibility (e.g. "these two models share a base and can be meaningfully
compared as base-vs-fine-tuned") is read directly from the real `baseModelId` field already on
each `TrainedModel` — never inferred or assumed for two models that don't actually share one. A
run comparing two models with different base models is still permitted (the spec requires
supporting "two independently registered models," not only base-vs-fine-tuned pairs), but the UI
and API never claim a shared-base relationship that `baseModelId` doesn't actually show.

## 5. Model Selection

An evaluation run's persisted `EvaluationComparison` rows (absolute/relative diff, paired
improved/regressed/tied counts, significance test and p-value where one could be run) are the
basis for choosing a winner — never a single average, and never a conclusion drawn from fewer than
5 paired examples without disclosing that no significance test ran.

## 6. Deployment

Unchanged this phase: single-active-deployment, pointer-based (the deployed model is a pointer to
a `TrainedModel`, not a copy), one organization. Documented limitation, not revisited.

## 7. Observability

Unchanged this phase: no drift detection or alerting. Documented limitation, not revisited.
