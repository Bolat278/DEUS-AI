"""QR opt-in subscriptions and queued Telegram delivery for this DEUS station."""
import asyncio
from contextlib import contextmanager
import html
import io
import json
import logging
import os
import queue
import secrets
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import qrcode
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from backend.config import TELEGRAM_BOT_TOKEN

log = logging.getLogger(__name__)


def snapshot_jpeg(frame):
    if frame is None:
        return None
    import cv2
    height, width = frame.shape[:2]
    scale = min(1, 640 / max(height, width))
    small = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
    ok, encoded = cv2.imencode('.jpg', small, [cv2.IMWRITE_JPEG_QUALITY, 70])
    if ok and len(encoded) <= 200000:
        return encoded.tobytes()
    return None


class TelegramError(Exception):
    def __init__(self, code=0):
        self.code = code


class AlertService:
    def __init__(self, db_path, api=None):
        self.path = str(db_path)
        self.api = api or self.call_api
        self.control = secrets.token_urlsafe(32)
        self.stop_event = threading.Event()
        self.jobs = queue.Queue(maxsize=20)
        self.lock = threading.Lock()
        self.last_alert = 0
        self.last_severity = ''
        self.state = 'not_configured'
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS alert_settings (key TEXT PRIMARY KEY, value TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS alert_subscribers (chat_id TEXT PRIMARY KEY, name TEXT, active INTEGER, joined TEXT DEFAULT CURRENT_TIMESTAMP)')
            db.execute('CREATE TABLE IF NOT EXISTS alert_delivery (id INTEGER PRIMARY KEY, sent INTEGER, failed INTEGER, created TEXT DEFAULT CURRENT_TIMESTAMP)')
        if not self.get('station'):
            self.put('station', secrets.token_urlsafe(16))
            self.put('location', 'Точка наблюдения DEUS')

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def get(self, key, default=''):
        with self.db() as db:
            row = db.execute('SELECT value FROM alert_settings WHERE key=?', (key,)).fetchone()
        return row[0] if row else default

    def put(self, key, value):
        with self.db() as db:
            db.execute('INSERT OR REPLACE INTO alert_settings VALUES (?,?)', (key, str(value)))

    @property
    def token(self):
        return self.get('token') or TELEGRAM_BOT_TOKEN

    def call_api(self, method, data=None, token=None):
        token = token or self.token
        if not token:
            raise TelegramError()
        headers = {}
        if method == 'sendPhoto':
            boundary = secrets.token_hex(24)
            parts = []
            for key, value in data.items():
                if key == 'photo':
                    part = (f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="threat.jpg"\r\n'
                            'Content-Type: image/jpeg\r\n\r\n').encode() + value + b'\r\n'
                else:
                    part = f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
                parts.append(part)
            body = b''.join(parts) + f'--{boundary}--\r\n'.encode()
            headers['Content-Type'] = 'multipart/form-data; boundary=' + boundary
        else:
            body = urllib.parse.urlencode(data or {}).encode()
        req = urllib.request.Request(
            f'https://api.telegram.org/bot{token}/{method}',
            data=body, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=18) as response:
                result = json.load(response)
        except urllib.error.HTTPError as error:
            raise TelegramError(error.code) from None
        except Exception:
            # Do not log exceptions containing a URL with the bot token.
            raise TelegramError() from None
        if not result.get('ok'):
            raise TelegramError(result.get('error_code', 0))
        return result['result']

    def configure(self, token, location):
        if not 1 <= len(location.strip()) <= 100:
            raise ValueError('Укажите название точки (до 100 символов).')
        candidate = token.strip() or self.token
        identity = self.api('getMe', token=candidate)
        if not identity.get('is_bot') or not identity.get('username'):
            raise ValueError('Токен не принадлежит Telegram-боту.')
        webhook = self.api('getWebhookInfo', token=candidate)
        if webhook.get('url'):
            raise ValueError('Этот бот уже использует webhook. Создайте отдельного бота для DEUS.')
        if candidate != self.token:
            with self.db() as db:
                db.execute('UPDATE alert_subscribers SET active=0')
            self.put('offset', 0)
        self.put('token', candidate)
        self.put('username', identity['username'])
        self.put('location', location.strip())
        self.state = 'connecting'

    def status(self):
        with self.db() as db:
            count = db.execute('SELECT count(*) FROM alert_subscribers WHERE active=1').fetchone()[0]
            last = db.execute('SELECT sent,failed,created FROM alert_delivery ORDER BY id DESC LIMIT 1').fetchone()
        username = self.get('username')
        link = f'https://t.me/{username}?start=deus_{self.get("station")}' if username else ''
        return dict(configured=bool(username and self.token), state=self.state,
                    location=self.get('location'), subscribers=count, link=link,
                    control=self.control, last_delivery=dict(sent=last[0], failed=last[1], time=last[2]) if last else None)

    def send(self, chat_id, text):
        return self.api('sendMessage', {'chat_id': chat_id, 'text': text, 'parse_mode': 'HTML'})

    def handle_update(self, update):
        msg = update.get('message', {})
        chat = msg.get('chat', {})
        if chat.get('type') != 'private' or not chat.get('id'):
            return
        chat_id = str(chat['id'])
        parts = msg.get('text', '').strip().split(maxsplit=1)
        command = parts[0].split('@')[0] if parts else ''
        if command == '/stop':
            with self.db() as db:
                db.execute('UPDATE alert_subscribers SET active=0 WHERE chat_id=?', (chat_id,))
            self.send(chat_id, 'Оповещения DEUS отключены. Для подключения снова отсканируйте QR-код.')
        elif command == '/start':
            if len(parts) != 2 or not secrets.compare_digest(parts[1], 'deus_' + self.get('station')):
                self.send(chat_id, 'Для подключения отсканируйте QR-код нужной точки DEUS. Отключение: /stop')
                return
            name = str(chat.get('first_name', ''))[:100]
            with self.db() as db:
                db.execute('INSERT INTO alert_subscribers(chat_id,name,active) VALUES (?,?,1) ON CONFLICT(chat_id) DO UPDATE SET name=excluded.name,active=1', (chat_id, name))
            self.send(chat_id, '✅ Вы подписались на предупреждения DEUS: <b>' + html.escape(self.get('location')) + '</b>.\nПри обнаружении опасности здесь придёт сообщение. Отключить: /stop\nГеолокация и номер телефона не запрашиваются.')

    def enqueue(self, text, severity='MANUAL', photo=None):
        if not self.token or not self.get('username'):
            return False
        with self.lock:
            now = time.monotonic()
            if severity != 'MANUAL' and now-self.last_alert < 60:
                if severity != 'CRITICAL' or self.last_severity == 'CRITICAL':
                    return False
            try:
                self.jobs.put_nowait({'text': text, 'photo': photo} if photo else text[:4000])
            except queue.Full:
                return False
            if severity != 'MANUAL':
                self.last_alert, self.last_severity = now, severity
        return True

    def detection(self, detections, severity, frame=None):
        # Avoid disk reads on every video frame while an alert is cooling down.
        with self.lock:
            if time.monotonic()-self.last_alert < 60:
                if severity != 'CRITICAL' or self.last_severity == 'CRITICAL':
                    return False
        labels = ', '.join(sorted({str(d.get('label', '')) for d in detections}))[:300]
        text = ('🚨' if severity == 'CRITICAL' else '⚠️') + ' <b>DEUS: обнаружена возможная опасность</b>\n'
        text += '<b>Точка:</b> ' + html.escape(self.get('location')) + '\n'
        text += '<b>Обнаружено:</b> ' + html.escape(labels) + '\n'
        text += '<b>Уровень:</b> ' + html.escape(severity) + '\n'
        text += time.strftime('%d.%m.%Y %H:%M:%S') + '\nСоблюдайте осторожность и следуйте указаниям персонала.\nОтключить: /stop'
        return self.enqueue(text, severity, snapshot_jpeg(frame))

    def deliver(self, text):
        photo = None
        if isinstance(text, dict):
            photo, text = text['photo'], text['text']
        with self.db() as db:
            recipients = db.execute('SELECT chat_id FROM alert_subscribers WHERE active=1').fetchall()
        sent = failed = 0
        for (chat_id,) in recipients:
            if self.stop_event.is_set():
                break
            try:
                if photo:
                    self.api('sendPhoto', {'chat_id': chat_id, 'photo': photo,
                                          'caption': text, 'parse_mode': 'HTML'})
                else:
                    self.send(chat_id, text)
                sent += 1
            except TelegramError as error:
                failed += 1
                if error.code == 403:
                    with self.db() as db:
                        db.execute('UPDATE alert_subscribers SET active=0 WHERE chat_id=?', (chat_id,))
            self.stop_event.wait(.06)
        with self.db() as db:
            db.execute('INSERT INTO alert_delivery(sent,failed) VALUES (?,?)', (sent, failed))
        log.info('Telegram delivery: %s sent, %s failed', sent, failed)

    def delivery_loop(self):
        while not self.stop_event.is_set():
            try:
                text = self.jobs.get(timeout=1)
            except queue.Empty:
                continue
            try:
                self.deliver(text)
            except Exception:
                log.error('Telegram delivery worker failed; check local database availability')

    def run(self):
        threading.Thread(target=self.delivery_loop, daemon=True).start()
        while not self.stop_event.is_set():
            if not self.get('username') or not self.token:
                self.state = 'not_configured'
                self.stop_event.wait(2)
                continue
            try:
                polling_token = self.token
                updates = self.api('getUpdates', {'offset': self.get('offset', '0'), 'timeout': 10,
                                                 'allowed_updates': '["message"]'})
                if polling_token != self.token:
                    continue
                self.state = 'connected'
                for update in updates:
                    self.handle_update(update)
                    self.put('offset', int(update['update_id'])+1)
            except TelegramError as error:
                self.state = 'bot_in_use' if error.code == 409 else 'connection_error'
                self.stop_event.wait(5)
            except Exception:
                self.state = 'storage_error'
                self.stop_event.wait(5)


_service = None


def service():
    global _service
    if _service is None:
        # User-specific storage; never included in installer or served as static files.
        root = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'DEUS' / 'alerts'
        root.mkdir(parents=True, exist_ok=True)
        cloud_config = root / 'cloud.json'
        if cloud_config.exists():
            from backend.cloud_relay import CloudRelay
            _service = CloudRelay(root / 'subscriptions.sqlite3', json.loads(cloud_config.read_text(encoding='utf-8')))
        else:
            _service = AlertService(root / 'subscriptions.sqlite3')
    return _service


router = APIRouter()


def local_only(request):
    if request.client.host not in ('127.0.0.1', '::1', 'testclient'):
        raise HTTPException(403)
    if request.headers.get('host', '').split(':')[0] not in ('127.0.0.1', 'localhost', 'testserver'):
        raise HTTPException(403)
    origin = request.headers.get('origin')
    if origin and origin not in ('http://127.0.0.1:8000', 'http://localhost:8000'):
        raise HTTPException(403)
    if request.method == 'POST' and request.headers.get('x-deus-control') != service().control:
        raise HTTPException(403)


@router.get('/api/alerts/status')
def status(request: Request):
    local_only(request)
    return service().status()


@router.post('/api/alerts/settings')
async def settings(request: Request):
    local_only(request)
    body = await request.json()
    try:
        await asyncio.to_thread(service().configure, str(body.get('token', '')), str(body.get('location', '')))
    except TelegramError:
        raise HTTPException(400, 'Не удалось подключить бота. Проверьте токен и интернет.')
    except ValueError as error:
        raise HTTPException(400, str(error))
    return service().status()


@router.get('/api/alerts/qr.png')
def qr_image(request: Request):
    local_only(request)
    link = service().status()['link']
    if not link:
        raise HTTPException(409, 'Сначала подключите бота')
    buf = io.BytesIO()
    qrcode.make(link).save(buf, format='PNG')
    return Response(buf.getvalue(), media_type='image/png', headers={'Cache-Control': 'no-store'})


@router.post('/api/alerts/test')
def test_message(request: Request):
    local_only(request)
    current = service().status()
    if current['state'] != 'connected':
        raise HTTPException(503, current.get('connection_error') or 'Нет связи с Telegram.')
    if not current['subscribers']:
        raise HTTPException(409, 'Нет активных подписчиков. Откройте QR и нажмите Старт.')
    if not service().enqueue('🔔 <b>ТЕСТ DEUS</b>\nПроверка связи. Опасности нет.\nОтключить: /stop'):
        raise HTTPException(409, 'Подключите бота или дождитесь освобождения очереди')
    return {'queued': True}
