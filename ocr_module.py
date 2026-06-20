import easyocr
import cv2
import numpy as np
import re

# EasyOCR auto-detects MPS on Apple M4 when gpu=True
reader = easyocr.Reader(['en'], gpu=True)

PLATE_PATTERN = re.compile(r'[A-Z0-9]{2,8}')

def preprocess_plate(img):
    """Sharpen and threshold the plate crop for better OCR."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Upscale small crops
    h, w = gray.shape
    if w < 100:
        gray = cv2.resize(gray, (w*3, h*3), interpolation=cv2.INTER_CUBIC)
    # Denoise + sharpen
    gray = cv2.bilateralFilter(gray, 11, 17, 17)
    kernel = np.array([[0,-1,0],[-1,5,-1],[0,-1,0]])
    gray = cv2.filter2D(gray, -1, kernel)
    # Adaptive threshold
    thresh = cv2.adaptiveThreshold(gray, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY, 11, 2)
    return thresh

def read_plate(frame, bbox):
    """
    Extract plate text from a vehicle bounding box.
    bbox = [x1, y1, x2, y2]
    Returns plate string or None.
    """
    x1, y1, x2, y2 = bbox
    h, w = frame.shape[:2]

    # Look in bottom 40% of the vehicle bbox — plates are usually there
    plate_y1 = y1 + int((y2 - y1) * 0.6)
    crop = frame[max(0,plate_y1):min(h,y2), max(0,x1):min(w,x2)]

    if crop.size == 0:
        return None

    processed = preprocess_plate(crop)
    results   = reader.readtext(processed, detail=0, paragraph=False)

    for text in results:
        cleaned = text.upper().replace(" ", "").replace("-", "")
        matches = PLATE_PATTERN.findall(cleaned)
        if matches:
            plate = max(matches, key=len)  # longest valid token
            if len(plate) >= 4:
                return plate
    return None


def annotate_plate(frame, bbox, plate_text):
    """Draw plate text below the vehicle bounding box."""
    x1, y1, x2, y2 = bbox
    if plate_text:
        label = f"🔢 {plate_text}"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
        cv2.rectangle(frame, (x1, y2), (x1 + tw + 8, y2 + th + 8),
                      (20, 20, 20), -1)
        cv2.putText(frame, label, (x1 + 4, y2 + th + 2),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 229, 160), 2)
    return frame