from flask import Flask, render_template, Response, jsonify, request
from flask_socketio import SocketIO, emit
import cv2, base64, threading, os, json, errno
import numpy as np
from detector import SpeedDetector

from report_gen import generate_pdf, generate_csv
from flask import send_file
import json

app = Flask(__name__)
socketio = SocketIO(app, cors_allowed_origins="*")

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs("violations", exist_ok=True)

detector_instance = None
processing_thread = None

# ── Stop flag ──────────────────────────────────────────────────────
stop_event = threading.Event()

def run_detection(video_path):
    stop_event.clear()  # Reset stop flag before starting

    detector = SpeedDetector(video_path, real_world_distance_m=10.0, fps=25, max_speed_kmh=120.0)
    frame_id = 0

    while detector.cap.isOpened():

        # Check if stop was requested
        if stop_event.is_set():
            print("[INFO] Detection stopped by user.")
            detector.cap.release()
            socketio.emit("stopped", {"message": "Detection stopped by user"})
            return

        ret, frame = detector.cap.read()
        if not ret:
            break
        frame, detections = detector.process_frame(frame, frame_id)
        frame_id += 1

        # Send frame to browser via WebSocket
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
        b64 = base64.b64encode(buf).decode("utf-8")

        # Convert detections to JSON-serializable native Python types
        def to_plain(o):
            if isinstance(o, dict):
                return {k: to_plain(v) for k, v in o.items()}
            if isinstance(o, list):
                return [to_plain(v) for v in o]
            if isinstance(o, (np.integer,)):
                return int(o)
            if isinstance(o, (np.floating,)):
                return float(o)
            if isinstance(o, (np.bool_,)):
                return bool(o)
            return o

        serial_dets = to_plain(detections)
        socketio.emit("frame", {"image": b64, "detections": serial_dets})

        # Save violation snapshots
        for d in detections:
            if d["violated"]:
                x1, y1, x2, y2 = d["bbox"]
                snap = frame[max(0, y1-10):y2+10, max(0, x1-10):x2+10]
                cv2.imwrite(f"violations/vio_{d['id']}_{frame_id}.jpg", snap)

    detector.cap.release()
    socketio.emit("done", {"total_violations": len(detector.violations)})


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/upload", methods=["POST"])
def upload():
    f = request.files["video"]
    path = os.path.join(UPLOAD_FOLDER, f.filename)
    f.save(path)
    thread = threading.Thread(target=run_detection, args=(path,), daemon=True)
    thread.start()
    return jsonify({"status": "started", "file": f.filename})


# ── Stop route ─────────────────────────────────────────────────────
@app.route('/stop', methods=['POST'])
def stop():
    stop_event.set()
    return {"status": "stopped"}


@app.route("/violations")
def get_violations():
    files = os.listdir("violations")
    return jsonify({"count": len(files), "files": files})


@app.route("/generate_report", methods=["POST"])
def generate_report():
    data = request.get_json()
    violations = data.get("violations", [])
    path = generate_pdf(violations)
    return send_file(path, as_attachment=True, download_name="violation_report.pdf")


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5001))
    while True:
        try:
            print(f"[INFO] Starting server on port {port}...")
            socketio.run(app, debug=True, port=port)
            break
        except OSError as e:
            if getattr(e, 'errno', None) == errno.EADDRINUSE:
                print(f"[WARN] Port {port} is in use. Trying port {port + 1}...")
                port += 1
                continue
            raise