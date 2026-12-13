"""Short-lived ZIP exclusion manifests. Never rename or delete source files."""
from pathlib import PurePosixPath
import time
import uuid

TTL = 3600
MAX_SELECTIONS = 128
_selections = {}


def relative_file(item):
    if not isinstance(item, dict) or item.get('type', 'output') != 'output':
        raise ValueError('output動画だけ指定できます。')
    name, folder = item.get('filename'), item.get('subfolder', '')
    if not isinstance(name, str) or not name or not isinstance(folder, str):
        raise ValueError('動画の指定が不正です。')
    if '/' in name or '\\' in name or '\\' in folder:
        raise ValueError('動画のパスが不正です。')
    raw = folder + '/' + name if folder else name
    p = PurePosixPath(raw)
    if p.is_absolute() or '..' in p.parts or '\x00' in raw or not p.parts or p.parts[0] != 'video':
        raise ValueError('videoフォルダ内の動画だけ指定できます。')
    return str(p)


def prepare_selection(body):
    if not isinstance(body, dict) or body.get('version') != 1:
        raise ValueError('選別ダウンロードの形式が不正です。')
    kind, items = body.get('kind'), body.get('unwanted')
    if kind not in ('history', 'main', 'parts') or not isinstance(items, list) or len(items) > 10000:
        raise ValueError('不要動画の指定が不正です。')
    excluded = {}
    for item in items:
        path = relative_file(item)
        size, stamp = item.get('size'), item.get('mtime_ns')
        if not isinstance(size, int) or size < 0 or not isinstance(stamp, str) or not stamp.isdigit():
            raise ValueError('動画の更新情報が不正です。')
        excluded[path] = (size, stamp)
    now = time.monotonic()
    for key in list(_selections):
        if _selections[key][0] <= now:
            del _selections[key]
    if len(_selections) >= MAX_SELECTIONS:
        raise ValueError('ダウンロードの準備が混み合っています。')
    token = uuid.uuid4().hex
    _selections[token] = (now + TTL, kind, excluded)
    return {'version': 1, 'selection': token, 'excluded': len(excluded)}


def filter_selection(files, output_dir, token, kind):
    if token is None:
        return files
    selection = _selections.get(token)
    if not selection or selection[0] <= time.monotonic() or selection[1] != kind:
        raise ValueError('選別ダウンロードの準備が無効か期限切れです。もう一度ダウンロードを押してください。')
    excluded = selection[2]
    def keep(path):
        signature = excluded.get(path.relative_to(output_dir).as_posix())
        if signature is None:
            return True
        stat = path.stat()
        return signature != (stat.st_size, str(stat.st_mtime_ns))
    return [p for p in files if keep(p)]


def register(routes, output_dir):
    from aiohttp import web

    @routes.post('/h3-mobile/api/download-selection')
    async def prepare(request):
        try:
            body = await request.json()
            if isinstance(body, dict) and body.get('action') == 'mark' and body.get('version') == 1:
                item = body.get('file')
                relative = relative_file(item)
                path = output_dir / relative
                if not path.resolve().is_relative_to(output_dir.resolve()) or not path.is_file():
                    raise ValueError('動画が見つかりません。')
                stat = path.stat()
                return web.json_response({'version': 1, 'file': {
                    'filename': item['filename'], 'subfolder': item.get('subfolder', ''), 'type': 'output',
                    'size': stat.st_size, 'mtime_ns': str(stat.st_mtime_ns)}})
            result = prepare_selection(body)
        except (ValueError, TypeError):
            raise web.HTTPBadRequest(text='不要動画の指定を確認してください。')
        from .lora_routes import _long_is_part
        kind = _selections[result['selection']][1]
        files = [p for p in (output_dir / 'video').rglob('*')
                 if p.is_file() and p.suffix.lower() in {'.mp4', '.webm', '.mov', '.mkv', '.gif'}]
        if kind != 'history':
            files = [p for p in files if _long_is_part(p) == (kind == 'parts')]
        remaining = filter_selection(files, output_dir, result['selection'], kind)
        excluded = _selections[result['selection']][2]
        result['stale'] = [p.relative_to(output_dir).as_posix() for p in remaining
                           if p.relative_to(output_dir).as_posix() in excluded]
        if not remaining:
            del _selections[result['selection']]
            raise web.HTTPNotFound(text='ダウンロード対象の動画がありません（不要の印を確認してください）。')
        result['remaining'] = len(remaining)
        return web.json_response(result)
