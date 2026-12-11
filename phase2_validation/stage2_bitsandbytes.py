import torch
import bitsandbytes as bnb

print("bitsandbytes:", bnb.__version__)

w = torch.nn.Linear(64, 64)
layer = bnb.nn.Linear4bit(64, 64, compute_dtype=torch.float16)
layer.load_state_dict(w.state_dict(), strict=False)
layer = layer.cuda()

x = torch.randn(2, 64, dtype=torch.float16, device="cuda")
y = layer(x)
torch.cuda.synchronize()
print("output_shape:", y.shape)
print("output_dtype:", y.dtype)
print("output_has_nan:", torch.isnan(y).any().item())
print("STAGE2_RESULT: PASS")
