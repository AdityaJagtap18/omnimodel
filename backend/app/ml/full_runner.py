"""Full fine-tuning: every base-model parameter is trainable, no PEFT adapter involved. Uses
bitsandbytes' 8-bit AdamW to keep optimizer-state memory down (full fp32 Adam states for a full
fine-tune would roughly double peak VRAM over this), combined with gradient checkpointing -- the
same memory techniques §7.3's static table already assumes a full fine-tune needs to be even
remotely feasible on a single consumer GPU.
"""


def build_optimizer(model, learning_rate: float):
    import bitsandbytes as bnb

    return bnb.optim.AdamW8bit([p for p in model.parameters() if p.requires_grad], lr=learning_rate)
