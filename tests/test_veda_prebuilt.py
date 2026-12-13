import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import contextlib
import io
import os
import sys
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('veda_runtime', Path(__file__).resolve().parents[1] / 'veda-prebuilt/runtime.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)
cpu_spec = importlib.util.spec_from_file_location('cpu_setup', Path(__file__).resolve().parents[1] / 'veda-prebuilt/configure_cpu.py')
cpu_setup = importlib.util.module_from_spec(cpu_spec)
cpu_spec.loader.exec_module(cpu_setup)


class WorkflowPreparationTests(unittest.TestCase):
    def test_cpu_hook_is_synced_without_replacing_the_normal_launch(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            start = root / 'start.sh'
            original = 'BAKED_NODES=("Veda-on-ComfyUI" "ExistingNode")\npython main.py $FIXED_ARGS &\n'
            start.write_text(original)
            cpu_setup.install(root, start)
            result = start.read_text()
            self.assertIn('"ExistingNode"', result)
            self.assertIn('python main.py $FIXED_ARGS &', result)
            self.assertEqual(result.count('"H3CPUThreads"'), 1)
            hook = root / 'custom_nodes/H3CPUThreads/__init__.py'
            self.assertTrue(hook.is_file())
            cpu_setup.install(root, start)
            self.assertEqual(start.read_text(), result)

    def test_cpu_hook_limits_torch_without_touching_cuda_or_model_data(self):
        class FakeTorch:
            intra = 128
            inter = 128
            def set_num_threads(self, value): self.intra = value
            def set_num_interop_threads(self, value): self.inter = value
            def get_num_threads(self): return self.intra
            def get_num_interop_threads(self): return self.inter
        fake = FakeTorch()
        source = Path(cpu_setup.__file__).with_name('cpu_threads.py').read_text()
        namespace = {}
        with patch.dict(sys.modules, {'torch': fake}), contextlib.redirect_stdout(io.StringIO()):
            exec(compile(source, 'cpu_threads.py', 'exec'), namespace)
        self.assertEqual((fake.intra, fake.inter), (12, 12))
        self.assertEqual(namespace['NODE_CLASS_MAPPINGS'], {})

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
