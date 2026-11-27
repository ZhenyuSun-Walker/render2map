import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from review_server import ReviewStore, ReviewError, CHECKS, make_handler


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root/'source.png').write_bytes(b'source fixture')
        (self.root/'result.png').write_bytes(b'result fixture')
        (self.root/'index.html').write_text('review fixture')
        (self.root/'record.json').write_text('{}')
        self.row = {'group': 'test', 'scene': 'one',
                    'source_href': 'source.png', 'output_href': 'result.png', 'record_href': 'record.json',
                    'input_sha256': hashlib.sha256(b'source fixture').hexdigest(),
                    'output_sha256': hashlib.sha256(b'result fixture').hexdigest()}
        (self.root/'review-records.json').write_text(json.dumps([self.row]))
        self.store = ReviewStore(self.root)
        self.payload = {k: self.row[k] for k in ('group', 'scene', 'input_sha256', 'output_sha256')}
        self.payload.update(decision='pass', checks={k: 'pass' for k in CHECKS}, notes='Looks correct')

    def test_persist_restart_and_revise_without_promoting_artifact(self):
        saved = self.store.save(self.payload)
        self.assertEqual(saved['status'], 'passed')
        restored = ReviewStore(self.root).snapshot()['scenes'][0]
        self.assertEqual(restored['notes'], 'Looks correct')
        self.payload.update(decision='fail', notes='Wrong door')
        self.payload['checks']['openings_connectivity'] = 'fail'
        self.store.save(self.payload)
        result = json.loads((self.root/'user-reviews.json').read_text())
        self.assertEqual(result['revision'], 2)
        self.assertEqual(result['scenes'][0]['status'], 'needs_changes')
        self.assertEqual((self.root/'record.json').read_text(), '{}')

    def test_reject_stale_version_or_changed_file(self):
        bad = {**self.payload, 'output_sha256': 'stale'}
        with self.assertRaises(ReviewError) as caught: self.store.save(bad)
        self.assertEqual(caught.exception.status, 409)
        (self.root/'result.png').write_bytes(b'new version')
        with self.assertRaises(ReviewError): self.store.save(self.payload)
        self.assertEqual(self.store.snapshot()['revision'], 0)

    def test_partial_and_uncertain_are_not_approved(self):
        self.payload['checks']['geometry'] = 'uncertain'
        with self.assertRaises(ReviewError): self.store.save(self.payload)
        self.payload['decision'] = 'save'
        self.assertEqual(self.store.save(self.payload)['status'], 'incomplete')
        self.payload['decision'] = 'uncertain'
        self.assertEqual(self.store.save(self.payload)['status'], 'uncertain')

    def test_http_receipt_token_and_restart_read(self):
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.store))
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        url = f'http://127.0.0.1:{server.server_port}/api/reviews'
        session = json.loads(opener.open(url).read())
        body = json.dumps(self.payload).encode()
        request = urllib.request.Request(url, body, {'Content-Type': 'application/json'})
        with self.assertRaises(urllib.error.HTTPError) as e: opener.open(request)
        self.assertEqual(e.exception.code, 403)
        request.add_header('X-Review-Token', session['csrf_token'])
        result = json.loads(opener.open(request).read())
        self.assertTrue(result['saved'])
        self.assertEqual(result['review']['revision'], 1)
        self.assertEqual(json.loads(opener.open(url).read())['scenes'][0]['status'], 'passed')
        request.add_header('Origin', 'https://unrelated.example')
        with self.assertRaises(urllib.error.HTTPError) as e: opener.open(request)
        self.assertEqual(e.exception.code, 403)


if __name__ == '__main__': unittest.main()
