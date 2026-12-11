"""Plain LoRA config builder -- same LoRA adapter shape as QLoRA (see qlora_runner.py), the only
difference being the base model is loaded in fp16 here instead of 4-bit quantized. Reuses
qlora_runner.build_config rather than duplicating the LoraConfig construction (Rule C).
"""


def build_config(hyperparameters: dict):
    from app.ml.qlora_runner import build_config as _build_lora_config

    return _build_lora_config(hyperparameters)
