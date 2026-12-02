"""
DEUS Configuration - Optimized with error handling
"""
import os
import sys
import logging

logger = logging.getLogger(__name__)

# Base paths — supports both source and PyInstaller bundle
if hasattr(sys, '_MEIPASS'):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.environ.get(
        'DEUS_BASE_DIR',
        os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    )

# For user-writable data, use AppData if in Program Files, otherwise use BASE_DIR
if hasattr(sys, '_MEIPASS'):
    # PyInstaller bundle - use AppData for user data
    DATA_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'DEUS')
else:
    # Source - check if running from Program Files
    if 'Program Files' in BASE_DIR:
        DATA_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'DEUS')
    else:
        DATA_DIR = BASE_DIR

SNAPSHOTS_DIR = os.path.join(DATA_DIR, "snapshots")
MODELS_DIR    = os.path.join(BASE_DIR, "models")  # Models stay with application
DATABASE_PATH = os.path.join(DATA_DIR, "database.db")
LOGS_DIR     = os.path.join(DATA_DIR, "logs")

# Ensure folders exist
for directory in [SNAPSHOTS_DIR, MODELS_DIR, LOGS_DIR]:
    try:
        os.makedirs(directory, exist_ok=True)
    except Exception as e:
        logger.error(f"Failed to create directory {directory}: {e}")

# Camera / Video Settings
CAMERA_INDEX = 0
VIDEO_FILE_PATH = ""

# AI Detector Settings - Optimized for distance detection
YOLO_MODEL_NAME = "yolov8n.pt"
YOLO_MODEL_PATH = os.path.join(MODELS_DIR, YOLO_MODEL_NAME)
CONFIDENCE_THRESHOLD = 0.15  # Lower for better distance detection
YOLO_IMG_SIZE = 640  # Larger for better distance detection
MAX_DET = 50  # Increased coverage
IOU_THRESHOLD = 0.45
AGNOSTIC_NMS = False

# Performance Settings
USE_HALF_PRECISION = True
CPU_THREADS = 8
ENABLE_FAST_INFERENCE = True
PROCESS_EVERY_N_FRAMES = 2  # Skip frames for performance
CAMERA_WIDTH = 1280
CAMERA_HEIGHT = 720

# Target Classes
TARGET_CLASSES = {
    0: "Person",
    67: "Cell Phone",
    24: "Backpack",
    39: "Bottle",
    41: "Cup"
}

# Geolocation Settings
CAMERA_LATITUDE = None
CAMERA_LONGITUDE = None
AUTO_DETECT_LOCATION = False
CAMERA_ID = "CAM-01"
CAMERA_LOCATION_NAME = "Device location"

# Telegram Settings
TELEGRAM_BOT_TOKEN = os.environ.get("DEUS_TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("DEUS_TELEGRAM_CHAT_ID", "")

# Application Settings
APP_NAME = "DEUS Intelligent Monitoring System"
APP_VERSION = "2.0.4"