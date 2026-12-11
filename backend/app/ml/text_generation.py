"""Real text-generation inference, used by both Chat and Compare (workers/jobs/inference.py). Only
ever imported inside worker-gpu / the CPU-inference worker, which both have torch/transformers/peft
installed (see docs/backend/08-docker-architecture.md §8.2) -- api/worker-cpu never import this.
"""

from app.core.storage import resolve_storage_path


def load_model_and_tokenizer(base_source_ref: str, trained_model=None, device: str = "cuda:0"):
    """trained_model is a TrainedModel row or None (base-model-only inference). For `full`, its
    artifact_path is a complete fine-tuned model directory, loaded directly. For `lora`/`qlora`, it's
    a PEFT adapter directory, applied on top of the fp16 base -- merging a LoRA adapter trained on a
    4-bit base onto an fp16 base at inference time is standard QLoRA practice, not an approximation.
    """
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(base_source_ref)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    # bfloat16, not float32: a CPU-inference worker runs under a tight container memory cap (see
    # docker-compose.prod.yml's worker-cpu-inference mem_limit) with no GPU to fall back to --
    # float32 doubles weight memory for no accuracy benefit modern CPUs need, and was observed
    # live pushing a 0.5B model's container to its cap and the whole VPS into heavy swapping.
    dtype = torch.float16 if device.startswith("cuda") else torch.bfloat16

    if trained_model is None:
        model = AutoModelForCausalLM.from_pretrained(base_source_ref, torch_dtype=dtype, device_map=device)
    elif trained_model.adaptation_method == "full":
        parts = trained_model.artifact_path.replace("\\", "/").split("/")
        model = AutoModelForCausalLM.from_pretrained(
            str(resolve_storage_path(*parts)), torch_dtype=dtype, device_map=device
        )
    else:
        base = AutoModelForCausalLM.from_pretrained(base_source_ref, torch_dtype=dtype, device_map=device)
        parts = trained_model.artifact_path.replace("\\", "/").split("/")
        model = PeftModel.from_pretrained(base, str(resolve_storage_path(*parts)))

    model.eval()
    return model, tokenizer


def generate_reply(model, tokenizer, messages: list[dict], device: str, max_new_tokens: int = 256) -> tuple[str, int]:
    """`messages` is a list of {"role": "system"|"user"|"assistant", "content": str} -- rendered
    through the model's own chat template (these are all "-Instruct" models) rather than naive
    string concatenation, for genuinely better-formed replies."""
    import torch

    prompt_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    enc = tokenizer(prompt_text, return_tensors="pt", truncation=True, max_length=4096).to(device)

    with torch.no_grad():
        out_ids = model.generate(
            **enc,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
        )

    new_tokens = out_ids[0][enc["input_ids"].shape[1] :]
    text = tokenizer.decode(new_tokens, skip_special_tokens=True).strip()
    return text, int(new_tokens.shape[0])
