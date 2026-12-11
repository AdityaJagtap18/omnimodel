"""QLoRA config builder. Imports PEFT/BitsAndBytes lazily (module body only runs inside
worker-gpu, which actually has them installed -- see docs/backend/08-docker-architecture.md §8.2;
api/worker-cpu never import this module's heavy dependencies at call time, only at training time).
"""


def build_bnb_config():
    import torch
    from transformers import BitsAndBytesConfig

    return BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )


def build_config(hyperparameters: dict):
    """hyperparameters uses the same camelCase keys as the frontend's Hyperparameters interface."""
    from peft import LoraConfig

    return LoraConfig(
        r=int(hyperparameters.get("loraRank", 16)),
        lora_alpha=int(hyperparameters.get("loraAlpha", 32)),
        lora_dropout=float(hyperparameters.get("loraDropout", 0.05)),
        target_modules=["q_proj", "v_proj"],
        task_type="CAUSAL_LM",
        bias="none",
    )
