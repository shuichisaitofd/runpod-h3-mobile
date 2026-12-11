"""In-container readiness reporting only; no git/pip/download/restart."""
import json
from pathlib import Path
import time
from urllib.request import urlopen
from runtime import event

status = Path('/workspace/veda_boot_status.txt')
started = time.monotonic()
while time.monotonic() - started < 1800:
    try:
        with urlopen('http://127.0.0.1:8188/object_info/VedaSparseAttention', timeout=5) as r:
            info = json.load(r)
        if 'VedaSparseAttention' in info:
            event('veda_ready')
            status.write_text('OK: Veda is ready (ComfyUI v0.47.0, prebuilt)\n')
            break
    except Exception:
        pass
    time.sleep(2)
else:
    event('readiness_timeout')
    status.write_text('FAILED: prebuilt Veda readiness timed out; inspect ComfyUI log\n')
