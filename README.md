# SpeedWatch — Traffic Monitoring and Speed Violation Detection

A Flask-based traffic surveillance app that detects vehicles in uploaded video, estimates speed, flags speed violations, reads license plates, and streams annotated frames to a live web dashboard.

## Key Features

- Real-time vehicle detection with YOLOv8 (`yolov8n.pt`)
- Vehicle tracking and ID consistency using ByteTrack
- Speed estimation from frame displacement and calibration
- Speed violation thresholds for Cars, Motorcycles, Buses, and Trucks
- License plate recognition using EasyOCR
- Live dashboard showing annotated video, vehicle speed, and violations
- PDF and CSV report generation for violation summaries
- Violation snapshots saved to `violations/`

## Project Structure

- `app.py` — Flask + SocketIO backend for uploads, processing, dashboard streaming, and reports
- `detector.py` — `SpeedDetector` class with YOLO tracking, speed estimation, annotation, and violation detection
- `ocr_module.py` — license plate OCR and visualization utilities
- `report_gen.py` — PDF and CSV report creation for violations
- `templates/index.html` — browser dashboard UI
- `static/` — frontend JavaScript and CSS
- `uploads/` — uploaded video storage
- `violations/` — saved violation images and reports
- `yolov8n.pt` — YOLOv8 pretrained weights used by the detector
- `dataset/` — example dataset config for training custom YOLO models

## Requirements

Install dependencies with pip using the provided requirements file:

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

If you need GPU/MPS support for PyTorch, install `torch` with the appropriate platform-specific command.

## Setup

1. Activate the virtual environment:

```bash
source venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Confirm `yolov8n.pt` is present in the project root.

## Running the Application

Start the Flask server:

```bash
python app.py
```

The application listens on `http://127.0.0.1:5001/` by default. If port `5001` is already in use, the app will attempt the next available port.

## Usage

1. Open the dashboard in your browser: `http://127.0.0.1:5001/`
2. Upload a video file through the UI.
3. The backend processes video frames and streams annotated frames to the dashboard.
4. Speed violations are highlighted in real time.
5. Download a PDF report after processing completes.
6. Use the Stop button to interrupt processing early.

## Output

- Saved violation images in `violations/`
- PDF report output in `violations/report.pdf`
- CSV report generation via `report_gen.py`
- Detected license plate text included in violation records when available

## How It Works

The detection pipeline combines:

- YOLOv8 object detection and ByteTrack tracking
- Motion-based speed estimation calibrated to real-world distance
- ROI filtering and background motion checks
- Per-class speed limits and violation logic
- EasyOCR license plate recognition for detected vehicles

## Customization

Adjust detection and calibration settings in `detector.py`:

- `real_world_distance_m` — real-world reference distance for speed conversion
- `fps` — assumed frame rate of the input video
- `max_speed_kmh` — upper speed clamp
- `SPEED_LIMITS` — speed thresholds per vehicle class
- `roi_margin_y`, `motion_threshold`, and other preprocessing parameters

## Training a Custom Model

To train a custom YOLO model using the sample dataset config:

```bash
yolo detect train data=dataset/data.yaml model=yolov8n.pt epochs=50 imgsz=640 project=runs/train name=custom_run
```

Then use the best weights from `runs/train/<name>/weights/best.pt`, or replace `yolov8n.pt` in the project root.

## Notes

- Accurate speed estimation depends on good calibration, stable video fps, and camera perspective.
- OCR performance depends on plate visibility, image quality, and lighting.
- This project is meant as a demonstration and may require tuning for production use.

## Troubleshooting

- If the model fails to load, verify that `yolov8n.pt` exists in the project root.
- If OCR is slow or fails, ensure `easyocr` and `torch` are installed correctly.
- If the dashboard does not show video, confirm that the server is running and that the browser is connected to the correct port.

## License

This project is provided as-is for development and demonstration purposes.
# Traffic_Monitoring_and_Speed_Violation_Detection
# Traffic_Monitoring_and_Speed_Violation_Detection
