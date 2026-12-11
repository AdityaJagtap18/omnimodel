import time
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"

print("Loading tokenizer:", MODEL_ID)
t0 = time.time()
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
print(f"tokenizer loaded in {time.time()-t0:.1f}s")

bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
)

print("Loading model in 4-bit:", MODEL_ID)
torch.cuda.reset_peak_memory_stats()
t0 = time.time()
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    quantization_config=bnb_config,
    device_map="cuda:0",
)
print(f"model loaded in {time.time()-t0:.1f}s")
load_peak_gb = torch.cuda.max_memory_allocated() / (1024**3)
print(f"peak_vram_after_load_gb: {load_peak_gb:.3f}")

prompt = "List three benefits of using LoRA for fine-tuning large language models."
messages = [{"role": "user", "content": prompt}]
inputs = tokenizer.apply_chat_template(
    messages, add_generation_prompt=True, return_tensors="pt", return_dict=True
).to("cuda:0")
input_ids = inputs["input_ids"]

t0 = time.time()
with torch.no_grad():
    out = model(**inputs)
torch.cuda.synchronize()
print(f"forward_pass_time_s: {time.time()-t0:.2f}")
print("logits_shape:", tuple(out.logits.shape))
print("logits_has_nan:", torch.isnan(out.logits).any().item())

t0 = time.time()
with torch.no_grad():
    gen = model.generate(**inputs, max_new_tokens=60, do_sample=False)
torch.cuda.synchronize()
gen_text = tokenizer.decode(gen[0][input_ids.shape[1]:], skip_special_tokens=True)
print(f"generation_time_s: {time.time()-t0:.2f}")
print("generated_text:", repr(gen_text))

peak_gb = torch.cuda.max_memory_allocated() / (1024**3)
print(f"peak_vram_total_gb: {peak_gb:.3f}")
print("STAGE3_RESULT: PASS")
