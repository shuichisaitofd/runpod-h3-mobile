"""CPU-safe checks and idempotent workflow edits; never installs or downloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone, timedelta
from importlib.metadata import version

COMFY = '4ff9e8438fef74e5953a852e9ce22b738f0c837a'
VEDA = '60bfae688897dc41bc8685ca9f3130d7ed8f3b0c'
CONTINUATION = '4b1edd678de7356beebf3761b2532a35e07d0389'
PREDICTOR = 'models/veda/minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors'
PREDICTOR_SHA = '2a8d8845c5342756a2781e8e69563940e4bb573c9a40ebb534915ff8fd76573a'
WORKSPACE = Path('/workspace/runpod-slim/ComfyUI')
BAKED = Path('/opt/comfyui-baked')
JST = timezone(timedelta(hours=9))


def patch_workflows(root):
    """Apply b3's existing INT8 selection before either copy starts serving."""
    for p in (root / 'custom_nodes/ComfyUI-H3-Mobile/api_workflows').glob('*.json'):
        graph = json.loads(p.read_text())
        changed = False
        for node in graph.values():
            if isinstance(node, dict) and node.get('class_type') == 'PathchSageAttentionKJ':
                node['class_type'] = 'ModelAttentionBackend'
                node['inputs'] = {'model': node['inputs']['model'], 'attention': 'comfy kitchen attention'}
                changed = True
        if changed:
            p.write_text(json.dumps(graph, indent=2) + '\n')


def revision(path):
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def validate(root, verify_hash=False):
    assert revision(root) == COMFY, 'ComfyUI core is not the pinned v0.47.0'
    assert revision(root / 'custom_nodes/Veda-on-ComfyUI') == VEDA, 'Veda revision mismatch'
    assert revision(root / 'custom_nodes/Herrgotts-H3-Infinite-Continuation-Suite') == CONTINUATION, 'Continuation revision mismatch'
    for package, expected in [('torch', '2.10.0+cu130'), ('torchvision', '0.25.0+cu130'), ('torchaudio', '2.10.0+cu130'), ('sageattention', '2.2.0')]:
        assert version(package) == expected, f'{package} changed; persistent venv may override image packages'
    predictor = root / PREDICTOR
    assert predictor.stat().st_size == 275415648, 'Predictor size mismatch'
    if verify_hash:
        with predictor.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        assert digest == PREDICTOR_SHA, 'Predictor SHA256 mismatch'


def event(stage):
    now = time.time()
    item = {'stage': stage, 'at_jst': datetime.fromtimestamp(now, JST).isoformat(),
            'seconds_since_entrypoint': round(now - float(os.environ.get('H3_VEDA_STARTED_AT', now)), 3)}
    with Path('/workspace/veda_startup_events.jsonl').open('a') as f:
        f.write(json.dumps(item) + '\n')
    print('[H3 Veda prebuilt]', json.dumps(item), flush=True)


def prepare():
    # Standard bundle sync preserves models. Link only a missing predictor on an
    # existing workspace; never replace a user file or delete existing models.
    predictor = WORKSPACE / PREDICTOR
    if not predictor.exists() and not predictor.is_symlink():
        predictor.parent.mkdir(parents=True, exist_ok=True)
        predictor.symlink_to(BAKED / PREDICTOR)
    patch_workflows(WORKSPACE)
    validate(WORKSPACE)
    event('workspace_prepared')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--validate-image', action='store_true')
    parser.add_argument('--prepare-workspace', action='store_true')
    args = parser.parse_args()
    if args.validate_image:
        validate(BAKED, verify_hash=True)
    elif args.prepare_workspace:
        prepare()
