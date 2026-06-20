import cv2
import torch
import numpy as np
from ultralytics import YOLO
from ocr_module import read_plate, annotate_plate


# ── GPU setup for Apple M4 ──────────────────────────────────────────
DEVICE = "mps" if torch.backends.mps.is_available() else "cpu"
print(f"[INFO] Running on: {DEVICE.upper()}")

# Vehicle classes in YOLO COCO dataset
VEHICLE_CLASSES = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
SPEED_LIMITS     = {"Car": 80, "Motorcycle": 60, "Bus": 60, "Truck": 70}
VEHICLE_LENGTHS  = {"Car": 14.0, "Motorcycle": 2.2, "Bus": 16.0, "Truck": 20.0}

class SpeedDetector:
    def __init__(self, video_path, real_world_distance_m=10.0, fps=30, shutter_speed=1/250, speed_smoothing_alpha=0.6, max_speed_kmh=120.0):
        self.model = YOLO("yolov8n.pt")
        self.model.to(DEVICE)                   # <-- sends to M4 GPU
        self.cap = cv2.VideoCapture(video_path)
        self.fps = fps
        self.real_dist_m = real_world_distance_m
        self.shutter_speed = shutter_speed
        self.speed_smoothing_alpha = float(speed_smoothing_alpha)
        self.max_speed_kmh = float(max_speed_kmh)
        self.trackers = {}   # id -> {positions, timestamps}
        self.violations = []

        # Preprocessing components for motion-based filtering
        self.background_subtractor = cv2.createBackgroundSubtractorMOG2(history=500, varThreshold=16, detectShadows=True)
        self.roi_box = None  # defined from first frame size
        self.roi_margin_y = 0.35  # ignore top 35% of frame by default
        self.motion_threshold = 0.04  # fraction of bbox pixels that must be moving

    def pixel_to_speed(self, p1, p2, frame_gap, bbox_width_px=None, vehicle_type=None):
        """Convert pixel displacement to km/h using calibration.

        If a vehicle bbox width and type are provided, use the known
        average vehicle length to derive meters-per-pixel at the
        object's depth (more perspective-aware). Falls back to the
        original frame-height calibration when not available.
        """
        pixel_dist = np.linalg.norm(np.array(p1) - np.array(p2))

        # Try perspective-aware conversion using vehicle dimensions
        meters_per_pixel = None
        MIN_BBOX_WIDTH_FOR_PERSPECTIVE = 20
        if bbox_width_px and vehicle_type and bbox_width_px >= MIN_BBOX_WIDTH_FOR_PERSPECTIVE:
            actual_length = VEHICLE_LENGTHS.get(vehicle_type)
            if actual_length:
                meters_per_pixel = actual_length / float(bbox_width_px)

        # Fallback: assume reference line spans real_dist_m over frame height
        if meters_per_pixel is None:
            frame_h = self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
            if frame_h <= 0:
                return 0
            meters_per_pixel = float(self.real_dist_m) / float(frame_h)

        meters = pixel_dist * meters_per_pixel
        seconds = frame_gap / self.fps
        if seconds == 0:
            return 0
        speed_kmh = round((meters / seconds) * 3.6, 1)  # m/s → km/h
        if speed_kmh <= 0:
            return 0
        return min(speed_kmh, self.max_speed_kmh)

    def preprocess_frame(self, frame):
        """Apply grayscale, blur, background subtraction, dilation, and ROI masking."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)

        mask = self.background_subtractor.apply(blurred)
        _, mask = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)

        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
        mask = cv2.dilate(mask, kernel, iterations=2)

        if self.roi_box is None:
            h, w = mask.shape
            y1 = int(h * self.roi_margin_y)
            self.roi_box = (0, y1, w, h)

        x1, y1, x2, y2 = self.roi_box
        roi_mask = np.zeros_like(mask)
        roi_mask[y1:y2, x1:x2] = 255
        return cv2.bitwise_and(mask, roi_mask)

    def is_in_motion(self, bbox, fg_mask):
        x1, y1, x2, y2 = bbox
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(fg_mask.shape[1], x2), min(fg_mask.shape[0], y2)
        if x2 <= x1 or y2 <= y1:
            return False

        roi = fg_mask[y1:y2, x1:x2]
        if roi.size == 0:
            return False

        motion_ratio = np.count_nonzero(roi) / float(roi.size)
        return motion_ratio >= self.motion_threshold

    def is_within_roi(self, cx, cy):
        if self.roi_box is None:
            return True
        x1, y1, x2, y2 = self.roi_box
        return x1 <= cx <= x2 and y1 <= cy <= y2

    def estimate_blur_length(self, frame, bbox):
        """Estimate blur length in pixels inside the vehicle bounding box."""
        x1, y1, x2, y2 = bbox
        crop = frame[max(0, y1):y2, max(0, x1):x2]
        if crop.size == 0:
            return 0

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blur, 50, 150)
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        edges = cv2.dilate(edges, kernel, iterations=1)

        column_sum = np.sum(edges, axis=0)
        if column_sum.max() == 0:
            return 0

        threshold = column_sum.max() * 0.35
        indices = np.where(column_sum >= threshold)[0]
        if len(indices) < 2:
            return 0

        return int(indices[-1] - indices[0])

    def estimate_speed_from_blur(self, frame, bbox, vehicle_type):
        """Estimate vehicle speed from motion blur and object dimensions."""
        blur_pixels = self.estimate_blur_length(frame, bbox)
        if blur_pixels <= 0:
            return 0

        car_pixels = max(1, bbox[2] - bbox[0])
        # require a minimum car_pixels to trust blur-based estimate
        if car_pixels < 15:
            return 0

        actual_length = VEHICLE_LENGTHS.get(vehicle_type, 4.5)

        # Guard against spurious extremely large blur measurements by
        # limiting blur length relative to object width.
        max_blur_px = int(max(1, car_pixels * 1.5))
        blur_pixels = min(blur_pixels, max_blur_px)

        # convert blur pixels to meters using vehicle length (perspective-aware)
        meters_per_pixel = actual_length / float(car_pixels)
        distance_moved = blur_pixels * meters_per_pixel

        # shutter_speed is exposure time in seconds (e.g. 1/250 -> 0.004s)
        exposure_time = float(self.shutter_speed)
        if exposure_time <= 0:
            return 0

        speed_mps = distance_moved / exposure_time
        speed_kmh = round(speed_mps * 3.6, 1)
        if speed_kmh <= 0:
            return 0
        return min(speed_kmh, self.max_speed_kmh)

    def process_frame(self, frame, frame_id):
        fg_mask = self.preprocess_frame(frame)

        results = self.model.track(
            frame,
            persist=True,
            tracker="bytetrack.yaml",
            device=DEVICE,
            classes=list(VEHICLE_CLASSES.keys()),
            verbose=False
        )
        detections = []
        if results[0].boxes.id is None:
            return frame, detections

        for box, track_id, cls in zip(
            results[0].boxes.xyxy,
            results[0].boxes.id,
            results[0].boxes.cls
        ):
            tid  = int(track_id)
            cls  = int(cls)
            if cls not in VEHICLE_CLASSES:
                continue

            x1,y1,x2,y2 = map(int, box)
            cx, cy = (x1+x2)//2, (y1+y2)//2
            vtype  = VEHICLE_CLASSES[cls]

            if not self.is_within_roi(cx, cy):
                continue
            if not self.is_in_motion((x1, y1, x2, y2), fg_mask):
                continue

            if tid not in self.trackers:
                self.trackers[tid] = {"positions": [], "frames": [], "speed_ema": None}
            self.trackers[tid]["positions"].append((cx, cy))
            self.trackers[tid]["frames"].append(frame_id)

            speed = 0
            if len(self.trackers[tid]["positions"]) >= 2:
                bbox_width = x2 - x1
                speed = self.pixel_to_speed(
                    self.trackers[tid]["positions"][-2],
                    self.trackers[tid]["positions"][-1],
                    self.trackers[tid]["frames"][-1] - self.trackers[tid]["frames"][-2],
                    bbox_width_px=bbox_width,
                    vehicle_type=vtype
                )

            blur_speed = self.estimate_speed_from_blur(frame, [x1, y1, x2, y2], vtype)
            if speed < 5 and blur_speed > 0:
                speed = blur_speed
            elif blur_speed > 0:
                speed = round((speed + blur_speed) / 2, 1)

            # apply exponential moving average smoothing per tracker
            prev_ema = self.trackers[tid].get("speed_ema")
            if prev_ema is None:
                ema = speed
            else:
                a = self.speed_smoothing_alpha
                ema = round(a * speed + (1 - a) * prev_ema, 1)
            self.trackers[tid]["speed_ema"] = ema
            speed = ema

            limit     = SPEED_LIMITS.get(vtype, 80)
            violated  = speed > limit
            color     = (0, 0, 220) if violated else (0, 200, 80)

            cv2.rectangle(frame, (x1,y1), (x2,y2), color, 2)
            label = f"{vtype} {speed} km/h {'VIOLATION' if violated else ''}"
            cv2.putText(frame, label, (x1, y1-8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
            plate_text = read_plate(frame, [x1,y1,x2,y2])
            annotate_plate(frame, [x1,y1,x2,y2], plate_text)
            det = {"id": tid, "type": vtype, "speed": speed,
                   "blur_speed": blur_speed, "limit": limit, "violated": violated,
                   "bbox": [x1,y1,x2,y2], "frame_id": frame_id,
                   "plate": plate_text}
            detections.append(det)
            if violated:
                self.violations.append(det)

        return frame, detections