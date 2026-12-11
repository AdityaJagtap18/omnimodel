"""QLoRA config builder. Imports PEFT/BitsAndBytes lazily (module body only runs inside
worker-gpu, which actually has them installed -- see docs/backend/08-docker-architecture.md §8.2;
api/worker-cpu never import this module's heavy dependencies at call time, only at training time).
"""

SUPPORTED_QUANTIZATION_BITS = {4, 8}


def build_bnb_config(bits: int, compute_dtype):
    """`bits` must be 4 (NF4, double-quantized) or 8 -- both real BitsAndBytesConfig modes.
    No other value is accepted: the old code always used 4-bit regardless of what the UI's
    quantizationBits field said, which this replaces with an honest check."""
    from transformers import BitsAndBytesConfig

    if bits == 8:
        return BitsAndBytesConfig(load_in_8bit=True)
    if bits == 4:
        return BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=compute_dtype,
            bnb_4bit_use_double_quant=True,
        )
    raise ValueError(f"Unsupported QLoRA quantization_bits: {bits!r}. Supported: {sorted(SUPPORTED_QUANTIZATION_BITS)}")


def build_config(hyperparameters: dict):
    """hyperparameters uses the same camelCase keys as the frontend's Hyperparameters interface.
    `targetModules`, if given, must be validated against the actually-loaded model by the caller
    (see training.py's _validate_target_modules) before this config is used -- this function does
    not have the model available to check against."""
    from peft import LoraConfig

    return LoraConfig(
        r=int(hyperparameters.get("loraRank", 16)),
        lora_alpha=int(hyperparameters.get("loraAlpha", 32)),
        lora_dropout=float(hyperparameters.get("loraDropout", 0.05)),
        target_modules=hyperparameters.get("targetModules") or ["q_proj", "v_proj"],
        task_type="CAUSAL_LM",
        bias="none",
    )
