"""Build-time installation of the CPU limit; never wraps or imports ComfyUI."""
from pathlib import Path
import shutil


def install(root, start):
    text = start.read_text()
    lines = text.splitlines(keepends=True)
    matches = [i for i, line in enumerate(lines) if line.startswith('BAKED_NODES=(')]
    assert len(matches) == 1, 'Base startup node list changed'
    index = matches[0]
    assert 'Veda-on-ComfyUI' in lines[index], 'Expected the prepared Veda image'
    assert lines[index].rstrip().endswith(')'), 'Unexpected startup node list'
    if '"H3CPUThreads"' not in lines[index]:
        lines[index] = lines[index].rstrip()[:-1] + ' "H3CPUThreads")\n'
        start.write_text(''.join(lines))
    target = root / 'custom_nodes/H3CPUThreads'
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name('cpu_threads.py'), target / '__init__.py')


if __name__ == '__main__':
    install(Path('/opt/comfyui-baked'), Path('/start.sh'))
