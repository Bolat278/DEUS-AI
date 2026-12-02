import os
import time
import qrcode
import logging
from datetime import datetime
from backend.config import SNAPSHOTS_DIR
from backend.database import get_db_connection

# Setup logging
logger = logging.getLogger(__name__)

class QRCodeSystem:
    def __init__(self):
        self.qr_codes_dir = os.path.join(SNAPSHOTS_DIR, "qr_codes")
        os.makedirs(self.qr_codes_dir, exist_ok=True)
        
    def generate_qr_code(self, user_name, user_phone):
        """Generate a unique QR code for user registration."""
        import sqlite3
        import uuid
        
        # Generate unique QR ID
        qr_id = str(uuid.uuid4())[:8].upper()
        full_qr_data = f"DEUS-REG-{qr_id}"
        
        # Create QR code with registration URL or data
        qr_data = f"DEUS-REG-{qr_id}"
        
        # Generate QR code image
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,
            box_size=10,
            border=4,
        )
        qr.add_data(qr_data)
        qr.make(fit=True)
        
        # Create QR code image with DEUS branding
        img = qr.make_image(fill_color="black", back_color="white")
        
        # Save QR code
        qr_filename = f"qr_DEUS-REG-{qr_id}.png"
        qr_path = os.path.join(self.qr_codes_dir, qr_filename)
        img.save(qr_path)
        
        # Save to database
        self._save_qr_to_database(qr_id, user_name, user_phone)
        
        return {
            "qr_id": qr_id,
            "qr_data": qr_data,
            "qr_path": f"/snapshots/qr_codes/{qr_filename}",
            "full_path": qr_path
        }
    
    def _save_qr_to_database(self, qr_id, user_name, user_phone):
        """Save QR code registration to database."""
        try:
            import sqlite3
            from backend.config import DATABASE_PATH
            
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            
            registration_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            
            cursor.execute('''
                INSERT OR REPLACE INTO user_registrations 
                (qr_id, user_name, user_phone, registration_time, is_active)
                VALUES (?, ?, ?, ?, 1)
            ''', (qr_id, user_name, user_phone, registration_time))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"Error saving QR to database: {e}")
    
    def validate_qr_code(self, qr_data):
        """Validate QR code and return user info."""
        if qr_data.startswith("DEUS-REG-"):
            qr_id = qr_data.replace("DEUS-REG-", "")
            return self._get_user_by_qr_id(qr_id)
        return None
    
    def _get_user_by_qr_id(self, qr_id):
        """Get user information by QR ID."""
        try:
            import sqlite3
            from backend.config import DATABASE_PATH
            
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                SELECT qr_id, user_name, user_phone, ip_address, latitude, longitude, 
                       registration_time, is_active
                FROM user_registrations 
                WHERE qr_id = ? AND is_active = 1
            ''', (qr_id,))
            
            result = cursor.fetchone()
            conn.close()
            
            if result:
                return {
                    "qr_id": result[0],
                    "user_name": result[1],
                    "user_phone": result[2],
                    "ip_address": result[3],
                    "latitude": result[4],
                    "longitude": result[5],
                    "registration_time": result[6],
                    "is_active": bool(result[7])
                }
            return None
            
        except Exception as e:
            logger.error(f"Error getting user by QR ID: {e}")
            return None
    
    def deactivate_qr_code(self, qr_id):
        """Deactivate a QR code."""
        try:
            import sqlite3
            from backend.config import DATABASE_PATH
            
            conn = sqlite3.connect(DATABASE_PATH)
            cursor = conn.cursor()
            
            cursor.execute('''
                UPDATE user_registrations 
                SET is_active = 0 
                WHERE qr_id = ?
            ''', (qr_id,))
            
            conn.commit()
            conn.close()
            return True
            
        except Exception as e:
            logger.error(f"Error deactivating QR code: {e}")
            return False