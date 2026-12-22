"""Exercise the real scheduling functions with controlled, offline downloads."""
import ast
import asyncio
import contextlib
import io
from pathlib import Path
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / 'h3-mobile/lora_routes.py'
TREE = ast.parse(SOURCE.read_text())
FUNCTIONS = {n.name: n for n in ast.walk(TREE) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def load_functions(names, namespace):
    module = ast.Module(body=[FUNCTIONS[n] for n in names], type_ignores=[])
    exec(compile(module, str(SOURCE), 'exec'), namespace)


class FastStartTests(unittest.IsolatedAsyncioTestCase):
    def namespace(self):
        return {'asyncio': asyncio, '_pkg': SimpleNamespace(_download_tasks={}, _download_state={}),
                '_EROS_TASKS': {}, '_H3_STARTUP_MODELS_SCHEDULED': asyncio.Event(),
                '_H3_CORE_DOWNLOAD_SLOTS': asyncio.Semaphore(2)}

    async def test_auto_loras_wait_for_common_and_default_models(self):
        n = self.namespace()
        load_functions(['_wait_for_startup_models'], n)
        common, default = asyncio.Event(), asyncio.Event()
        n['_pkg']._download_tasks['encoder'] = asyncio.create_task(common.wait())
        n['_EROS_TASKS']['default'] = asyncio.create_task(default.wait())
        waiting = asyncio.create_task(n['_wait_for_startup_models']())
        await asyncio.sleep(0)
        self.assertFalse(waiting.done(), 'must not race the startup callback')
        n['_H3_STARTUP_MODELS_SCHEDULED'].set()
        common.set()
        await asyncio.sleep(0)
        self.assertFalse(waiting.done(), 'default model still needs bandwidth')
        default.set()
        await waiting

    async def test_cancelling_loras_does_not_cancel_models(self):
        n = self.namespace()
        load_functions(['_wait_for_startup_models'], n)
        release = asyncio.Event()
        core = asyncio.create_task(release.wait())
        n['_pkg']._download_tasks['encoder'] = core
        n['_H3_STARTUP_MODELS_SCHEDULED'].set()
        waiting = asyncio.create_task(n['_wait_for_startup_models']())
        await asyncio.sleep(0)
        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError): await waiting
        self.assertFalse(core.cancelled())
        release.set()
        await core

    async def test_failed_model_does_not_permanently_block_optional_downloads(self):
        n = self.namespace()
        load_functions(['_wait_for_startup_models'], n)
        async def fail(): raise RuntimeError('controlled model failure')
        n['_EROS_TASKS']['default'] = asyncio.create_task(fail())
        n['_H3_STARTUP_MODELS_SCHEDULED'].set()
        await n['_wait_for_startup_models']()

    async def test_default_models_are_scheduled_before_barrier(self):
        n = self.namespace()
        n['EROS_MODELS'] = {'default': {'auto': True}, 'optional': {'auto': False}}
        scheduled = []
        def start(key):
            self.assertFalse(n['_H3_STARTUP_MODELS_SCHEDULED'].is_set())
            scheduled.append(key)
        n['_eros_start'] = start
        load_functions(['_auto_eros_on_startup'], n)
        await n['_auto_eros_on_startup'](None)
        self.assertEqual(scheduled, ['default'])
        self.assertTrue(n['_H3_STARTUP_MODELS_SCHEDULED'].is_set())

    async def test_at_most_two_common_files_download_together(self):
        n = self.namespace()
        release, started = asyncio.Event(), asyncio.Event()
        count, maximum, calls = 0, 0, []
        async def fetch(key):
            nonlocal count, maximum
            calls.append(key)
            count += 1; maximum = max(maximum, count)
            if count == 2: started.set()
            await release.wait()
            count -= 1
        n['_h3_parallel_download_unlimited'] = fetch
        load_functions(['_h3_parallel_download_one'], n)
        tasks = [asyncio.create_task(n['_h3_parallel_download_one'](str(i))) for i in range(5)]
        await started.wait()
        self.assertEqual(len(calls), 2)
        release.set()
        await asyncio.gather(*tasks)
        self.assertEqual(maximum, 2)
        self.assertEqual(len(calls), 5)

    async def test_cancelled_queued_file_is_paused_without_leaking_slot(self):
        n = self.namespace()
        n['_H3_CORE_DOWNLOAD_SLOTS'] = asyncio.Semaphore(0)
        n['_pkg']._download_state['encoder'] = {'status': 'queued'}
        async def fetch(key): self.fail('cancelled queued download must not start')
        n['_h3_parallel_download_unlimited'] = fetch
        load_functions(['_h3_parallel_download_one'], n)
        task = asyncio.create_task(n['_h3_parallel_download_one']('encoder'))
        n['_pkg']._download_tasks['encoder'] = task
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError): await task
        self.assertEqual(n['_pkg']._download_state['encoder']['status'], 'paused')
        self.assertNotIn('encoder', n['_pkg']._download_tasks)

    async def test_explicit_lora_request_bypasses_startup_barrier(self):
        n = self.namespace()
        calls = []
        class Response:
            status = 200
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            async def json(self): return {'assets': [{'name': 'neutral.safetensors'}]}
        class Session:
            def __init__(self, **kwargs): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *args): pass
            def get(self, *args, **kwargs): return Response()
        async def wait(): calls.append('wait')
        async def download(*args): calls.append('download')
        n.update(aiohttp=SimpleNamespace(ClientTimeout=lambda **kw: None, ClientSession=Session),
                 _wait_for_startup_models=wait, _download_managed_lora=download,
                 MANAGED_LORA_SPECS={'neutral.safetensors': 'hash'}, MANAGED_AUTO={'neutral.safetensors'},
                 MANAGED_HF_SOURCES={}, _MANAGED_DOWNLOAD_STATE={'neutral.safetensors': {'status':'queued'}},
                 GITHUB_RELEASE_API='https://offline.invalid/', _github_headers=lambda _: {},
                 folder_paths=SimpleNamespace(get_filename_list=lambda _: []), _MANAGED_DOWNLOAD_TASK=None)
        load_functions(['_sync_managed_loras'], n)
        await n['_sync_managed_loras'](['neutral.safetensors'], on_demand=True)
        self.assertEqual(calls, ['download'])
        calls.clear()
        await n['_sync_managed_loras']()
        self.assertEqual(calls, ['wait', 'download'])

    def test_parallel_wrapper_is_installed_and_catalog_policy_is_preserved(self):
        text = SOURCE.read_text()
        self.assertIn('_pkg._download_one = _h3_parallel_download_one', text)
        self.assertIn('_h3_parallel_download_one._h3_parallel = True', text)
        constants = {n.targets[0].id: n.value for n in TREE.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
        self.assertEqual(ast.literal_eval(constants['_EROS_PARALLEL']), 8)
        auto = ast.literal_eval(constants['MANAGED_AUTO'])
        self.assertEqual(len(auto), 35)
        self.assertIn('HMNSFW_V4_minimax-h3.safetensors', auto)
        self.assertIn('minimax-jav-voice-v2.safetensors', auto)
        self.assertIn('tear_off_clothes_e995_r8.safetensors', auto)
        self.assertIn('breast_size_sliderv2_e995_r4.safetensors', auto)
        self.assertNotIn('HMNSFW-Extreme-Realism.safetensors', auto)


if __name__ == '__main__': unittest.main()
