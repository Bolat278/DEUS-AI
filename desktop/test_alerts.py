"""Offline integration checks; Telegram is always replaced by a fake transport."""
import ast
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch
import io
import json

sys.path.insert(0, str(pathlib.Path(__file__).parent / 'app'))
from backend import alerts
from fastapi import FastAPI
from fastapi.testclient import TestClient


class AlertsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.calls = []
        def api(method, data=None, token=None):
            self.calls.append((method, data))
            if method == 'getMe':
                return {'is_bot': True, 'username': 'DEUS_Test_bot'}
            if method == 'getWebhookInfo':
                return {'url': ''}
            return {'message_id': 1}
        self.api = api
        self.s = alerts.AlertService(pathlib.Path(self.temp.name) / 'test.sqlite3', api)
        self.s.configure('test-token', 'Вход <A>')
        self.old_service = alerts._service
        alerts._service = self.s

    def tearDown(self):
        alerts._service = self.old_service
        self.temp.cleanup()

    def message(self, chat, text, kind='private'):
        return {'message': {'chat': {'id': chat, 'type': kind, 'first_name': 'Visitor'}, 'text': text}}

    def subscribe(self, chat):
        self.s.handle_update(self.message(chat, '/start deus_' + self.s.get('station')))

    def test_qr_opt_in_fanout_and_stop(self):
        self.s.handle_update(self.message(1, '/start wrong_station'))
        self.s.handle_update(self.message(2, '/start deus_' + self.s.get('station'), 'group'))
        self.assertEqual(self.s.status()['subscribers'], 0)
        self.subscribe(10)
        self.subscribe(20)
        self.subscribe(10)
        self.assertEqual(self.s.status()['subscribers'], 2)
        self.assertTrue(self.s.detection([{'label': '<Knife>'}], 'CRITICAL'))
        text = self.s.jobs.get_nowait()
        self.assertIn('&lt;Knife&gt;', text)
        self.calls.clear()
        self.s.deliver(text)
        self.assertEqual({call[1]['chat_id'] for call in self.calls}, {'10', '20'})
        self.assertEqual(self.s.status()['last_delivery']['sent'], 2)
        self.s.handle_update(self.message(10, '/stop'))
        self.assertEqual(self.s.status()['subscribers'], 1)

    def test_cooldown_escalation_and_persistence(self):
        self.subscribe(10)
        self.assertTrue(self.s.detection([], 'WARNING'))
        self.assertFalse(self.s.detection([], 'WARNING'))
        self.assertTrue(self.s.detection([], 'CRITICAL'))
        self.assertFalse(self.s.detection([], 'CRITICAL'))
        reopened = alerts.AlertService(self.s.path, self.api)
        self.assertEqual(reopened.status()['subscribers'], 1)
        self.assertEqual(reopened.status()['link'], self.s.status()['link'])

    def test_failure_counts_and_blocked_subscribers(self):
        self.subscribe(10)
        self.subscribe(20)
        def api(method, data=None, token=None):
            if data['chat_id'] == '10':
                raise alerts.TelegramError(403)
            raise alerts.TelegramError(429)
        self.s.api = api
        self.s.deliver('test')
        self.assertEqual(self.s.status()['last_delivery']['sent'], 0)
        self.assertEqual(self.s.status()['last_delivery']['failed'], 2)
        self.assertEqual(self.s.status()['subscribers'], 1)

    def test_http_qr_settings_and_access(self):
        app = FastAPI()
        app.include_router(alerts.router)
        client = TestClient(app)
        state = client.get('/api/alerts/status')
        self.assertEqual(state.status_code, 200)
        self.assertNotIn('test-token', state.text)
        self.assertIn('https://t.me/DEUS_Test_bot?start=deus_', state.json()['link'])
        self.assertEqual(client.get('/api/alerts/status', headers={'Origin':'https://evil.example'}).status_code, 403)
        self.assertEqual(client.post('/api/alerts/test').status_code, 403)
        headers = {'X-DEUS-Control': self.s.control}
        self.assertEqual(client.post('/api/alerts/test', json={}, headers=headers).status_code, 503)
        self.s.state = 'connected'
        self.assertEqual(client.post('/api/alerts/test', json={}, headers=headers).status_code, 409)
        self.subscribe(10)
        self.assertEqual(client.post('/api/alerts/test', json={}, headers=headers).status_code, 200)
        qr = client.get('/api/alerts/qr.png')
        self.assertTrue(qr.content.startswith(b'\x89PNG'))
        self.assertEqual(client.post('/api/alerts/settings', headers=headers, json={'token':'','location':'New point'}).status_code, 200)
        self.assertEqual(self.s.get('location'), 'New point')

    def test_all_packaged_python_parses(self):
        for path in (pathlib.Path(__file__).parent / 'app').rglob('*.py'):
            ast.parse(path.read_text(encoding='utf-8'), filename=str(path))

    def test_poller_persists_offset_and_subscribes(self):
        update = self.message(40, '/start deus_' + self.s.get('station'))
        update['update_id'] = 99
        def api(method, data=None, token=None):
            if method == 'getUpdates':
                self.s.stop_event.set()
                return [update]
            return {'message_id': 1}
        self.s.api = api
        self.s.run()
        self.assertEqual(self.s.get('offset'), '100')
        self.assertEqual(self.s.status()['subscribers'], 1)

    def test_routes_in_real_application(self):
        from backend.main import app
        client = TestClient(app)
        self.assertEqual(client.get('/api/alerts/status').status_code, 200)
        page = client.get('/alerts.html')
        self.assertEqual(page.status_code, 200)
        self.assertIn('QR', page.text)

    def test_cloud_relay_persists_events_and_authenticates(self):
        from backend.cloud_relay import CloudRelay
        relay = CloudRelay(pathlib.Path(self.temp.name) / 'relay.sqlite3', {'url':'https://deus.example','key':'test-key'})
        self.assertTrue(relay.detection([{'label':'Person'}], 'WARNING'))
        self.assertFalse(relay.detection([{'label':'Person'}], 'WARNING'))
        with relay.db() as db:
            row = db.execute('SELECT id,payload FROM relay_outbox').fetchone()
        self.assertIsNotNone(row)
        sent = []
        def fake(path, payload):
            sent.append((path,payload))
            if path == '/api/heartbeat':
                relay.stop_event.set()
                return {'ok':True,'subscribers':2,'delivery':[]}
            return {'ok':True}
        relay.request = fake
        relay.run()
        self.assertEqual(sent[1][1]['id'], row[0])
        self.assertEqual(relay.status()['subscribers'], 2)
        with relay.db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM relay_outbox').fetchone()[0],0)

    def test_cloud_transport_and_unknown_subscriber_count(self):
        from backend.cloud_relay import CloudRelay
        relay = CloudRelay(pathlib.Path(self.temp.name) / 'transport.sqlite3',
                           {'url': 'https://deus.example', 'key': 'test-key'})
        self.assertIsNone(relay.status()['subscribers'])

        reply = {'ok': True, 'subscribers': 2, 'delivery': []}
        with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(reply).encode())) as transport:
            self.assertEqual(relay.request('/api/heartbeat', {}), reply)
            request = transport.call_args.args[0]
            self.assertEqual(request.get_header('User-agent'), 'DEUS/2.0.7')
            self.assertEqual(request.get_header('Authorization'), 'Bearer test-key')
        relay.cached = reply
        relay.state = 'connected'
        self.assertEqual(relay.status()['subscribers'], 2)
        relay.state = 'connection_error'
        self.assertIsNone(relay.status()['subscribers'])


    def test_detection_snapshot_local_and_cloud(self):
        import numpy as np
        import base64
        from backend.cloud_relay import CloudRelay
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        self.subscribe(10)
        self.assertTrue(self.s.detection([{'label': 'Person'}], 'WARNING', frame=frame))
        job = self.s.jobs.get_nowait()
        self.assertTrue(job['photo'].startswith(b'\xff\xd8\xff'))
        self.s.deliver(job)
        self.assertEqual(self.calls[-1][0], 'sendPhoto')
        self.assertEqual(self.calls[-1][1]['photo'], job['photo'])
        self.assertFalse(self.s.detection([], 'WARNING', frame=frame))
        relay = CloudRelay(pathlib.Path(self.temp.name) / 'photo.sqlite3',
                           {'url': 'https://deus.example', 'key': 'test-key'})
        self.assertTrue(relay.detection([{'label': 'Person'}], 'WARNING', frame=frame))
        with relay.db() as db:
            payload = json.loads(db.execute('SELECT payload FROM relay_outbox').fetchone()[0])
        self.assertEqual(base64.b64decode(payload['photo']), job['photo'])
    def test_manual_broadcast_reports_connection_and_subscribers(self):
        from backend.main import app
        client = TestClient(app)
        headers = {'X-DEUS-Control': self.s.control}
        url = '/api/telegram/broadcast'
        self.assertEqual(client.post(url, json={'message': 'test'}, headers=headers).status_code, 503)
        self.s.state = 'connected'
        self.assertEqual(client.post(url, json={'message': 'test'}, headers=headers).status_code, 409)
        self.subscribe(10)
        for _ in range(2):
            self.assertTrue(client.post(url, json={'message': 'test'}, headers=headers).json()['queued'])
        self.assertEqual(self.s.jobs.qsize(), 2)


if __name__ == '__main__':
    unittest.main(verbosity=2)
