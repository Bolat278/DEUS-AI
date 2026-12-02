import cv2
import threading
import time
import numpy as np
import logging
from backend.config import CAMERA_WIDTH, CAMERA_HEIGHT

logger = logging.getLogger(__name__)

class CameraStream:
    def __init__(self, source=0):
        self.source = source
        self.cap = None
        self.frame = None
        self.running = False
        self.lock = threading.Lock()
        self.thread = None
        self.fps = 0.0
        self.is_synthetic = False
        self.frame_count = 0
        
        self.start()

    def start(self):
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._update, daemon=True)
        self.thread.start()

    def _update(self):
        """Thread reading frames from video capture or generating synthetic frames."""
        logger.info(f"Starting camera stream reader for source: {self.source}")
        
        try:
            # Try to open the webcam or video file
            # Try different backends for better compatibility
            if isinstance(self.source, int):
                # Try MSMF first (better performance on Windows 10/11)
                self.cap = cv2.VideoCapture(self.source, cv2.CAP_MSMF)
                if not self.cap.isOpened():
                    # Fallback to DSHOW
                    self.cap = cv2.VideoCapture(self.source, cv2.CAP_DSHOW)
                if not self.cap.isOpened():
                    # Fallback to default
                    self.cap = cv2.VideoCapture(self.source)
            else:
                self.cap = cv2.VideoCapture(self.source)
            
            # Set resolution to optimal size for YOLO performance
            if not isinstance(self.source, str):
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, CAMERA_WIDTH)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, CAMERA_HEIGHT)
                # Set FPS to reasonable value for real-time processing
                self.cap.set(cv2.CAP_PROP_FPS, 30)
                # Set buffer size to balance quality and latency
                self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
                # Enable auto focus and exposure if available
                self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 1)
                self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)
                    
        except Exception as e:
            logger.error(f"Error initializing camera: {e}")
            self.is_synthetic = True
            
        time.sleep(0.1)  # Minimal warm-up delay
        
        prev_time = time.time()
        synthetic_y = 50
        synthetic_direction = 1
        simulated_box_x = 100
        simulated_box_dir = 2
        
        while self.running:
            success = False
            temp_frame = None
            
            try:
                if self.cap and self.cap.isOpened():
                    success, temp_frame = self.cap.read()
                    
                    # If reading video file, loop back to start when video finishes
                    if not success and isinstance(self.source, str):
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        success, temp_frame = self.cap.read()
                        
                if not success:
                    # If OpenCV camera connection failed, generate a synthetic status frame
                    self.is_synthetic = True
                    temp_frame = np.zeros((CAMERA_HEIGHT, CAMERA_WIDTH, 3), dtype=np.uint8)
                    
                    # Draw grid background
                    for x in range(0, CAMERA_WIDTH, 40):
                        cv2.line(temp_frame, (x, 0), (x, CAMERA_HEIGHT), (15, 15, 15), 1)
                    for y in range(0, CAMERA_HEIGHT, 40):
                        cv2.line(temp_frame, (0, y), (CAMERA_WIDTH, y), (15, 15, 15), 1)
                    
                    # High-tech decorative frames
                    cv2.rectangle(temp_frame, (10, 10), (CAMERA_WIDTH - 10, CAMERA_HEIGHT - 10), (0, 255, 0), 1)
                    cv2.putText(temp_frame, "DEUS SECURE CONNECT // SYNTHETIC FEED", (20, 35),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 1, cv2.LINE_AA)
                    
                    # Draw scanning radar line
                    synthetic_y += 3 * synthetic_direction
                    if synthetic_y >= CAMERA_HEIGHT - 30 or synthetic_y <= 50:
                        synthetic_direction *= -1
                    cv2.line(temp_frame, (15, synthetic_y), (CAMERA_WIDTH - 15, synthetic_y), (0, 150, 0), 1)
                    
                    # Draw warning message in the center
                    warning_text = "CAMERA HARDWARE OFFLINE"
                    info_text = "Simulating scene. Hold up object or use UI to trigger events."
                    
                    center_x = CAMERA_WIDTH // 2
                    center_y = CAMERA_HEIGHT // 2
                    
                    (tw, th), _ = cv2.getTextSize(warning_text, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
                    cv2.putText(temp_frame, warning_text, (center_x - tw // 2, center_y),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2, cv2.LINE_AA)
                    
                    (iw, ih), _ = cv2.getTextSize(info_text, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1)
                    cv2.putText(temp_frame, info_text, (center_x - iw // 2, center_y + 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (180, 180, 180), 1, cv2.LINE_AA)
                    
                    # Draw a bouncing simulated target box to show detections in offline mode
                    simulated_box_x += simulated_box_dir
                    if simulated_box_x >= CAMERA_WIDTH - 50 or simulated_box_x <= 50:
                        simulated_box_dir *= -1
                    
                    # Draw a bounding box resembling a person detection
                    cv2.rectangle(temp_frame, (simulated_box_x, 100), (simulated_box_x + 80, 300), (0, 255, 255), 2)
                    cv2.putText(temp_frame, "Person (Simulated)", (simulated_box_x, 90),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
                    
                    time.sleep(0.033)  # Emulate ~30 FPS
                else:
                    self.is_synthetic = False

                # Update latest frame and calculate FPS
                with self.lock:
                    self.frame = temp_frame
                    
                current_time = time.time()
                elapsed = current_time - prev_time
                if elapsed > 0:
                    self.fps = 0.9 * self.fps + 0.1 * (1.0 / elapsed)  # EMA FPS smoothing
                prev_time = current_time
                
                # Short sleep to prevent CPU starvation
                if not self.is_synthetic:
                    time.sleep(0.01)
                    
            except Exception as e:
                logger.error(f"Error in camera loop: {e}")
                time.sleep(0.1)  # Prevent tight error loop

    def read(self):
        """Thread-safe read of the latest frame."""
        with self.lock:
            return self.frame.copy() if self.frame is not None else None

    def get_fps(self):
        return round(self.fps, 1)

    def change_source(self, new_source):
        """Switch video source dynamically."""
        logger.info(f"Switching video source to: {new_source}")
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        
        if self.cap:
            self.cap.release()
            
        self.source = new_source
        self.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        if self.cap:
            self.cap.release()
        logger.info("Camera stream stopped.")