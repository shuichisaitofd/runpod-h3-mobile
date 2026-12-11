import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('veda_runtime', Path(__file__).resolve().parents[1] / 'veda-prebuilt/runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class WorkflowPreparationTests(unittest.TestCase):
    def test_b3_attention_conversion_preserves_graph_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            folder = root / 'custom_nodes/ComfyUI-H3-Mobile/api_workflows'
            folder.mkdir(parents=True)
            p = folder / 'i2v.json'
            graph = {'patch': {'class_type': 'PathchSageAttentionKJ', 'inputs': {'model': ['model', 0], 'sage_attention': 'auto'}},
                     'model': {'class_type': 'Loader', 'inputs': {'filename': 'existing.safetensors'}},
                     'sampler': {'class_type': 'Sampler', 'inputs': {'model': ['patch', 0], 'seed': 12345}}}
            p.write_text(json.dumps(graph))
            runtime.patch_workflows(root)
            result = json.loads(p.read_text())
            self.assertEqual(result['patch'], {'class_type': 'ModelAttentionBackend', 'inputs': {'model': ['model', 0], 'attention': 'comfy kitchen attention'}})
            self.assertEqual(result['model'], graph['model'])
            self.assertEqual(result['sampler'], graph['sampler'])
            before = p.read_bytes()
            runtime.patch_workflows(root)
            self.assertEqual(p.read_bytes(), before)
