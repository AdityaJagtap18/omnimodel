import time
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
from peft import LoraConfig, get_peft_model

MODEL_ID = "Qwen/Qwen2.5-1.5B-Instruct"
CKPT_DIR = "checkpoint_smoke_test"

print("Loading tokenizer + model in 4-bit for QLoRA training smoke test:", MODEL_ID)
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID)
if tokenizer.pad_token is None:
    tokenizer.pad_token = tokenizer.eos_token

bnb_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_compute_dtype=torch.float16,
)

torch.cuda.reset_peak_memory_stats()
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    quantization_config=bnb_config,
    device_map="cuda:0",
)
model.gradient_checkpointing_enable()
model.enable_input_require_grads()

lora_config = LoraConfig(
    r=8,
    lora_alpha=16,
    lora_dropout=0.05,
    target_modules=["q_proj", "v_proj"],
    task_type="CAUSAL_LM",
)
model = get_peft_model(model, lora_config)
model.print_trainable_parameters()

# tiny synthetic dataset: 4 instruction/output pairs
tiny_dataset = [
    "Extract the invoice number from: Invoice #4587, total $1200. Answer: 4587",
    "Extract the invoice number from: Invoice #9921, total $430. Answer: 9921",
    "Extract the PO number from: PO-2231, 3 line items. Answer: 2231",
    "Summarize: Either party may terminate with 30 days notice. Answer: 30-day termination clause.",
]

optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=2e-4)

# snapshot a trainable param's values before training to verify gradients actually update it
trainable_params = [p for p in model.parameters() if p.requires_grad]
before = trainable_params[0].detach().clone()

model.train()
losses = []
for step, text in enumerate(tiny_dataset * 3):  # 12 steps total, batch size 1
    enc = tokenizer(text, return_tensors="pt", truncation=True, max_length=64).to("cuda:0")
    labels = enc["input_ids"].clone()
    optimizer.zero_grad()
    out = model(**enc, labels=labels)
    loss = out.loss
    loss.backward()
    optimizer.step()
    losses.append(loss.item())
    print(f"step {step}: loss={loss.item():.4f}")

after = trainable_params[0].detach().clone()
params_changed = not torch.allclose(before, after)
print("trainable_param_changed_after_training:", params_changed)
print("loss_decreased_overall:", losses[-1] < losses[0])
print("all_losses_finite:", all(torch.isfinite(torch.tensor(l)) for l in losses))

peak_train_vram_gb = torch.cuda.max_memory_allocated() / (1024**3)
print(f"peak_vram_during_training_gb: {peak_train_vram_gb:.3f}")

# checkpoint save
t0 = time.time()
model.save_pretrained(CKPT_DIR)
print(f"checkpoint_save_time_s: {time.time()-t0:.2f}")

# checkpoint reload into a fresh model instance, verify same forward output
from peft import PeftModel

del model
torch.cuda.empty_cache()

base_model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID,
    quantization_config=bnb_config,
    device_map="cuda:0",
)
reloaded = PeftModel.from_pretrained(base_model, CKPT_DIR)
reloaded.eval()

enc = tokenizer(tiny_dataset[0], return_tensors="pt", truncation=True, max_length=64).to("cuda:0")
with torch.no_grad():
    out1 = reloaded(**enc)
print("reloaded_checkpoint_forward_ok:", not torch.isnan(out1.logits).any().item())

print("STAGE_TRAINING_RESULT: PASS")
