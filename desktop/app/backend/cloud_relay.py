"""Authenticated desktop event relay; no Telegram bot token is kept here."""
import json
import base64
import time
import urllib.request
import urllib.error
import uuid
from backend.alerts import AlertService, snapshot_jpeg


class CloudRelay(AlertService):
    def __init__(self, db_path, config):
        super().__init__(db_path)
        self.url = config['url'].rstrip('/')
        self.key = config['key']
        if not self.url.startswith('https://'):
            raise ValueError('Cloud relay requires HTTPS')
        self.cached = {'subscribers': None, 'delivery': []}
        self.connection_error = ''
        self.location = 'Точка наблюдения DEUS'
        self.state = 'connecting'
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS relay_outbox (id TEXT PRIMARY KEY, payload TEXT, created REAL)')

    def request(self, path, payload):
        req = urllib.request.Request(self.url + path, data=json.dumps(payload).encode(),
             headers={'Content-Type': 'application/json', 'Authorization': 'Bearer ' + self.key,
                      'User-Agent': 'DEUS/2.0.7', 'Accept': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as response:
            result = json.load(response)
        if not isinstance(result, dict) or result.get('ok') is not True:
            raise ValueError('Cloud rejected request')
        return result

    def configure(self, token, location):
        raise ValueError('Облачный бот уже подключён. Его токен хранится на сервере.')

    def status(self):
        delivery = self.cached.get('delivery', [])
        sent = sum(x['n'] for x in delivery if x['status'] == 'sent')
        failed = sum(x['n'] for x in delivery if x['status'] in ('blocked', 'failed'))
        return dict(configured=True, state=self.state, location=self.location,
                    subscribers=self.cached.get('subscribers') if self.state == 'connected' else None,
                    connection_error=self.connection_error, control=self.control,
                    link='https://t.me/DEUStech_bot?start=deus_station', cloud_url=self.url,
                    last_delivery=dict(sent=sent, failed=failed, time='Облачная статистика'))

    def enqueue(self, text, severity='MANUAL', photo=None):
        with self.lock:
            now = time.monotonic()
            if severity != 'MANUAL' and now-self.last_alert < 60:
                if severity != 'CRITICAL' or self.last_severity == 'CRITICAL':
                    return False
            event_id = uuid.uuid4().hex
            payload = dict(id=event_id, severity=severity, labels=text[:400],
                           observed_at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                           test=severity == 'MANUAL' and 'ТЕСТ' in text)
            if photo:
                payload['photo'] = base64.b64encode(photo).decode('ascii')
            with self.db() as db:
                db.execute('INSERT INTO relay_outbox VALUES (?,?,?)', (event_id, json.dumps(payload), time.time()))
            if severity != 'MANUAL':
                self.last_alert, self.last_severity = now, severity
        return True

    def detection(self, detections, severity, frame=None):
        with self.lock:
            if time.monotonic() - self.last_alert < 60:
                if severity != 'CRITICAL' or self.last_severity == 'CRITICAL':
                    return False
        labels = ', '.join(sorted({str(d.get('label', '')) for d in detections}))
        return self.enqueue(labels, severity, snapshot_jpeg(frame))

    def run(self):
        next_heartbeat = 0
        while not self.stop_event.is_set():
            try:
                if time.monotonic() >= next_heartbeat:
                    self.cached = self.request('/api/heartbeat', {})
                    self.state = 'connected'
                    self.connection_error = ''
                    next_heartbeat = time.monotonic() + 5
                with self.db() as db:
                    # Do not deliver stale danger reports after an extended outage.
                    db.execute('DELETE FROM relay_outbox WHERE created<?', (time.time()-180,))
                    pending = db.execute('SELECT id,payload FROM relay_outbox ORDER BY created LIMIT 10').fetchall()
                for event_id, payload in pending:
                    result = self.request('/api/events', json.loads(payload))
                    if result.get('ok'):
                        with self.db() as db:
                            db.execute('DELETE FROM relay_outbox WHERE id=?', (event_id,))
            except Exception as error:
                self.state = 'connection_error'
                self.connection_error = (
                    f'Сервер DEUS вернул HTTP {error.code}'
                    if isinstance(error, urllib.error.HTTPError)
                    else 'Нет соединения с сервером DEUS. Проверьте интернет.'
                )
                next_heartbeat = 0
                self.stop_event.wait(5)
            self.stop_event.wait(1)
