"""Maps this project's hyperparameters dict onto real `transformers.TrainingArguments` fields.

Every value here reaches the actual `Trainer` -- nothing in this module is UI decoration. Unknown
optimizer/scheduler/precision values raise rather than silently falling back, per
docs/model-studio/CONFIGURATION_CAPABILITY_MATRIX.md ("never silently map an unsupported option").
"""

SUPPORTED_OPTIMIZERS = {"adamw_torch", "adamw_bnb_8bit", "sgd"}
SUPPORTED_SCHEDULERS = {"linear", "cosine", "cosine_with_restarts", "constant", "constant_with_warmup", "polynomial"}
SUPPORTED_PRECISIONS = {"bf16", "fp16", "fp32"}


class UnsupportedTrainingConfigError(ValueError):
    pass


def resolve_optimizer(hp: dict, default: str) -> str:
    value = hp.get("optimizer") or default
    if value not in SUPPORTED_OPTIMIZERS:
        raise UnsupportedTrainingConfigError(f"Unsupported optimizer {value!r}. Supported: {sorted(SUPPORTED_OPTIMIZERS)}")
    return value


def resolve_scheduler(hp: dict) -> str:
    value = hp.get("lrSchedulerType", "constant")
    if value not in SUPPORTED_SCHEDULERS:
        raise UnsupportedTrainingConfigError(f"Unsupported scheduler {value!r}. Supported: {sorted(SUPPORTED_SCHEDULERS)}")
    return value


def resolve_precision(hp: dict, default: str = "fp16") -> str:
    value = hp.get("precision", default)
    if value not in SUPPORTED_PRECISIONS:
        raise UnsupportedTrainingConfigError(f"Unsupported precision {value!r}. Supported: {sorted(SUPPORTED_PRECISIONS)}")
    return value


def precision_torch_dtype(precision: str):
    import torch

    return {"bf16": torch.bfloat16, "fp16": torch.float16, "fp32": torch.float32}[precision]


def precision_training_flags(precision: str) -> dict:
    return {"bf16": precision == "bf16", "fp16": precision == "fp16"}


def _gradient_checkpointing_kwarg(enabled: bool) -> dict:
    """Newer transformers renamed `gradient_checkpointing` to `activation_checkpointing` (the old
    name still works but is deprecated/slated for removal) -- prefer whichever this installation
    actually defines, same reasoning as `_warmup_kwarg` above."""
    import dataclasses

    from transformers import TrainingArguments

    field_names = {f.name for f in dataclasses.fields(TrainingArguments)}
    if "activation_checkpointing" in field_names:
        return {"activation_checkpointing": enabled}
    return {"gradient_checkpointing": enabled}


def _warmup_kwarg(warmup_ratio: float) -> dict:
    """`warmup_ratio` was a separate TrainingArguments field in older transformers; newer
    releases merged it into `warmup_steps`, which now accepts a float in [0, 1) as a ratio.
    Detect which this installation has rather than hardcoding one -- the worker-gpu image and a
    local dev venv have been seen to carry different point releases of the same 5.x line."""
    import dataclasses

    from transformers import TrainingArguments

    field_names = {f.name for f in dataclasses.fields(TrainingArguments)}
    if "warmup_ratio" in field_names:
        return {"warmup_ratio": warmup_ratio}
    return {"warmup_steps": warmup_ratio}


def build_training_arguments(
    *,
    output_dir: str,
    hp: dict,
    epochs: int,
    learning_rate: float,
    seed: int,
    optimizer: str,
    scheduler: str,
    precision: str,
    checkpoint_interval_steps: int,
    gradient_checkpointing: bool,
):
    from transformers import TrainingArguments

    batch_size = max(1, int(hp.get("batchSize", 1)))
    grad_accum = max(1, int(hp.get("gradientAccumulationSteps", 1)))
    warmup_ratio = float(hp.get("warmupRatio", 0.0))
    max_grad_norm = float(hp.get("maxGradNorm", 1.0))

    return TrainingArguments(
        output_dir=output_dir,
        per_device_train_batch_size=batch_size,
        gradient_accumulation_steps=grad_accum,
        num_train_epochs=epochs,
        learning_rate=learning_rate,
        lr_scheduler_type=scheduler,
        optim=optimizer,
        max_grad_norm=max_grad_norm,
        seed=seed,
        **_warmup_kwarg(warmup_ratio),
        **precision_training_flags(precision),
        **_gradient_checkpointing_kwarg(gradient_checkpointing),
        logging_strategy="steps",
        logging_steps=max(1, checkpoint_interval_steps),
        # Without this, a run shorter than checkpoint_interval_steps (a tiny dataset, few
        # epochs) never logs a single "loss" event, so final_train_loss would stay null even
        # though training genuinely happened -- caught via a real 1-step GPU run (EXP-016/017
        # debugging) where this exact gap showed up.
        logging_first_step=True,
        save_strategy="steps",
        save_steps=max(1, checkpoint_interval_steps),
        save_total_limit=2,
        eval_strategy="no",  # no validation-dataset concept yet -- never fabricate a split
        report_to=[],  # MLflow logging stays on this project's own mlflow_client, via the callback
        disable_tqdm=True,
        remove_unused_columns=False,
    )
