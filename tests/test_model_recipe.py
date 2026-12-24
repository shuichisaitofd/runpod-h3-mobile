"""Models with their own sampling recipe: registry entry and what /eros/status returns."""
import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'h3-mobile/lora_routes.py'
TREE = ast.parse(SOURCE.read_text(encoding='utf-8'))


def status():
    n = {'web': SimpleNamespace(json_response=lambda d: d)}
    for node in TREE.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == 'EROS_MODELS':
            exec(compile(ast.Module([node], []), str(SOURCE), 'exec'), n)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == 'h3_mobile_eros_status':
            node.decorator_list = []
            exec(compile(ast.Module([node], []), str(SOURCE), 'exec'), n)
    n['_EROS_STATE'] = {k: {'status': 'missing', 'downloaded': 0, 'total': s['size'], 'error': None}
                        for k, s in n['EROS_MODELS'].items()}
    return n['EROS_MODELS'], asyncio.run(n['h3_mobile_eros_status'](None))['models']


def constants():
    n = {}
    for node in TREE.body:
        t = node.targets[0] if isinstance(node, ast.Assign) else None
        name = getattr(t, 'id', '') or getattr(getattr(t, 'value', None), 'id', '')
        if name in ('MANAGED_LORA_SPECS', 'MANAGED_HF_SOURCES', 'MANAGED_AUTO'):
            exec(compile(ast.Module([node], []), str(SOURCE), 'exec'), n)
    return n


class ModelRecipeTests(unittest.TestCase):
    def test_triprism_is_the_only_model_fetched_at_start(self):
        specs, out = status()
        self.assertEqual([k for k, s in specs.items() if s['auto']], ['triprism'])
        self.assertEqual([k for k, m in out.items() if m['recipe']], ['triprism'])

    def test_presets_and_their_loras_are_fetched_at_start(self):
        r = status()[1]['triprism']['recipe']
        self.assertEqual([(p['id'], p['steps']) for p in r['presets']], [('8', 8), ('6', 6), ('4', 4), ('4lora', 4)])
        self.assertIn(r['default'], [p['id'] for p in r['presets']])
        c = constants()
        files = [l['filename'] for p in r['presets'] for l in p.get('loras', [])]
        self.assertEqual(len(files), 2)
        for f in files:
            self.assertEqual(len(c['MANAGED_LORA_SPECS'][f]), 64)
            self.assertIn(f, c['MANAGED_AUTO'])
            self.assertTrue(c['MANAGED_HF_SOURCES'][f][0].endswith('/' + f))


if __name__ == '__main__':
    unittest.main()
