"""Unwanted-video selection in lora_routes.py, using the real handler code (no ComfyUI/GPU).

The functions are taken out of h3-mobile/lora_routes.py with ast and run against a temporary
output folder, so this checks the same code that runs on RunPod and Modal.
"""
import ast
import asyncio
import json
import shutil
import tempfile
import time
import types
import unittest
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = {"_sel_relative", "_sel_prepare", "_sel_filter", "h3_mobile_download_selection",
         "h3_mobile_long_download", "_long_is_part", "_long_zip"}


class HTTPError(Exception):
    def __init__(self, *, text):
        super().__init__(text)
        self.text = text


class FileResponse:
    def __init__(self, path):
        self.path, self.headers = Path(path), {}


class JSON:
    def __init__(self, data):
        self.data = data


def load(root):
    tree = ast.parse((ROOT / "h3-mobile" / "lora_routes.py").read_text())
    nodes = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in NAMES:
            n.decorator_list = []
            nodes.append(n)
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in ("_SEL_TTL", "_SEL_MAX", "_SELECTIONS", "_LONG_VIDEO_EXT", "_LONG_PART_RE") for t in n.targets):
            nodes.append(n)
    async def later(*a):
        pass
    web = types.SimpleNamespace(HTTPBadRequest=HTTPError, HTTPNotFound=HTTPError, FileResponse=FileResponse,
                                json_response=lambda d: JSON(d))
    import re as _re_mod
    env = dict(Path=Path, asyncio=asyncio, _re=_re_mod, _time=time, _uuid=uuid, _json=json, _tempfile=tempfile,
               _shutil_mod=shutil, _zipfile=zipfile, web=web, _long_out=lambda: root, _long_rm_later=later)
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes, type_ignores=[])), "lora_routes.py", "exec"), env)
    missing = NAMES - set(env)
    if missing:
        raise AssertionError("missing in lora_routes.py: " + ", ".join(sorted(missing)))
    return env


class Req:
    def __init__(self, body=None, query=None):
        self.body, self.query = body, query or {}

    async def json(self):
        return self.body


class UnwantedSelectionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.a = self.root / "video" / "a.mp4"
        self.b = self.root / "video" / "b.mp4"
        self.part = self.root / "video" / "h3long" / "parts" / "p.mp4"
        for p in (self.a, self.b, self.part):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(p.name.encode())
        self.env = load(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    async def mark(self, name="a.mp4", sub="video"):
        r = await self.env["h3_mobile_download_selection"](
            Req({"version": 1, "action": "mark", "file": {"filename": name, "subfolder": sub, "type": "output"}}))
        return r.data["file"]

    async def zip_names(self, token, kind="main"):
        r = await self.env["h3_mobile_long_download"](Req(query={"kind": kind, "selection": token}))
        try:
            with zipfile.ZipFile(r.path) as z:
                return {Path(n).name for n in z.namelist()}
        finally:
            shutil.rmtree(r.path.parent, ignore_errors=True)

    async def test_mark_returns_size_and_mtime(self):
        f = await self.mark()
        self.assertEqual(f["size"], self.a.stat().st_size)
        self.assertEqual(f["mtime_ns"], str(self.a.stat().st_mtime_ns))

    async def test_marked_video_is_left_out_of_zip_and_kept_on_disk(self):
        f = await self.mark()
        r = await self.env["h3_mobile_download_selection"](Req({"version": 1, "kind": "main", "unwanted": [f]}))
        self.assertEqual(r.data["remaining"], 1)
        self.assertEqual(await self.zip_names(r.data["selection"]), {"b.mp4"})
        self.assertTrue(self.a.is_file() and self.b.is_file())

    async def test_without_selection_zip_is_unchanged(self):
        r = await self.env["h3_mobile_long_download"](Req(query={"kind": "main"}))
        try:
            with zipfile.ZipFile(r.path) as z:
                self.assertEqual({Path(n).name for n in z.namelist()}, {"a.mp4", "b.mp4"})
        finally:
            shutil.rmtree(r.path.parent, ignore_errors=True)

    async def test_replaced_video_with_same_name_is_kept(self):
        f = await self.mark()
        time.sleep(0.01)
        self.a.write_bytes(b"new and longer content")
        r = await self.env["h3_mobile_download_selection"](Req({"version": 1, "kind": "main", "unwanted": [f]}))
        self.assertEqual(await self.zip_names(r.data["selection"]), {"a.mp4", "b.mp4"})

    async def test_all_marked_stops_with_not_found(self):
        fa, fb = await self.mark("a.mp4"), await self.mark("b.mp4")
        with self.assertRaises(HTTPError):
            await self.env["h3_mobile_download_selection"](Req({"version": 1, "kind": "main", "unwanted": [fa, fb]}))

    async def test_parts_zip_excludes_marked_part_only(self):
        f = await self.mark("p.mp4", "video/h3long/parts")
        q = self.root / "video" / "h3long" / "parts" / "q.mp4"
        q.write_bytes(b"q")
        r = await self.env["h3_mobile_download_selection"](Req({"version": 1, "kind": "parts", "unwanted": [f]}))
        self.assertEqual(await self.zip_names(r.data["selection"], "parts"), {"q.mp4"})

    async def test_bad_token_and_bad_paths_are_rejected(self):
        with self.assertRaises(HTTPError):
            await self.env["h3_mobile_long_download"](Req(query={"kind": "main", "selection": "0" * 32}))
        for item in ({"filename": "../x.mp4", "subfolder": "video"}, {"filename": "a.mp4", "subfolder": "../video"},
                     {"filename": "a.mp4", "subfolder": "input"}):
            with self.assertRaises(HTTPError):
                await self.env["h3_mobile_download_selection"](Req({"version": 1, "action": "mark", "file": item}))


if __name__ == "__main__":
    unittest.main()
