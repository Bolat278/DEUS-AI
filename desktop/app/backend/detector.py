import cv2
import time
import os
import numpy as np
import torch
import logging
from datetime import datetime
from ultralytics import YOLO
from backend.config import (
    YOLO_MODEL_PATH, CONFIDENCE_THRESHOLD, TARGET_CLASSES, SNAPSHOTS_DIR,
    USE_HALF_PRECISION, YOLO_IMG_SIZE, MAX_DET, IOU_THRESHOLD, AGNOSTIC_NMS,
    CPU_THREADS, ENABLE_FAST_INFERENCE, DATABASE_PATH, PROCESS_EVERY_N_FRAMES
)
from backend.database import log_event, learned_thresholds

# Setup logging
logger = logging.getLogger(__name__)

class YOLODetector:
    def __init__(self, telegram_notifier=None, geo_service=None):
        logger.info(f"Initializing YOLOv8 detector from {YOLO_MODEL_PATH}...")
        
        # Store external services
        self.telegram_notifier = telegram_notifier
        self.geo_service = geo_service
        
        # Select device - use GPU if available, otherwise CPU
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        logger.info(f"Using device: {self.device}")
        
        # Set CPU optimizations for better performance
        if self.device == 'cpu':
            torch.set_num_threads(CPU_THREADS)
            if ENABLE_FAST_INFERENCE:
                # Enable various CPU optimizations
                torch.backends.mkldnn.enabled = True  # Enable MKL-DNN if available
                torch.backends.cudnn.benchmark = False  # Disable for CPU
            logger.info(f"CPU optimizations enabled: {CPU_THREADS} threads")
        
        # Load the YOLO model with error handling
        try:
            self.model = YOLO(YOLO_MODEL_PATH)
            
            # Apply optimizations if enabled and supported
            if USE_HALF_PRECISION and self.device == 'cuda':
                self.model.to('cuda')
                logger.info("GPU optimizations enabled")
            else:
                if USE_HALF_PRECISION and self.device == 'cpu':
                    logger.warning("Half-precision not supported on CPU, using FP32")
                
            # Warm up the model with a dummy inference (using optimized size)
            dummy_frame = np.zeros((YOLO_IMG_SIZE, YOLO_IMG_SIZE, 3), dtype=np.uint8)
            self.model(dummy_frame, verbose=False, imgsz=YOLO_IMG_SIZE, conf=0.25)
            logger.info("Model warm-up completed")
            
        except Exception as e:
            logger.error(f"Error loading YOLO model: {e}")
            logger.warning("Falling back to default YOLOv8n model")
            try:
                self.model = YOLO('yolov8n.pt')  # Fallback to nano model
                if self.device == 'cuda':
                    self.model.to('cuda')
            except Exception as fallback_error:
                logger.error(f"Critical error loading fallback model: {fallback_error}")
                raise
        
        # Dictionary to track last logged times to prevent DB flooding
        self.last_logged_events = {}
        self.thresholds = learned_thresholds()
        self.cooldown_seconds = 5.0  # Log an event of the same type at most once every 5 seconds (was 10)
        
        # Rate limiting for Telegram alerts
        self.last_alert_time = 0
        self.alert_cooldown = 15.0  # Only send alerts every 15 seconds (was 30)
        
        # Performance tracking
        self.inference_times = []
        self.frame_count = 0
        self.processed_frame_count = 0  # Track frames actually processed
        
    def process_frame(self, frame, show_heatmap=False):
        """
        Runs YOLO inference on a single frame, tracks activity heatmap,
        annotates it, and logs events to the database.
        """
        if frame is None:
            return frame, [], "NORMAL", []
        
        # Frame skipping for performance
        self.frame_count += 1
        if self.frame_count % PROCESS_EVERY_N_FRAMES != 0:
            # Skip this frame, return previous detections or empty
            return frame, [], "NORMAL", []
        
        self.processed_frame_count += 1
            
        # Initialize heatmap buffer if needed
        if not hasattr(self, 'heatmap_buffer') or self.heatmap_buffer is None or self.heatmap_buffer.shape != frame.shape[:2]:
            self.heatmap_buffer = np.zeros(frame.shape[:2], dtype=np.float32)
            
        # Decay heatmap slowly to create a fading motion trail
        self.heatmap_buffer *= 0.995
        
        # Run optimized inference
        try:
            start_time = time.time()
            results = self.model(
                frame, 
                verbose=False, 
                conf=CONFIDENCE_THRESHOLD,
                imgsz=YOLO_IMG_SIZE,
                max_det=MAX_DET,
                iou=IOU_THRESHOLD,
                agnostic_nms=AGNOSTIC_NMS,
                augment=True  # Enable augmentation for better detection at distance
            )[0]
            
            # Track inference time for performance monitoring
            inference_time = time.time() - start_time
            self.inference_times.append(inference_time)
            if len(self.inference_times) > 30:  # Keep last 30 measurements
                self.inference_times.pop(0)
            
            self.frame_count += 1
            if self.frame_count % 30 == 0:  # Log every 30 frames
                avg_time = sum(self.inference_times) / len(self.inference_times)
                effective_fps = (1/avg_time) / PROCESS_EVERY_N_FRAMES
                logger.debug(f"Average inference time: {avg_time*1000:.1f}ms, Effective FPS: {effective_fps:.1f}, Processed: {self.processed_frame_count}/{self.frame_count}")
                
        except Exception as e:
            logger.error(f"Error during YOLO inference: {e}")
            return frame, [], "ERROR", []
        
        detections = []
        highest_severity = "NORMAL"
        detected_objects_summary = []
        
        # Parse detections
        for box in results.boxes:
            class_id = int(box.cls[0].item())
            confidence = float(box.conf[0].item())
            
            # Check if detected object is in our targets
            if class_id in TARGET_CLASSES:
                label_name = TARGET_CLASSES[class_id]
                if confidence < self.thresholds.get(f"{label_name} Detected", CONFIDENCE_THRESHOLD):
                    continue
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                
                # If it's a person, accumulate heat in that region
                if label_name == "Person":
                    h, w = frame.shape[:2]
                    rx1, ry1 = max(0, x1), max(0, y1)
                    rx2, ry2 = min(w, x2), min(h, y2)
                    self.heatmap_buffer[ry1:ry2, rx1:rx2] += 1.5
                
                # Classify severity
                severity = "NORMAL"
                if label_name == "Person":
                    severity = "WARNING"
                elif label_name in ["Cell Phone", "Backpack"]:
                    severity = "CRITICAL"
                else:
                    severity = "WARNING"
                
                detections.append({
                    "class_id": class_id,
                    "label": label_name,
                    "confidence": confidence,
                    "box": (x1, y1, x2, y2),
                    "severity": severity
                })
                
                # Update highest severity found in current frame
                if severity == "CRITICAL":
                    highest_severity = "CRITICAL"
                elif severity == "WARNING" and highest_severity != "CRITICAL":
                    highest_severity = "WARNING"
                    
                detected_objects_summary.append(label_name)

        # Draw annotations
        annotated_frame = frame.copy()
        
        # Overlay Heatmap if enabled
        if show_heatmap:
            mask = self.heatmap_buffer > 1.0
            if np.any(mask):
                # Clamp heat to max 50 for color mapping
                heatmap_norm = np.clip(self.heatmap_buffer, 0, 50)
                heatmap_norm = (heatmap_norm / 50.0 * 255).astype(np.uint8)
                
                # Apply jet colormap (cool color transitions)
                heatmap_color = cv2.applyColorMap(heatmap_norm, cv2.COLORMAP_JET)
                
                # Blend with original frame
                blended = cv2.addWeighted(annotated_frame, 0.6, heatmap_color, 0.4, 0)
                
                # Apply only to mask coordinates
                mask_3d = np.repeat(mask[:, :, np.newaxis], 3, axis=2)
                annotated_frame = np.where(mask_3d, blended, annotated_frame)
                
        # Draw bounding boxes
        for det in detections:
            x1, y1, x2, y2 = det["box"]
            label = det["label"]
            conf = det["confidence"]
            sev = det["severity"]
            
            # Choose color based on severity: Normal (Green), Warning (Yellow), Critical (Red)
            if sev == "CRITICAL":
                color = (0, 0, 255)  # BGR Red
            elif sev == "WARNING":
                color = (0, 255, 255)  # BGR Yellow
            else:
                color = (0, 255, 0)  # BGR Green
                
            # Draw box
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
            
            # Draw label
            label_text = f"{label} ({int(conf * 100)}%)"
            (w, h), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(annotated_frame, (x1, y1 - 20), (x1 + w, y1), color, -1)
            cv2.putText(annotated_frame, label_text, (x1, y1 - 5), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1, cv2.LINE_AA)


        # Trigger Database Logging and Snapshots based on cooldowns
        new_events = []
        current_time = time.time()
        
        for det in detections:
            label = det["label"]
            severity = det["severity"]
            conf = det["confidence"]
            
            # Check cooldown for this specific object class
            last_logged = self.last_logged_events.get(label, 0)
            if (current_time - last_logged) > self.cooldown_seconds:
                # Save snapshot (reduced size for performance)
                snapshot_filename = f"snap_{label.lower().replace(' ', '_')}_{int(current_time)}.jpg"
                snapshot_path = os.path.join(SNAPSHOTS_DIR, snapshot_filename)
                # Resize frame for faster saving
                small_frame = cv2.resize(frame, (320, 240))
                cv2.imwrite(snapshot_path, small_frame)
                
                # Log to DB
                relative_snapshot_path = f"/snapshots/{snapshot_filename}"
                event_type = f"{label} Detected"
                event_id = log_event(
                    event_type=event_type,
                    severity=severity,
                    confidence=conf,
                    snapshot_path=relative_snapshot_path
                )
                
                # Record event to emit to WebSocket/SSE
                new_event = {
                    "id": event_id,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "event_type": event_type,
                    "severity": severity,
                    "confidence": round(conf, 2),
                    "snapshot_path": relative_snapshot_path,
                    "status": "UNREAD"
                }
                new_events.append(new_event)
                
                # Update last logged timestamp
                self.last_logged_events[label] = current_time
        
        # Check for nearby users and send Telegram alerts if within 500m
        if self.telegram_notifier and self.geo_service and highest_severity in ["WARNING", "CRITICAL"]:
            from backend.alerts import service
            service().detection(detections, highest_severity, frame=annotated_frame)
                
        return annotated_frame, new_events, highest_severity, detected_objects_summary
    
    def _check_nearby_users_and_alert(self, detections, severity):
        """Check for nearby users and send Telegram alerts if within 500m."""
        try:
            # Rate limiting - only check every 30 seconds
            current_time = time.time()
            if current_time - self.last_alert_time < self.alert_cooldown:
                return
                
            from backend.database import get_db_connection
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
            
            for user in users:
                qr_id, user_name, user_phone, ip_address, lat, lon = user
                
                # Calculate distance
                distance = self.geo_service.calculate_distance(lat, lon)
                
                # Send alert if within 500m
                if distance and distance <= 500:
                    user_info = {
                        "user_name": user_name,
                        "user_phone": user_phone,
                        "ip_address": ip_address
                    }
                    
                    # Get detection info
                    detection_types = [det["label"] for det in detections]
                    detection_type = ", ".join(detection_types[:3])  # First 3 detections
                    
                    # Send alert
                    self.telegram_notifier.send_detection_alert(
                        user_info, distance, detection_type, severity
                    )
                    
                    logger.info(f"Sent Telegram alert to {user_name} ({distance}m away)")
                    self.last_alert_time = current_time
                    break  # Only send one alert per cooldown period
                    
        except Exception as e:
            logger.error(f"Error checking nearby users: {e}")
    
    def reload_model(self, model_path=None):
        """Reload the YOLO model (useful for model switching or error recovery)."""
        try:
            logger.info(f"Reloading YOLO model from {model_path or YOLO_MODEL_PATH}...")
            new_model = YOLO(model_path or YOLO_MODEL_PATH)
            
            if USE_HALF_PRECISION and self.device == 'cuda':
                new_model.to('cuda')
            
            # Warm up
            dummy_frame = np.zeros((YOLO_IMG_SIZE, YOLO_IMG_SIZE, 3), dtype=np.uint8)
            new_model(dummy_frame, verbose=False, imgsz=YOLO_IMG_SIZE, conf=0.25)
            
            self.model = new_model
            logger.info("Model reloaded successfully")
            return True
        except Exception as e:
            logger.error(f"Error reloading model: {e}")
            return False
    
    def get_performance_stats(self):
        """Return current performance statistics."""
        if not self.inference_times:
            return {"avg_inference_time": 0, "fps": 0, "frame_count": 0}
        
        avg_time = sum(self.inference_times) / len(self.inference_times)
        return {
            "avg_inference_time": avg_time * 1000,  # in milliseconds
            "fps": 1 / avg_time if avg_time > 0 else 0,
            "frame_count": self.frame_count,
            "device": self.device
        }
