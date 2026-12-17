"""Offline ZIP endpoint tests, using the actual handlers without ComfyUI/GPU."""
import ast
import asyncio
import importlib.util
from pathlib import Path
import tempfile
import types
import unittest
import zipfile
import shutil
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('selection', ROOT/'h3-mobile/download_selection.py')
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

class HTTPError(Exception):
    def __init__(self, *, text): super().__init__(text)

class Response:
    def __init__(self, path): self.path, self.headers = Path(path), {}

class SelectionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        s._selections.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.a = self.root/'video/test/a.mp4'
        self.b = self.root/'video/test/b.mp4'
        self.part = self.root/'video/h3long/parts/p.mp4'
        for p in (self.a, self.b, self.part): p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(p.name.encode())

    def tearDown(self): self.tmp.cleanup()

    def prepare(self, kind='main', filename='a.mp4', subfolder='video/test'):

        item={'filename':filename,'subfolder':subfolder,'type':'output'}
        path=self.root/subfolder/filename
        if path.is_file():
            stat=path.stat();item.update(size=stat.st_size,mtime_ns=str(stat.st_mtime_ns))
        return s.prepare_selection({'version':1,'kind':kind,'unwanted':[item]})['selection']

    async def test_real_zip_handlers_exclude_before_archiving_and_preserve_originals(self):
        async def later(*args): pass
        env = dict(Path=Path, asyncio=asyncio, tempfile=tempfile, shutil=shutil, zipfile=zipfile,
                   _tempfile=tempfile, _shutil_mod=shutil, _zipfile=zipfile, OUTPUT_DIR=self.root,
                   _long_out=lambda:self.root, _long_is_part=lambda p:p.parent.name=='parts',
                   _LONG_VIDEO_EXT={'.mp4'}, _delete_later=later, _long_rm_later=later,
                   filter_selection=s.filter_selection,
                   web=types.SimpleNamespace(HTTPBadRequest=HTTPError,HTTPNotFound=HTTPError,FileResponse=Response))
        for file, names in [('__init__.py', {'h3_mobile_download_all'}),('lora_routes.py', {'h3_mobile_long_download','_long_zip'})]:
            tree=ast.parse((ROOT/'h3-mobile'/file).read_text())
            nodes=[]
            for n in tree.body:
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in names:
                    n.decorator_list=[]
                    n.body=[b for b in n.body if not isinstance(b,ast.ImportFrom)]
                    nodes.append(n)
            exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),file,'exec'),env)
        for func, kind, expected in [('h3_mobile_download_all','history',{'video/test/b.mp4','video/h3long/parts/p.mp4'}),('h3_mobile_long_download','main',{'video/test/b.mp4'}),('h3_mobile_long_download','parts',set())]:
            token=self.prepare(kind, 'p.mp4' if kind=='parts' else 'a.mp4', 'video/h3long/parts' if kind=='parts' else 'video/test')
            request=types.SimpleNamespace(query={'selection':token,'kind':kind})
            if not expected:
                with self.assertRaises(HTTPError): await env[func](request)
                continue
            response=await env[func](request)
            try:
                with zipfile.ZipFile(response.path) as archive: self.assertEqual(set(archive.namelist()),expected)
            finally: shutil.rmtree(response.path.parent)
        self.assertTrue(all(p.is_file() for p in (self.a,self.b,self.part)))

    async def test_same_filename_replacement_is_not_excluded(self):
        token=self.prepare()
        self.a.write_bytes(b'new video content')
        self.assertEqual(s.filter_selection([self.a,self.b],self.root,token,'main'),[self.a,self.b])

    async def test_scope_kind_expiry_and_legacy_requests(self):
        files=[self.a,self.b]
        token=self.prepare()
        self.assertEqual(s.filter_selection(files,self.root,token,'main'),[self.b])
        self.assertEqual(s.filter_selection(files,self.root,None,'main'),files)
        for bad,kind in [('missing','main'),(token,'parts'),('','main')]:
            with self.assertRaises(ValueError):s.filter_selection(files,self.root,bad,kind)
        s._selections[token]=(0,'main',frozenset())
        with self.assertRaises(ValueError):s.filter_selection(files,self.root,token,'main')

    async def test_invalid_paths_and_duplicate_basenames(self):
        for filename, folder in [('../a.mp4','video'),('a.mp4','../video'),('a.mp4','/video'),('a.mp4','input'),('a\\b.mp4','video')]:
            with self.assertRaises(ValueError):self.prepare(filename=filename,subfolder=folder)
        other=self.root/'video/other/a.mp4'
        self.assertEqual(s.filter_selection([self.a,other],self.root,self.prepare(),'main'),[other])

    async def test_prepare_route_handles_empty_selection_and_returns_supported_version(self):
        handlers={}
        routes=types.SimpleNamespace(post=lambda path:lambda fn:handlers.setdefault(path,fn))
        web=types.SimpleNamespace(HTTPBadRequest=HTTPError,HTTPNotFound=HTTPError,json_response=lambda data:data)
        parent=types.ModuleType('selection_test_package')
        lora=types.SimpleNamespace(_long_is_part=lambda p:p.parent.name=='parts')
        old_package=s.__package__
        with patch.dict(sys.modules,{'aiohttp':types.SimpleNamespace(web=web),'selection_test_package':parent,'selection_test_package.lora_routes':lora}):
            s.__package__='selection_test_package'
            try:
                s.register(routes,self.root)
                body={'version':1,'action':'mark','file':{'filename':'a.mp4','subfolder':'video/test'}}
                async def json():return body
                request=types.SimpleNamespace(json=json)
                mark=await handlers['/h3-mobile/api/download-selection'](request)
                body={'version':1,'kind':'main','unwanted':[mark['file']]}
                response=await handlers['/h3-mobile/api/download-selection'](request)
                self.assertEqual(response['version'],1)
                self.assertEqual(response['remaining'],1)
                stat=self.b.stat()
                body['unwanted'].append({'filename':'b.mp4','subfolder':'video/test','size':stat.st_size,'mtime_ns':str(stat.st_mtime_ns)})
                with self.assertRaisesRegex(HTTPError,'対象の動画がありません'):
                    await handlers['/h3-mobile/api/download-selection'](request)
            finally:s.__package__=old_package

if __name__=='__main__':unittest.main()
