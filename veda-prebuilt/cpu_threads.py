"""ComfyUI node hook: run only after ComfyUI configures its CUDA allocator."""
import json
import os
import torch

torch.set_num_threads(12)
try:
    torch.set_num_interop_threads(12)
except RuntimeError:
    # Some third-party nodes may already have initialized the inter-op pool.
    # Keep serving, with the intra-op limit and environment limits in place.
    pass

print('[H3 CPU LIMIT] ' + json.dumps({
    'intraop_threads': torch.get_num_threads(),
    'interop_threads': torch.get_num_interop_threads(),
    'OMP_NUM_THREADS': os.environ.get('OMP_NUM_THREADS'),
    'MKL_NUM_THREADS': os.environ.get('MKL_NUM_THREADS'),
    'OPENBLAS_NUM_THREADS': os.environ.get('OPENBLAS_NUM_THREADS'),
}), flush=True)

NODE_CLASS_MAPPINGS = {}
NODE_DISPLAY_NAME_MAPPINGS = {}
