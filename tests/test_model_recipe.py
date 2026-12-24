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


class ModelRecipeTests(unittest.TestCase):
    def test_triprism_is_registered_on_demand_with_its_recipe(self):
        specs, out = status()
        self.assertEqual([k for k, s in specs.items() if s['auto']], ['v10'])
        self.assertEqual(out['triprism']['recipe']['steps'], 8)
        self.assertIn(8, out['triprism']['recipe']['steps_options'])
        self.assertEqual(out['triprism']['status'], 'missing')
        self.assertEqual(len(specs['triprism']['sha256']), 64)

    def test_other_models_have_no_recipe(self):
        _, out = status()
        self.assertEqual([k for k, m in out.items() if m['recipe']], ['triprism'])


if __name__ == '__main__':
    unittest.main()
