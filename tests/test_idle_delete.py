"""Idle auto delete in lora_routes.py, using the real code with the network replaced."""
import ast
import os
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"_idle_target", "_idle_minutes", "_idle_delete", "_idle_step"}


def load():
    tree = ast.parse((ROOT / "h3-mobile" / "lora_routes.py").read_text())
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    calls = []
    ns = {"os": os, "_IDLE": {"since": 1000.0},
          "_idle_http": lambda *a: calls.append(a) or "{}"}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "idle", "exec"), ns)
    return ns, calls


class IdleDeleteTest(unittest.TestCase):
    def test_deletes_only_after_thirty_idle_minutes(self):
        ns, _ = load()
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(ns["_idle_step"](False, 1000 + 29 * 60))
            self.assertTrue(ns["_idle_step"](False, 1000 + 30 * 60))

    def test_generation_restarts_the_clock(self):
        ns, _ = load()
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(ns["_idle_step"](True, 5000))
            self.assertFalse(ns["_idle_step"](False, 5000 + 29 * 60))
            self.assertTrue(ns["_idle_step"](False, 5000 + 30 * 60))

    def test_off_and_no_provider(self):
        ns, _ = load()
        with mock.patch.dict(os.environ, {"H3_IDLE_DELETE_MIN": "0"}, clear=True):
            self.assertFalse(ns["_idle_step"](False, 10 ** 9))
            self.assertIsNone(ns["_idle_target"]())

    def test_each_provider_deletes_itself(self):
        ns, calls = load()
        with mock.patch.dict(os.environ, {"CONTAINER_ID": "123", "CONTAINER_API_KEY": "k"}, clear=True):
            self.assertEqual(ns["_idle_target"](), "vast")
            ns["_idle_delete"]("vast")
        with mock.patch.dict(os.environ, {"RUNPOD_POD_ID": "abc123", "RUNPOD_API_KEY": "k"}, clear=True):
            self.assertEqual(ns["_idle_target"](), "runpod")
            ns["_idle_delete"]("runpod")
        self.assertEqual(calls[0][:2], ("DELETE", "https://console.vast.ai/api/v0/instances/123/"))
        self.assertEqual(calls[1][1], "https://api.runpod.io/graphql")
        self.assertEqual(__import__("json").loads(calls[1][3])["query"],
                         'mutation { podTerminate(input: { podId: "abc123" }) }')


if __name__ == "__main__":
    unittest.main()
