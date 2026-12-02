import asyncio
import os
import json
import time
import threading
import logging
from datetime import datetime
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

# Setup logging
logger = logging.getLogger(__name__)
import cv2
import numpy as np

from backend.config import BASE_DIR, SNAPSHOTS_DIR, CAMERA_INDEX, DATABASE_PATH, CAMERA_LATITUDE, CAMERA_LONGITUDE
from backend.database import (
    init_db, log_event, get_events, acknowledge_event, clear_all_events, get_db_connection,
    review_detection, learned_thresholds
)
from backend.camera import CameraStream
from backend.detector import YOLODetector
from backend.qr_system import QRCodeSystem
from backend.geolocation import GeolocationService
from backend.telegram_notifier import TelegramNotifier

# Create FastAPI app
app = FastAPI(title="DEUS AI Video Monitoring System", version="1.0.0")

# Enable CORS for local development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global instances
camera = None
detector = None
loop_thread = None
qr_system = None
geo_service = None
telegram_notifier = None

# SSE Clients list
sse_queues = []

# Global monitoring state
state_lock = threading.Lock()
latest_annotated_frame = None
system_status = "NORMAL"
active_detections = []
processing_fps = 0.0
show_heatmap_overlay = False
poller_running = False

# Active modal event ID for authorization flow
active_modal_event_id = None

def bg_processing_loop(event_loop):
    """Background thread that continuously captures frames and runs AI detection."""
    global camera, detector, latest_annotated_frame, system_status, active_detections, processing_fps, show_heatmap_overlay
    
    logger.info("Starting background video processing thread...")
    
    start_time = time.time()
    
    while True:
        frame = camera.read()
        if frame is None:
            time.sleep(0.01)
            continue
            
        # Run AI detection
        annotated_frame, new_events, severity, detected_objects = detector.process_frame(frame, show_heatmap_overlay)
        
        # Update global state
        overlay_frame = annotated_frame
        detections = detected_objects
        
        with state_lock:
            latest_annotated_frame = overlay_frame
            system_status = severity
            active_detections = detections
        
        # Broadcast new database events to SSE clients
        for event in new_events:
            for q in list(sse_queues):
                event_loop.call_soon_threadsafe(q.put_nowait, event)
                    
        # Calculate AI FPS
        elapsed = time.time() - start_time
        instant_fps = 1.0 / elapsed if elapsed > 0 else 30.0
        processing_fps = round(0.9 * processing_fps + 0.1 * instant_fps, 1)
        
        # Minimal sleep to prevent CPU thrashing (let frame skipping handle performance)
        time.sleep(0.001)

@app.on_event("startup")
async def startup_event():
    global camera, detector, loop_thread, qr_system, geo_service, telegram_notifier
    
    # Initialize DB
    init_db()
    from backend.alerts import service
    service()
    
    # Initialize components
    geo_service = GeolocationService()
    telegram_notifier = TelegramNotifier()
    detector = YOLODetector(telegram_notifier=telegram_notifier, geo_service=geo_service)
    camera = CameraStream(source=CAMERA_INDEX)
    qr_system = QRCodeSystem()
    
    # Run the frame processing worker thread
    running_loop = asyncio.get_running_loop()
    loop_thread = threading.Thread(target=bg_processing_loop, args=(running_loop,), daemon=True)
    loop_thread.start()
    
    # Run the Telegram update poller background thread
    poller_thread = threading.Thread(target=telegram_poller_loop, daemon=True)
    poller_thread.start()

@app.on_event("shutdown")
def shutdown_event():
    global camera, poller_running
    poller_running = False
    from backend.alerts import service
    service().stop_event.set()
    if camera:
        camera.stop()
    logger.info("Shutdown complete.")

# ----------------- API ENDPOINTS -----------------

@app.post("/api/qr/register")
async def register_user_qr(request: Request):
    """Generate QR code for user registration and capture their IP location."""
    try:
        # Get user data from request
        body = await request.json()
        user_name = body.get("user_name", "Anonymous")
        user_phone = body.get("user_phone", "Not provided")
        provided_qr_id = body.get("qr_id")  # For scanning existing QR codes
        
        # If QR ID is provided, validate and register existing user
        if provided_qr_id:
            # Validate the QR code
            user_info = qr_system.validate_qr_code(f"DEUS-REG-{provided_qr_id}")
            
            if user_info:
                # Get client IP and geolocation
                client_ip = geo_service.get_client_ip(request)
                geo_data = geo_service.get_ip_geolocation(client_ip)
                
                registration_data = {
                    "qr_id": provided_qr_id,
                    "user_name": user_info.get("user_name", user_name),
                    "user_phone": user_info.get("user_phone", user_phone),
                    "ip_address": client_ip,
                    "latitude": geo_data.get('latitude') if geo_data else None,
                    "longitude": geo_data.get('longitude') if geo_data else None,
                    "registration_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                }
                
                # Check if within 500m radius
                if geo_data and geo_data.get('latitude') and geo_data.get('longitude'):
                    is_within, distance = geo_service.is_within_radius(
                        geo_data['latitude'], 
                        geo_data['longitude'], 
                        500
                    )
                    registration_data["within_500m"] = is_within
                    registration_data["distance_from_camera"] = distance
                    
                    # Send proximity alert if within 500m
                    if is_within:
                        user_info_alert = {
                            "user_name": user_name,
                            "user_phone": user_phone,
                            "ip_address": client_ip
                        }
                        telegram_notifier.send_proximity_alert(user_info_alert, distance)
        
                return {
                    "status": "success",
                    "qr_id": qr_id,
                    "qr_path": f"/snapshots/qr_codes/{os.path.basename(qr_path)}",
                    "registration_data": registration_data
                }
        
        return {
            "status": "success",
            "qr_id": qr_id,
            "qr_path": f"/snapshots/qr_codes/{os.path.basename(qr_path)}",
            "registration_data": registration_data
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/qr/validate")
async def validate_qr_code(request: Request):
    """Validate QR code and get user information."""
    try:
        body = await request.json()
        qr_data = body.get("qr_data")
        
        user_info = qr_system.validate_qr_code(qr_data)
        
        if user_info:
            # Get current location for distance check
            client_ip = geo_service.get_client_ip(request)
            geo_data = geo_service.get_ip_geolocation(client_ip)
            
            if geo_data:
                distance = geo_service.calculate_distance(
                    geo_data['latitude'], 
                    geo_data['longitude']
                )
                user_info["current_distance"] = distance
                user_info["current_location"] = geo_data
                
                # Check if within 500m
                is_within, _ = geo_service.is_within_radius(
                    geo_data['latitude'], 
                    geo_data['longitude'], 
                    500
                )
                user_info["within_500m"] = is_within
                
        return {
            "status": "success" if user_info else "not_found",
            "user_info": user_info
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/qr/codes")
async def get_all_qr_codes():
    """Get all registered QR codes."""
    try:
        import sqlite3
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT qr_id, user_name, user_phone, registration_time, 
                   ip_address, latitude, longitude, is_active
            FROM user_registrations 
            ORDER BY registration_time DESC
        ''')
        
        codes = cursor.fetchall()
        conn.close()
        
        result = []
        for code in codes:
            result.append({
                "qr_id": code[0],
                "user_name": code[1],
                "user_phone": code[2],
                "registration_time": code[3],
                "ip_address": code[4],
                "latitude": code[5],
                "longitude": code[6],
                "is_active": bool(code[7])
            })
            
        return {
            "status": "success",
            "total_users": len(result),
            "active_users": len([c for c in result if c["is_active"]]),
            "total_scans": len(result),
            "users": result
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/qr/users")
async def get_qr_users():
    """Get all QR registered users."""
    try:
        import sqlite3
        
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT qr_id, user_name, user_phone, ip_address, latitude, longitude, 
                   registration_time, is_active
            FROM user_registrations 
            WHERE is_active = 1
            ORDER BY registration_time DESC
        ''')
        
        users = cursor.fetchall()
        conn.close()
        
        result = []
        for user in users:
            result.append({
                "qr_id": user[0],
                "user_name": user[1],
                "user_phone": user[2],
                "ip_address": user[3],
                "latitude": user[4],
                "longitude": user[5],
                "registration_time": user[6],
                "active": bool(user[7])
            })
            
        return {
            "status": "success",
            "total_users": len(result),
            "active_users": len(result),
            "total_scans": len(result),
            "users": result
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/geo/nearby")
async def get_nearby_users(request: Request):
    """Get users within specified radius of camera."""
    try:
        radius = int(request.query_params.get("radius", 500))
        
        import sqlite3
        conn = sqlite3.connect(DATABASE_PATH)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT qr_id, user_name, user_phone, ip_address, latitude, longitude 
            FROM user_registrations 
            WHERE is_active = 1 AND latitude IS NOT NULL AND longitude IS NOT NULL
        ''')
        
        users = cursor.fetchall()
        conn.close()
        
        nearby_users = []
        for user in users:
            qr_id, user_name, user_phone, ip_address, lat, lon = user
            
            distance = geo_service.calculate_distance(lat, lon)
            
            if distance and distance <= radius:
                nearby_users.append({
                    "qr_id": qr_id,
                    "user_name": user_name,
                    "user_phone": user_phone,
                    "ip_address": ip_address,
                    "distance": distance
                })
        
        # Sort by distance
        nearby_users.sort(key=lambda x: x["distance"])
        
        return {
            "status": "success",
            "radius": radius,
            "count": len(nearby_users),
            "users": nearby_users
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/events")
def get_events_endpoint(limit: int = 50):
    """Retrieve event logs from database."""
    try:
        events = get_events(limit=limit)
        return {"status": "success", "events": events}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

review_lock = threading.Lock()


@app.put("/api/events/{event_id}/review")
def review_event_endpoint(event_id: int, data: dict):
    verdict = data.get("verdict")
    if verdict not in ("correct", "incorrect"):
        raise HTTPException(status_code=422, detail="Choose correct or incorrect.")
    with review_lock:
        if not review_detection(event_id, verdict):
            raise HTTPException(status_code=404, detail="Camera detection not found.")
        detector.thresholds = learned_thresholds()
    return {"verdict": verdict}


@app.put("/api/events/{event_id}/acknowledge")
def acknowledge_event_endpoint(event_id: int):
    """Mark an event as Acknowledged by the operator."""
    try:
        acknowledge_event(event_id)
        return {"status": "success", "message": f"Event {event_id} acknowledged."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/events/clear")
def clear_events_endpoint():
    """Clear all events logs in SQLite and delete all saved snapshots."""
    try:
        clear_all_events()
        # Delete all files in the snapshots directory
        if os.path.exists(SNAPSHOTS_DIR):
            for filename in os.listdir(SNAPSHOTS_DIR):
                file_path = os.path.join(SNAPSHOTS_DIR, filename)
                try:
                    if os.path.isfile(file_path):
                        os.remove(file_path)
                except Exception as file_err:
                    logger.error(f"Error deleting file {file_path}: {file_err}")
        return {"status": "success", "message": "Database logs and all snapshot files cleared."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/events/{event_id}")
def delete_event_endpoint(event_id: int):
    """Delete a single event and remove its snapshot file from disk."""
    try:
        from backend.database import delete_event as db_delete_event
        snapshot_path = db_delete_event(event_id)
        
        # If the event had an associated snapshot, delete it from disk
        if snapshot_path:
            filename = os.path.basename(snapshot_path)
            local_file_path = os.path.join(SNAPSHOTS_DIR, filename)
            if os.path.exists(local_file_path):
                try:
                    os.remove(local_file_path)
                except Exception as file_err:
                    logger.error(f"Error deleting file {local_file_path}: {file_err}")
                    
        return {"status": "success", "message": f"Event {event_id} deleted."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/events/simulate")
def simulate_event_endpoint():
    """Simulate a manual incident event for testing purposes."""
    try:
        snapshot_filename = f"manual_incident_{int(time.time())}.jpg"
        snapshot_path = os.path.join(SNAPSHOTS_DIR, snapshot_filename)
        
        # Get frame to write, fallback to green canvas if offline
        with state_lock:
            frame_to_save = latest_annotated_frame
        if frame_to_save is None:
            # Draw mockup frame
            frame_to_save = 255 * np.ones((480, 640, 3), dtype="uint8")
            
        cv2.imwrite(snapshot_path, frame_to_save)
        relative_snapshot_path = f"/snapshots/{snapshot_filename}"
        
        # Log to Database
        event_id = log_event(
            event_type="Manual Incident Test",
            severity="CRITICAL",
            confidence=1.0,
            snapshot_path=relative_snapshot_path
        )
        
        event = {
            "id": event_id,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "event_type": "Manual Incident Test",
            "severity": "CRITICAL",
            "confidence": 1.0,
            "snapshot_path": relative_snapshot_path,
            "status": "UNREAD"
        }
        
        # Dispatch immediately to SSE subscribers
        running_loop = asyncio.get_running_loop()
        for q in list(sse_queues):
            running_loop.call_soon_threadsafe(q.put_nowait, event)
            
        return JSONResponse(content=event)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/system/source")
def update_video_source(request_data: dict):
    """Switch camera source between webcam and video file."""
    global camera
    source_val = request_data.get("source", "webcam")
    
    if source_val == "webcam":
        camera.change_source(CAMERA_INDEX)
        source_label = "Webcam"
    else:
        # User specified a video path or we default to a test file
        video_path = request_data.get("video_path", "")
        if not video_path or not os.path.exists(video_path):
            return JSONResponse(
                status_code=400,
                content={"status": "error", "message": f"Video file path not found: {video_path}"}
            )
        camera.change_source(video_path)
        source_label = f"Video ({os.path.basename(video_path)})"
    
    return {"status": "success", "source": source_label}

@app.get("/api/system_status")
def get_system_status():
    """Retrieve operational status metrics."""
    with state_lock:
        return {
            "camera_connected": not camera.is_synthetic if camera else False,
            "camera_source": str(camera.source) if camera else "None",
            "active_detections": list(active_detections),
            "system_status": system_status,
            "ai_fps": processing_fps,
            "camera_fps": camera.get_fps() if camera else 0.0,
            "heatmap_enabled": show_heatmap_overlay
        }

@app.get("/api/video_feed")
def get_video_feed():
    """MJPEG stream streaming endpoint."""
    def frame_generator():
        while True:
            # Yield frame
            with state_lock:
                frame = latest_annotated_frame
            
            if frame is not None:
                # Use lower JPEG quality for faster encoding
                _, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + jpeg.tobytes() + b'\r\n')
            time.sleep(0.02)  # ~50 FPS stream
            
    return StreamingResponse(frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.get("/api/stream_events")
async def stream_realtime_events():
    """SSE Server-Sent Events stream endpoint for live dashboard updates."""
    async def sse_generator():
        q = asyncio.Queue()
        sse_queues.append(q)
        try:
            while True:
                event = await q.get()
                yield f"data: {json.dumps(event)}\n\n"
        except asyncio.CancelledError:
            pass
        finally:
            sse_queues.remove(q)
            
    return StreamingResponse(sse_generator(), media_type="text/event-stream")

def calculate_distance(lat1, lon1, lat2, lon2):
    import math
    R = 6371000  # Earth radius in meters
    dLat = (lat2 - lat1) * math.pi / 180
    dLon = (lon2 - lon1) * math.pi / 180
    a = math.sin(dLat / 2) * math.sin(dLat / 2) + \
        math.cos(lat1 * math.pi / 180) * math.cos(lat2 * math.pi / 180) * \
        math.sin(dLon / 2) * math.sin(dLon / 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c

def telegram_poller_loop():
    from backend.alerts import service
    service().run()


def send_direct_message(token: str, chat_id: str, text: str):
    """Sends a private HTML message to a specific Telegram user."""
    import urllib.request
    import urllib.parse
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML"
    }).encode("utf-8")
    try:
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=8) as r:
            response_data = json.loads(r.read().decode("utf-8"))
            if response_data.get("ok"):
                logger.debug(f"[DEUS Telegram Bot] Message sent successfully to {chat_id}")
            else:
                logger.error(f"[DEUS Telegram Bot] Send failed: {response_data.get('description')}")
    except Exception as e:
        logger.error(f"[DEUS Telegram Bot] Send direct error: {e}")

@app.post("/api/telegram/alert")
async def send_telegram_alert(request: Request):
    """Send a manual Telegram alert for testing purposes."""
    try:
        body = await request.json()
        message = body.get("message", "Test alert from DEUS System")
        
        # Send to configured chat ID
        from backend.config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
        
        import urllib.request
        import urllib.parse
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        data = urllib.parse.urlencode({
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "HTML"
        }).encode("utf-8")
        
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=8) as r:
            response_data = json.loads(r.read().decode("utf-8"))
            
        if response_data.get("ok"):
            return {"status": "success", "message": "Alert sent successfully"}
        else:
            return {"status": "error", "message": response_data.get("description")}
            
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/telegram/broadcast")
async def send_telegram_broadcast(request: Request):
    from backend.alerts import service, local_only
    local_only(request)
    body = await request.json()
    alert_state = service().status()
    if alert_state['state'] != 'connected':
        raise HTTPException(503, alert_state.get('connection_error') or 'Нет связи с Telegram. Проверьте подключение.')
    if not alert_state['subscribers']:
        raise HTTPException(409, 'Нет активных подписчиков. Откройте QR-код и нажмите Старт в Telegram.')
    import html
    message = html.escape(str(body.get("message", "DEUS: предупреждение оператора")))[:3500]
    queued = service().enqueue(message)
    return {"status": "success" if queued else "error", "queued": queued,
            "message": "Поставлено в очередь" if queued else "Бот не настроен или очередь заполнена"}

from backend.alerts import router as alerts_router
app.include_router(alerts_router)

# Serve snapshots and frontend static files
app.mount("/snapshots", StaticFiles(directory=SNAPSHOTS_DIR), name="snapshots")
app.mount("/", StaticFiles(directory=os.path.join(BASE_DIR, "frontend"), html=True), name="frontend")
