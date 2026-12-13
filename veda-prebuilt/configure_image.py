from pathlib import Path
from runtime import patch_workflows
from configure_cpu import install

root = Path('/opt/comfyui-baked')
patch_workflows(root)
start = Path('/start.sh')
s = start.read_text()
old = 'BAKED_NODES=("ComfyUI-Manager" "ComfyUI-KJNodes" "Civicomfy" "ComfyUI-RunpodDirect")'
assert s.count(old) == 1, 'Base startup node list changed'
s = s.replace(old, old[:-1] + ' "Veda-on-ComfyUI" "Herrgotts-H3-Infinite-Continuation-Suite")')
hook = 'python main.py $FIXED_ARGS &'
assert s.count(hook) == 1, 'Base startup launch hook changed'
s = s.replace(hook, 'python /opt/h3-veda-prebuilt/runtime.py --prepare-workspace\n' + hook)
start.write_text(s)
install(root, start)
