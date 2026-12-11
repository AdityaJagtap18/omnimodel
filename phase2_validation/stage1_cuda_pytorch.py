import sys
import torch

print("python:", sys.version)
print("torch:", torch.__version__)
print("torch.version.cuda:", torch.version.cuda)
print("cuda_available:", torch.cuda.is_available())

if torch.cuda.is_available():
    print("device_count:", torch.cuda.device_count())
    print("device_name:", torch.cuda.get_device_name(0))
    cap = torch.cuda.get_device_capability(0)
    print("compute_capability:", cap)

    # basic CUDA tensor allocation + computation + sync
    a = torch.rand(1024, 1024, device="cuda")
    b = torch.rand(1024, 1024, device="cuda")
    c = a @ b
    torch.cuda.synchronize()
    print("matmul_result_shape:", c.shape)
    print("matmul_result_sample:", c[0, 0].item())
    print("STAGE1_RESULT: PASS")
else:
    print("STAGE1_RESULT: FAIL (cuda not available)")
