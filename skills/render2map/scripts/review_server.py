#!/usr/bin/env python3
"""Local review UI with durable, image-version-bound feedback; stdlib only."""
import argparse
from datetime import datetime, timezone
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import sqlite3
import threading
from urllib.parse import unquote, urljoin, urlsplit

CHECKS = ('room_labels', 'geometry', 'openings_connectivity',
          'fixtures_furniture', 'dimensions', 'style')
VALUES = ('pending', 'pass', 'fail', 'uncertain')


class ReviewError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class ReviewStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.rows = json.loads((self.root/'review-records.json').read_text())
        self.items = {(r['group'], r['scene']): r for r in self.rows}
        if len(self.items) != len(self.rows):
            raise ValueError('Duplicate scene ids in review manifest')
        self.db = self.root/'user-reviews.sqlite3'
        self.lock = threading.RLock()
        with sqlite3.connect(self.db) as c:
            c.execute('CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, payload TEXT NOT NULL)')

    def snapshot(self, persist=False):
        with self.lock, sqlite3.connect(self.db) as c:
            events = c.execute('SELECT id,payload FROM events ORDER BY id').fetchall()
            latest = {}
            for revision, payload in events:
                v = json.loads(payload)
                v['revision'] = revision
                latest[(v['group'], v['scene'], v['output_sha256'])] = v
            rows = []
            for r in self.rows:
                k = (r['group'], r['scene'], r['output_sha256'])
                rows.append(latest.get(k, {
                    'group': r['group'], 'scene': r['scene'],
                    'input_sha256': r['input_sha256'], 'output_sha256': r['output_sha256'],
                    'status': 'pending', 'checks': {k: 'pending' for k in CHECKS},
                    'notes': '', 'revision': 0}))
            result = {'schema_version': 1, 'revision': events[-1][0] if events else 0,
                      'scenes': rows}
            if persist:
                tmp = self.root/'user-reviews.json.tmp'
                with tmp.open('w') as f:
                    json.dump(result, f, ensure_ascii=False, indent=2)
                    f.write('\n'); f.flush(); os.fsync(f.fileno())
                tmp.replace(self.root/'user-reviews.json')
            return result

    def save(self, data):
        if not isinstance(data, dict):
            raise ReviewError(400, 'Expected a review object')
        group, scene = data.get('group'), data.get('scene')
        if not isinstance(group, str) or not isinstance(scene, str):
            raise ReviewError(400, 'Invalid scene identity')
        r = self.items.get((group, scene))
        if r is None:
            raise ReviewError(404, 'Scene is not in this review batch')
        for k in ('input_sha256', 'output_sha256'):
            if data.get(k) != r[k]:
                raise ReviewError(409, '图片版本已变化，请刷新后核验')
        checks, notes = data.get('checks'), data.get('notes', '')
        if not isinstance(checks, dict) or set(checks) != set(CHECKS):
            raise ReviewError(400, 'Expected every review check')
        if any(v not in VALUES for v in checks.values()):
            raise ReviewError(400, 'Invalid check value')
        if not isinstance(notes, str) or len(notes) > 10000:
            raise ReviewError(400, 'Notes must be text up to 10000 characters')
        decision = data.get('decision', 'save')
        if decision not in ('pass', 'fail', 'uncertain', 'save'):
            raise ReviewError(400, 'Invalid decision')
        if decision == 'pass' and not all(v == 'pass' for v in checks.values()):
            raise ReviewError(400, 'Whole-scene approval requires all checks to pass')
        values = list(checks.values())
        status = ('needs_changes' if decision == 'fail' or 'fail' in values else
                  'uncertain' if decision == 'uncertain' else
                  'passed' if all(v == 'pass' for v in values) else
                  'pending' if all(v == 'pending' for v in values) and not notes else 'incomplete')
        with self.lock:
            # Never attach approval to a file that changed since the review page was built.
            for link, expected in (('source_href', r['input_sha256']), ('output_href', r['output_sha256'])):
                p = (self.root/r[link]).resolve()
                h = hashlib.sha256()
                with p.open('rb') as f:
                    for chunk in iter(lambda: f.read(1024*1024), b''): h.update(chunk)
                if h.hexdigest() != expected:
                    raise ReviewError(409, '图片内容已变化，请更新核验页后重试')
            record = {'group': group, 'scene': scene,
                      'input_sha256': r['input_sha256'], 'output_sha256': r['output_sha256'],
                      'status': status, 'decision': decision, 'checks': checks, 'notes': notes,
                      'reviewer': 'user', 'submitted_at': datetime.now(timezone.utc).isoformat()}
            with sqlite3.connect(self.db) as c:
                cur = c.execute('INSERT INTO events(payload) VALUES (?)',
                                (json.dumps(record, ensure_ascii=False),))
                revision = cur.lastrowid
            self.snapshot(persist=True)
            return {**record, 'revision': revision}


def make_handler(store, mount='/'):
    mount = '/' + mount.strip('/') if mount.strip('/') else ''
    index_url = mount + '/index.html'
    originals = {urljoin(index_url, r[k]): (store.root/r[k]).resolve()
                 for r in store.rows for k in ('source_href', 'output_href', 'record_href')}
    token = secrets.token_urlsafe(32)

    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(store.root), **kwargs)

        def end_headers(self):
            self.send_header('Cache-Control', 'no-store')
            super().end_headers()

        def reply(self, status, payload):
            body = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers(); self.wfile.write(body)

        def resolve_file(self):
            path = unquote(urlsplit(self.path).path)
            if path in originals: return originals[path]
            if mount and path != mount and not path.startswith(mount+'/'): return None
            rel = path[len(mount):].lstrip('/')
            p = (store.root/rel).resolve()
            if p != store.root and store.root not in p.parents: return None
            if p.name in ('user-reviews.sqlite3', 'user-reviews.sqlite3-journal') or p.name.endswith('.tmp'): return None
            return p

        def translate_path(self, path):
            return str(self.resolve_file())

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/api/reviews':
                self.reply(200, {**store.snapshot(), 'csrf_token': token}); return
            if path == '/':
                self.send_response(302); self.send_header('Location', index_url); self.end_headers(); return
            if self.resolve_file() is None: self.send_error(404); return
            super().do_GET()

        def do_HEAD(self):
            if self.resolve_file() is None: self.send_error(404); return
            super().do_HEAD()

        def do_POST(self):
            if urlsplit(self.path).path != '/api/reviews': self.reply(404, {'error': 'Not found'}); return
            if self.headers.get('X-Review-Token') != token:
                self.reply(403, {'error': '请刷新核验页后重试'}); return
            origin = self.headers.get('Origin')
            if origin and (urlsplit(origin).netloc != self.headers.get('Host') or urlsplit(origin).scheme not in ('http', 'https')):
                self.reply(403, {'error': 'Cross-origin submission rejected'}); return
            try:
                if self.headers.get_content_type() != 'application/json':
                    raise ReviewError(415, 'Expected application/json')
                length = int(self.headers.get('Content-Length', '0'))
                if length < 1 or length > 65536: raise ReviewError(413, 'Invalid request size')
                data = json.loads(self.rfile.read(length))
                record = store.save(data)
                self.reply(200, {'saved': True, 'review': record})
            except ReviewError as e: self.reply(e.status, {'error': e.message})
            except (ValueError, TypeError, UnicodeError): self.reply(400, {'error': 'Invalid JSON request'})
            except (OSError, sqlite3.Error): self.reply(500, {'error': '保存失败，请重试；不要关闭尚未提交的意见'})

        def list_directory(self, path): self.send_error(404); return None
        def log_message(self, *args): pass
    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', required=True, help='Review folder containing review-records.json and index.html')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--mount', default='/')
    p.add_argument('--status', action='store_true', help='Print feedback for the agent without starting a server')
    args = p.parse_args(); store = ReviewStore(args.root)
    if args.status:
        print(json.dumps(store.snapshot(), ensure_ascii=False, indent=2)); return
    store.snapshot(persist=True)
    server = ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(store, args.mount))
    print(f'Review service: http://127.0.0.1:{args.port}/', flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()


if __name__ == '__main__': main()
