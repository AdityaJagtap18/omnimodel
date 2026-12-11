# 7. ML Execution Design and Hardware Validation

## 7.1 Adaptation method vs. training objective — the registry

Kept as two independent axes throughout the backend, matching `finetuning.model.ts`'s existing split
(`AdaptationMethod` vs `TrainingObjective`):

```python
# ml/registry.py
@dataclass
class AdaptationRunner:
    id: str                  # "full" | "lora" | "qlora" | "dora" | "rslora"
    implemented: bool
    build_peft_config: Callable | None    # None when not implemented
    compatible_objectives: list[str]

ADAPTATION_REGISTRY: dict[str, AdaptationRunner] = {
    "full":   AdaptationRunner("full",   True,  None,                     ["sft", "text-generation", "classification"]),
    "lora":   AdaptationRunner("lora",   True,  lora_runner.build_config,  ["sft", "text-generation", "classification", "dpo", "orpo"]),
    "qlora":  AdaptationRunner("qlora",  True,  qlora_runner.build_config, ["sft", "text-generation", "classification", "dpo", "orpo"]),
    "dora":   AdaptationRunner("dora",   False, None,                     ["sft"]),
    "rslora": AdaptationRunner("rslora", False, None,                     ["sft"]),
}

OBJECTIVE_REGISTRY: dict[str, bool] = {
    "sft": True, "text-generation": True, "classification": True,
    "dpo": False, "orpo": False, "distillation": False,
}
```

`GET /finetuning/methods` (§4.5) serializes `ADAPTATION_REGISTRY` directly into
`FineTuningMethodDescriptor[]` — this is the single source of truth the frontend's Fine-Tuning Studio
already renders ("Planned" badge when `implemented=False`), and it is also checked **again** at job-start
time inside the `gpu` worker (defense in depth: a request that somehow bypasses the API-level check, e.g.
a direct `POST` crafted by hand, still can't actually launch an unimplemented method).

**What ships in Phase 2 build-out, concretely:**
- `full` — standard HF `Trainer`/`SFTTrainer` full-parameter fine-tune. Works on this hardware only for
  the smaller base models already in the registry (Phi-4-mini 3.8B, Gemma-2-2B, Qwen2.5-3B) — see §7.3's
  VRAM table. Flagged `implemented: true` only for objective `sft` initially.
- `lora` / `qlora` — PEFT `LoraConfig` + TRL `SFTTrainer`, BitsAndBytes 4-bit (`qlora`) or no quantization
  (`lora`). This is the primary path for the 7–14B models on a 16GB card.
- `dora`, `rslora` — PEFT supports both (`use_dora=True` on `LoraConfig`, and rank-stabilized scaling is a
  LoRA variant), so they are **not hard to add later**, but they are explicitly left `implemented: false`
  for the initial Phase 2 build so the brief's "do not claim planned methods are implemented" rule is
  satisfied literally, not just in spirit — they become a one-file addition to `ml/` once prioritized,
  not a re-architecture.
- `dpo`, `orpo`, `distillation` (objectives) — TRL ships `DPOTrainer`/`ORPOTrainer`; left unimplemented
  for the same reason, and because they need preference-pair datasets the current `DatasetInfo` model
  (single `instruction/input/output` rows) doesn't represent yet — adding them is a dataset-schema
  question for a later phase, not just a trainer swap.

## 7.2 Hardware: RTX 5060 Ti (16GB), i7-14700K, 32GB RAM

The RTX 5060 Ti is a Blackwell-generation consumer GPU (compute capability **`sm_120`**). This is
important enough to call out explicitly rather than assume: **a GPU this new requires a CUDA toolkit and
PyTorch build that ships `sm_120` kernels.** An older PyTorch/CUDA combination that works fine on an
Ampere (`sm_86`) or Ada (`sm_89`) card can fail on this one with cryptic `no kernel image is available for
execution on the device` errors, or silently fall back to much slower paths — this is not a theoretical
concern, it is the single most likely first-week blocker on this exact machine, so it is called out as a
**gate**, not a footnote.

**What this document pins vs. what must be verified live on the machine:** version numbers below are the
project's target/pinned versions. Because this GPU generation's software support is still actively
catching up as of this writing, the actual working combination must be confirmed with the verification
script in §7.4 before any training code is written — if the pinned versions below don't work, the fix is
to bump to whatever newer PyTorch/CUDA/bitsandbytes release does report `sm_120` support at
implementation time, not to silently downgrade the GPU's capability or ignore the failure.

| Component | Target | Why / risk |
|---|---|---|
| NVIDIA driver | Latest Game Ready or Studio driver for RTX 50-series at install time | Must support CUDA 12.8+ |
| CUDA toolkit (worker image) | 12.8 or newer | First CUDA line with Blackwell (`sm_120`) codegen support |
| PyTorch | 2.7.x+ with `cu128` (or newer) wheel, **not** a `cu121`/`cu124` wheel | Older cu12x wheels do not ship `sm_120` kernels; verify with `torch.cuda.get_device_capability()` returning `(12, 0)` and no kernel warnings |
| Transformers | latest stable at implementation time (no Blackwell-specific constraint — it defers to PyTorch for kernels) | — |
| PEFT / TRL | latest stable | — |
| BitsAndBytes | 0.45.x or newer | Blackwell support landed in bitsandbytes' newer releases; older 0.4x releases predate RTX 50-series and may not load custom CUDA kernels correctly on `sm_120` — **4-bit QLoRA is the path most exposed to this risk** since it depends on bitsandbytes' custom kernels, not just stock PyTorch ops |
| NVML (`pynvml` / `nvidia-ml-py`) | current | GPU telemetry for Observability; unrelated to training-kernel compatibility, lower risk |

## 7.3 VRAM budgeting (16GB card) — what actually fits

Rule of thumb used by `ml/hardware.py`'s resource estimator (and enforced as a hard reject, not a warning,
per §5.4 step 1):

| Model size | Full FT (FP16/BF16) | LoRA (FP16 base) | QLoRA (4-bit base) |
|---|---|---|---|
| ~2–4B (Gemma-2-2B, Qwen2.5-3B, Phi-4-mini) | ~24–40GB → **does not fit** without gradient checkpointing + small batch; fits *marginally* with aggressive memory-saving settings | ~8–10GB → fits comfortably | ~4–6GB → fits easily |
| ~7–9B (Qwen2.5-7B, Gemma-2-9B, Mistral-7B, Llama-3.1-8B) | ~70GB+ → **does not fit** | ~16–18GB → **borderline/does not reliably fit** at default settings; fits with small batch + gradient checkpointing + short sequence length | ~6–9GB → fits comfortably, matches the mock data's `peakVramGb` values (12.4, 13.9) which already assumed QLoRA/LoRA on 7–9B models |
| ~14B (Qwen2.5-14B) | does not fit | does not reliably fit | ~10–14GB → fits, tightly |

These are estimation-table numbers for the wizard's live preview (`POST /experiments/estimate`), not a
promise — actual peak VRAM depends on sequence length, batch size, and gradient-checkpointing settings the
user picks in step 2 of the wizard. The resource estimator is deliberately conservative (rounds up) so the
pre-flight check in §5.4 step 1 fails a launch *before* the GPU worker OOMs mid-training, which is the
expensive way to find out.

**Practical consequence for what ships first:** QLoRA is the adaptation method that reliably works across
the entire existing base-model catalog on this card. LoRA (non-quantized) is safe for the two smallest
base models and workable-with-tuning for the 7–9B tier. Full fine-tuning is realistically only offered for
the sub-4B models, and the UI should reflect that (`POST /experiments/estimate`'s `gpuCompatible: false` +
`notes: [...]` already has a field for exactly this — `FinetuningComponent`'s existing "Resources" step
renders `ResourceEstimate.notes`, so no new UI is needed to surface this guidance).

## 7.4 CPU fallback

- Dataset validation, document parsing, and model-metadata lookups (`default` queue) are CPU-only by
  design — no fallback needed, they never touch the GPU.
- Training and inference have **no automatic CPU fallback** for anything beyond the smallest models: CPU
  fine-tuning of a 7B+ model is impractically slow (hours → days) and would silently violate user
  expectations if it just "worked" at 50x slower. Instead, if NVML reports no usable GPU (or
  `torch.cuda.is_available()` is `False`), the launch endpoint rejects with a clear
  `422 {code: "gpu_unavailable"}` rather than quietly degrading.
- The one real fallback: inference for a *tiny* model (sub-4B) on CPU is viable for a demo/dev path when
  the GPU is busy training — `inference.py` checks GPU availability and falls back to CPU only for
  requests tagged against a sub-4B base/trained model, otherwise queues behind the GPU job.

## 7.5 All VRAM figures in this document are provisional until measured

> **Revision note (post-review):** every number in §7.3's table was a *reasoned estimate*, not a
> measurement, in the original document. That must be stated explicitly and acted on: the table is kept
> below as the starting point for `ml/hardware.py`'s pre-flight estimator (§5.4 step 1 of the
> job-execution doc), but **no adaptation method is marked `implemented: true`, and no base-model/method
> pairing is offered in the wizard without a caveat, until it has passed the five-stage verification in
> §7.6 on the actual box.** "Looks right on paper" and "verified on this GPU" are tracked as two different
> states; the registry in §7.1 only flips to `implemented: true` after the fifth stage.

## 7.6 Five-stage hardware verification (canonical sequence — run on the actual machine, in this order)

> **Revision note (post-review, consistency fix):** earlier drafts of this document and
> [08-docker-architecture.md](08-docker-architecture.md)/[09-implementation-roadmap.md](09-implementation-roadmap.md)
> used a 4-stage numbering that bundled bitsandbytes verification into Stage 1 and bundled "load a model"
> and "train" into a single Stage 4. This section is now the **single canonical definition** of the
> sequence; §8 and §9 are updated to reference these exact five stages by number rather than defining
> their own. The split exists because each stage isolates a genuinely distinct failure surface — bundling
> any two of them makes a failure ambiguous to diagnose.

Each stage is a hard gate — a failure stops progress to the next stage and is fixed (version pin, driver
update, config change) before retrying, rather than worked around by guessing. **Stages 1–3 run on the
host, before any Docker image exists. Stages 4–5 run inside the actual containers.** A result from
Stages 1–3 is never substituted for its Docker counterpart: host-level success does not imply
container-level success, and this document never reports "Docker GPU compatibility: verified" on the
strength of a host-only test — that status is only earned by Stage 4 (visibility) and Stage 5
(load + train), each actually executed inside the container.

**Stage 1 — Host-machine CUDA/PyTorch verification.**

```powershell
nvidia-smi
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available(), torch.cuda.get_device_capability(0))"
```

Checks: the driver reports the GPU at all (`nvidia-smi`); PyTorch was built with a CUDA runtime new
enough to carry `sm_120` kernels; `torch.cuda.is_available()` is `True`; `get_device_capability()`
returns `(12, 0)`. A basic CUDA tensor allocation and op (`torch.rand(4, 4, device='cuda') @
torch.rand(4, 4, device='cuda')`, then `torch.cuda.synchronize()`) is run here too, since "PyTorch can
see the device" and "PyTorch can actually run a kernel on the device" are empirically different failure
points on a very new GPU generation — a kernel-image error surfaces on the *second* check, not the first.

**Stage 2 — BitsAndBytes compatibility verification** (kept separate from Stage 1 because bitsandbytes
ships its own compiled CUDA kernels, independent of PyTorch's — passing Stage 1 says nothing about
whether bitsandbytes' kernels support `sm_120`):

```powershell
python -c "import bitsandbytes as bnb; print(bnb.__version__)"
python -c "
import torch, bitsandbytes as bnb
w = torch.nn.Linear(64, 64).cuda()
layer = bnb.nn.Linear4bit(64, 64, compute_dtype=torch.float16).cuda()
layer.load_state_dict(w.state_dict(), strict=False)
x = torch.randn(2, 64, dtype=torch.float16, device='cuda')
y = layer(x)
torch.cuda.synchronize()
print('bnb 4-bit forward OK', y.shape)
"
```

This is a synthetic 4-bit-layer smoke test, deliberately *not yet* a real model — it isolates "does this
bitsandbytes build run at all on this GPU" from "does loading a specific real model in 4-bit work,"
which is Stage 3's concern. A failure here is diagnosed as a bitsandbytes/CUDA version mismatch, not a
model- or transformers-specific problem.

**Stage 3 — Model loading and forward-pass testing** (still host-only, no Docker): load the smallest
cataloged base model (Phi-4-mini or Gemma-2-2B) with its real tokenizer, in 4-bit via bitsandbytes, run
one real forward pass and a short generation, and record GPU memory used
(`torch.cuda.max_memory_allocated()`). This is the first stage using an actual model rather than a
synthetic layer, and the first to produce a real (if small) VRAM measurement.

**Stage 4 — GPU visibility inside Docker** (the containerized CUDA runtime is a distinct surface from
the host install; passing Stages 1–3 implies nothing about this stage):

```powershell
docker compose run --rm worker-gpu nvidia-smi
docker compose run --rm worker-gpu python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_capability(0))"
```

Requires the NVIDIA Container Toolkit / Docker Desktop GPU support on the host (§8.6/§8.7) and the
`deploy.resources.reservations.devices` block in the `worker-gpu` service definition actually taking
effect. A silent fallback to CPU-only *inside* the container (torch imports fine,
`cuda.is_available()` is `False`) is a distinct, commonly-hit failure mode from Stage 1 passing, caused
by a missing/misconfigured container runtime rather than anything about PyTorch or the GPU itself — this
stage exists specifically to catch that case before it's mistaken for a model or training problem two
stages later. **This stage alone — `nvidia-smi` succeeding inside the container — is explicitly not
sufficient to call "Docker GPU support verified."** It only proves visibility, not that PyTorch/
bitsandbytes/the training loop actually work inside the container; that claim requires Stage 5.

**Stage 5 — Model loading and training inside the actual GPU worker container**: repeats Stage 3's
model-load-and-forward-pass check **inside `worker-gpu`** (not the host), then runs a handful of real
training steps (e.g. 10 steps, batch size 1, the smallest dataset sample available) of a QLoRA SFT run
through the actual `workers/jobs/training.py` code path — not a standalone script — verifying: training
starts, a loss value is computed, gradients update (a tracked parameter's values differ before/after one
optimizer step), a checkpoint can be saved, that checkpoint can be reloaded into a fresh model instance
and produces the same forward-pass output as before saving. **Peak VRAM is measured during this run**
(`torch.cuda.max_memory_allocated()` sampled throughout, plus the NVML reading already wired for
Observability) and recorded, per base-model/method pairing, as the *actual* value — not the §7.3 table's
estimate — in a small versioned file (`ml/measured_vram.json`, committed to the repo, dated, with the
driver/CUDA/PyTorch versions it was measured under) that `ml/hardware.py`'s estimator reads in
preference to the static table whenever a measured entry exists for that exact pairing. **Only after
Stage 5 passes, inside the container, for a given base-model × adaptation-method pairing** is "Docker GPU
compatibility" reported as verified for that pairing, and only then does `ADAPTATION_REGISTRY`/the wizard
mark it available without a "provisional estimate" warning — a pairing that has only passed Stages 1–4
is not offered in the wizard at all.

**Explicit prerequisite chain**: Stage 2 assumes Stage 1 passed (no point testing bitsandbytes on a
PyTorch install that can't even run a bare CUDA op); Stage 3 assumes Stage 2 passed; Stage 4 is
independent of Stages 1–3 in principle (it tests the container, not the host Python environment) but is
only attempted after Stage 1 passes, since a host with no working CUDA stack at all makes a Docker GPU
test moot; Stage 5 strictly requires Stage 4 to have passed first (no point loading a model inside a
container that can't see the GPU) and reuses the exact model/config already proven in Stage 3.

## 7.7 Configurable VRAM safety margin

`ml/hardware.py`'s pre-flight check (§5.4 step 1 of the job-execution doc) does not compare the estimate
directly against free VRAM — it adds a configurable safety margin:

```python
# config.py
VRAM_SAFETY_MARGIN_GB: float = 1.5   # env-overridable: VRAM_SAFETY_MARGIN_GB
```

`estimated_or_measured_vram_gb + VRAM_SAFETY_MARGIN_GB` is what's actually checked against
NVML-reported free memory before a launch is accepted. The margin exists because actual peak usage varies
run-to-run with sequence-length distribution in the specific dataset batch, OS/driver overhead, and
whether another process (even briefly) touches the GPU; 1.5GB is a starting default, not a tuned
constant, specifically because it's expected to need adjustment once Stage 4 (§7.6) produces real
measured variance data across several runs of the same pairing — the config knob exists so that
adjustment is a settings change, not a code change.

## 7.8 Explicit hardware assumptions on every resource estimate

`ResourceEstimate` (the existing interface the wizard's "Resources" step already renders) gains one
additive field so the UI can show *what the number assumes*, not just the number:

```ts
export interface ResourceEstimate {
  estimatedVramGb: number;
  estimatedDurationMinutes: number;
  estimatedDiskGb: number;
  gpuCompatible: boolean;
  notes: string[];
  basis?: 'measured' | 'estimated';   // new, optional — which of §7.6/§7.3 produced this number
}
```

When `basis: 'estimated'`, one of the existing free-text `notes` entries states the assumption plainly
(e.g. "Based on a static per-method VRAM table; not yet measured on this hardware for this exact
base model/method pairing — actual usage may vary.") — reusing the `notes` array the component already
renders rather than adding new UI, consistent with the brief's "no visual redesign" rule, while still
surfacing the distinction the review asked for.

## 7.9 Verification sequencing in the roadmap

Stages 1–5 above are the canonical sequence referenced by every other document in this set.
[09-implementation-roadmap.md](09-implementation-roadmap.md) distributes them across the phases that
already needed them, rather than bolting them on as one separate phase: **Phase 2.0 covers Stages
1–3** (all host-level, pre-Docker — cheapest to fail fast on, before any container is even built),
**Phase 2.6 covers Stage 4** (GPU visibility inside the built `worker-gpu` image, nothing more claimed
at that point), and **Phase 2.7 covers Stage 5** (the real training smoke test, inside the container,
measured against the actual QLoRA pipeline being brought up in that phase — this is also where "Docker
GPU compatibility: verified" is first allowed to be written down, not before). See
[08-docker-architecture.md §8.8](08-docker-architecture.md) for the Docker-specific framing of Stages
4–5, which now references this section by stage number rather than restating its own count.
