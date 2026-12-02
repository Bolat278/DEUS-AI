"""Read credentials without echo and configure Telegram using its official API."""
import getpass
import json
import urllib.request
import urllib.parse
import sys

config = json.loads(getpass.getpass('Connection JSON (hidden): '))
token = config['token']
def api(method, data=None):
    req = urllib.request.Request('https://api.telegram.org/bot' + token + '/' + method,
        data=urllib.parse.urlencode(data or {}).encode())
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            result = json.load(response)
    except Exception:
        print('Telegram request failed; credentials were not printed.')
        sys.exit(1)
    if not result.get('ok'):
        print('Telegram rejected request.')
        sys.exit(1)
    return result['result']
identity = api('getMe')
info = api('getWebhookInfo')
print(json.dumps({'username': identity['username'], 'webhook_already_set': bool(info.get('url'))}))
if config.get('url'):
    api('setWebhook', {'url': config['url'] + '/api/telegram/webhook',
                      'secret_token': config['webhook_secret'], 'allowed_updates':'["message"]'})
    readback = api('getWebhookInfo')
    print(json.dumps({'webhook_verified': readback.get('url') == config['url'] + '/api/telegram/webhook'}))
