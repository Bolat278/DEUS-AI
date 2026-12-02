import urllib.request
import urllib.parse
import json
import logging
from datetime import datetime
from backend.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, CAMERA_LOCATION_NAME, CAMERA_ID

# Setup logging
logger = logging.getLogger(__name__)

class TelegramNotifier:
    def __init__(self):
        self.bot_token = TELEGRAM_BOT_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID
        
    def send_detection_alert(self, user_info, distance, detection_type, severity):
        """
        Send alert when user is within 500m of camera and detection occurs.
        """
        try:
            warning_emoji = "⚠️" if severity == "WARNING" else "🚨"
            
            message = f"""
{warning_emoji} <b>DEUS SECURITY ALERT</b> {warning_emoji}

<b>📍 Location:</b> {CAMERA_LOCATION_NAME}
<b>🎥 Camera:</b> {CAMERA_ID}
<b>⏰ Time:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

<b>👤 User:</b> {user_info.get('user_name', 'Unknown')}
<b>📱 Phone:</b> {user_info.get('user_phone', 'Not provided')}
<b>📍 Distance:</b> {distance}m from camera
<b>🎯 Detection:</b> {detection_type}
<b>⚡ Severity:</b> {severity}

<b>🔔 Status:</b> {'User within 500m radius!' if distance <= 500 else 'User detected nearby'}

<i>This is an automated security notification from DEUS System.</i>
"""
            
            self._send_message(user_info.get('ip_address', self.chat_id), message)
            
        except Exception as e:
            logger.error(f"Error sending detection alert: {e}")
    
    def send_proximity_alert(self, user_info, distance):
        """
        Send alert when user enters 500m radius.
        """
        try:
            message = f"""
🚨 <b>DEUS PROXIMITY ALERT - 500m ZONE</b> 🚨

<b>📍 Location:</b> {CAMERA_LOCATION_NAME}
<b>⏰ Time:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

<b>👤 User:</b> {user_info.get('user_name', 'Unknown')}
<b>📱 Phone:</b> {user_info.get('user_phone', 'Not provided')}
<b>📍 Distance:</b> {distance}m from camera

<b>⚠️ ACTION REQUIRED:</b>
User has entered the 500-meter security perimeter.

<i>DEUS Intelligent Monitoring System</i>
"""
            
            self._send_message(self.chat_id, message)
            
        except Exception as e:
            logger.error(f"Error sending proximity alert: {e}")
    
    def send_direct_alert(self, message):
        """Send a direct alert to the configured chat ID."""
        try:
            self._send_message(self.chat_id, message)
            return True
        except Exception as e:
            logger.error(f"Error sending direct alert: {e}")
            return False
    
    def _send_message(self, chat_id, message):
        """Send HTML message to Telegram."""
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        data = urllib.parse.urlencode({
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML"
        }).encode("utf-8")
        
        try:
            req = urllib.request.Request(url, data=data, method="POST")
            with urllib.request.urlopen(req, timeout=10) as response:
                response_data = json.loads(response.read().decode("utf-8"))
                if response_data.get("ok"):
                    logger.debug(f"Telegram message sent successfully to {chat_id}")
                else:
                    logger.error(f"Telegram send failed: {response_data.get('description')}")
        except Exception as e:
            logger.error(f"Error sending Telegram message: {e}")