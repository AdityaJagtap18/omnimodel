"""Adaptation method vs. training objective registry.

See docs/backend/07-ml-execution-and-hardware.md §7.1. Kept as two independent axes, matching
finetuning.model.ts's existing split (AdaptationMethod vs TrainingObjective). `implemented=False`
entries are real, intentional "not built yet" markers -- never silently promoted.
"""

from dataclasses import dataclass
from typing import Callable


@dataclass
class AdaptationRunner:
    id: str
    implemented: bool
    build_peft_config: Callable | None
    compatible_objectives: list[str]
    label: str
    summary: str


def _qlora_build_config(hyperparameters: dict):
    from app.ml import qlora_runner

    return qlora_runner.build_config(hyperparameters)


def _lora_build_config(hyperparameters: dict):
    from app.ml import lora_runner

    return lora_runner.build_config(hyperparameters)


ADAPTATION_REGISTRY: dict[str, AdaptationRunner] = {
    "full": AdaptationRunner(
        "full", True, None, ["sft", "text-generation", "classification"],
        "Full Fine-Tuning",
        "Updates every model parameter. Highest quality ceiling, highest VRAM and storage cost.",
    ),
    "lora": AdaptationRunner(
        "lora", True, _lora_build_config, ["sft", "text-generation", "classification", "dpo", "orpo"],
        "LoRA (Low-Rank Adaptation)",
        "Trains small low-rank adapters on top of a frozen base model.",
    ),
    "qlora": AdaptationRunner(
        "qlora", True, _qlora_build_config, ["sft", "text-generation", "classification", "dpo", "orpo"],
        "QLoRA (Quantized LoRA)",
        "LoRA adapters on a 4-bit quantized base model, for lower VRAM usage.",
    ),
    "dora": AdaptationRunner(
        "dora", False, None, ["sft"],
        "DoRA (Weight-Decomposed LoRA)",
        "Decomposes weights into magnitude and direction for improved adapter quality.",
    ),
    "rslora": AdaptationRunner(
        "rslora", False, None, ["sft"],
        "rsLoRA (Rank-Stabilized LoRA)",
        "Rank-stabilized scaling for LoRA, more stable at higher ranks.",
    ),
}

OBJECTIVE_REGISTRY: dict[str, bool] = {
    "sft": True,
    "text-generation": True,
    "classification": True,
    "dpo": False,
    "orpo": False,
    "distillation": False,
}


class NotImplementedAdaptationError(ValueError):
    pass


def require_implemented(adaptation_method: str, objective: str) -> AdaptationRunner:
    """Defense-in-depth backstop, checked again inside the worker right before training starts --
    never trust the API-level `implemented` check alone."""
    runner = ADAPTATION_REGISTRY.get(adaptation_method)
    if runner is None or not runner.implemented:
        raise NotImplementedAdaptationError(f"Adaptation method '{adaptation_method}' is not implemented yet.")
    if not OBJECTIVE_REGISTRY.get(objective, False):
        raise NotImplementedAdaptationError(f"Training objective '{objective}' is not implemented yet.")
    if objective not in runner.compatible_objectives:
        raise NotImplementedAdaptationError(f"'{adaptation_method}' does not support objective '{objective}'.")
    return runner
