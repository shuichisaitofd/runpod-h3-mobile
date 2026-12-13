#!/bin/bash
set -Eeuo pipefail
# Set before the normal ComfyUI interpreter starts; do not pre-import torch.
export OMP_NUM_THREADS=12 MKL_NUM_THREADS=12 OPENBLAS_NUM_THREADS=12 NUMEXPR_NUM_THREADS=12
mkdir -p /workspace
export H3_VEDA_STARTED_AT
H3_VEDA_STARTED_AT=$(date +%s)
python3.12 -c 'import sys; sys.path.insert(0,"/opt/h3-veda-prebuilt"); from runtime import event; event("entrypoint")'
printf '%s\n' 'WAITING: ComfyUI is starting (prebuilt Veda)' > /workspace/veda_boot_status.txt
# This replaces the old installer entirely. /run-h3.sh still performs the
# verified host/runtime checks, then /start.sh synchronizes the baked bundle.
nohup python3.12 /opt/h3-veda-prebuilt/ready.py >> /workspace/veda_boot_setup.log 2>&1 < /dev/null &
exec /run-h3.sh "$@"
