"""
=============================================================
  PiCam Studio — Raspberry Pi 5 Camera Web App
  Backend: Flask + Picamera2
=============================================================
  HOW TO RUN:
    1. pip install flask pillow numpy
    2. python app.py
    3. Open browser to http://<your-pi-ip>:5000
    4. If something is wrong, visit http://<your-pi-ip>:5000/debug
=============================================================
"""

import os
import io
import sys
import time
import threading
import traceback
from datetime import datetime

# ─── Safe Imports (check what's available) ───────────────────
# We check each dependency so the app can at least start and
# show you a useful error on the /debug page.

missing_packages = []

try:
    from flask import (
        Flask, render_template, Response, jsonify,
        send_from_directory, request
    )
except ImportError:
    missing_packages.append("flask")
    print("❌ Flask not installed. Run: pip install flask")
    sys.exit(1)

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    HAS_NUMPY = False
    missing_packages.append("numpy")
    print("⚠️  numpy not installed. Run: pip install numpy")

try:
    from PIL import Image
    HAS_PIL = True
except ImportError:
    HAS_PIL = False
    missing_packages.append("pillow")
    print("⚠️  Pillow not installed. Run: pip install pillow")

# Camera — this is the one most likely to fail
camera = None
camera_error = None
HAS_CAMERA = False

try:
    from picamera2 import Picamera2
    from picamera2.encoders import H264Encoder
    from picamera2.outputs import FfmpegOutput
    HAS_CAMERA = True
except ImportError as e:
    camera_error = f"Picamera2 not available: {e}"
    missing_packages.append("picamera2")
    print(f"⚠️  {camera_error}")


# ─── App Setup ───────────────────────────────────────────────
app = Flask(__name__)

MEDIA_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media")
PHOTOS_FOLDER = os.path.join(MEDIA_FOLDER, "photos")
VIDEOS_FOLDER = os.path.join(MEDIA_FOLDER, "videos")

os.makedirs(PHOTOS_FOLDER, exist_ok=True)
os.makedirs(VIDEOS_FOLDER, exist_ok=True)

# ─── Camera Setup ────────────────────────────────────────────
STREAM_WIDTH = 1280
STREAM_HEIGHT = 720

# ─── State Variables ─────────────────────────────────────────
flip_h = False
flip_v = False
is_recording = False
recording_lock = threading.Lock()
camera_lock = threading.Lock()
encoder = None
output = None


def init_camera():
    """Try to initialize the camera. Stores error if it fails."""
    global camera, camera_error

    if not HAS_CAMERA:
        return

    try:
        camera = Picamera2()
        config = camera.create_preview_configuration(
            main={"size": (STREAM_WIDTH, STREAM_HEIGHT), "format": "RGB888"}
        )
        camera.configure(config)
        camera.start()
        time.sleep(2)  # Let auto-exposure settle
        camera_error = None
        print("  ✅ Camera initialized successfully")
    except Exception as e:
        camera_error = f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
        camera = None
        print(f"  ❌ Camera init failed: {e}")
        traceback.print_exc()


init_camera()


# ─── Debug / Diagnostic Route ───────────────────────────────
@app.route("/debug")
def debug_page():
    """
    Visit this page to see what's working and what's broken.
    http://<your-pi-ip>:5000/debug
    """
    checks = {
        "Flask": "✅ OK",
        "NumPy": "✅ OK" if HAS_NUMPY else "❌ Not installed — run: pip install numpy",
        "Pillow (PIL)": "✅ OK" if HAS_PIL else "❌ Not installed — run: pip install pillow",
        "Picamera2 import": "✅ OK" if HAS_CAMERA else f"❌ {camera_error}",
        "Camera running": "✅ OK" if camera is not None else f"❌ {camera_error or 'Camera object is None'}",
        "Photos folder": f"✅ {PHOTOS_FOLDER}",
        "Videos folder": f"✅ {VIDEOS_FOLDER}",
        "Python version": sys.version,
    }

    # Try a test capture if camera is up
    if camera is not None:
        try:
            with camera_lock:
                test_frame = camera.capture_array()
            checks["Test capture"] = f"✅ OK — frame shape: {test_frame.shape}, dtype: {test_frame.dtype}"
        except Exception as e:
            checks["Test capture"] = f"❌ {type(e).__name__}: {e}"

    html = """
    <!DOCTYPE html>
    <html>
    <head><title>PiCam Debug</title>
    <style>
        body { font-family: monospace; background: #111; color: #eee; padding: 40px; }
        h1 { color: #BEFE2C; }
        .check { margin: 8px 0; padding: 10px; background: #1a1a2a; border-radius: 8px; }
        .label { color: #2CBEFE; font-weight: bold; }
        pre { white-space: pre-wrap; word-break: break-all; }
    </style>
    </head>
    <body>
    <h1>🔍 PiCam Studio — Diagnostics</h1>
    <p>If everything shows ✅ below, the app should work. Fix any ❌ items.</p>
    """

    for label, status in checks.items():
        html += f'<div class="check"><span class="label">{label}:</span> <pre>{status}</pre></div>'

    html += """
    <br>
    <p><a href="/" style="color: #FE2CBE;">← Back to PiCam Studio</a></p>
    </body></html>
    """
    return html


# ─── Page Route ──────────────────────────────────────────────
@app.route("/")
def index():
    """Serve the main single-page app."""
    try:
        return render_template("index.html")
    except Exception as e:
        return f"""
        <h1>Template Error</h1>
        <p>Could not load templates/index.html</p>
        <pre>{traceback.format_exc()}</pre>
        <p>Make sure the file exists at: {os.path.join(app.template_folder or 'templates', 'index.html')}</p>
        <p><a href="/debug">Go to debug page</a></p>
        """, 500


# ─── Stream Route ────────────────────────────────────────────
def generate_frames():
    """Generator that yields JPEG frames for the MJPEG stream."""
    while True:
        if camera is None:
            # Send a placeholder frame if camera isn't available
            yield (
                b"--frame\r\n"
                b"Content-Type: text/plain\r\n\r\n"
                b"Camera not available\r\n"
            )
            time.sleep(1)
            continue

        try:
            with camera_lock:
                frame = camera.capture_array()

            # Apply software flips with numpy
            if HAS_NUMPY:
                if flip_v:
                    frame = np.flipud(frame)
                if flip_h:
                    frame = np.fliplr(frame)

            # Encode as JPEG
            if HAS_PIL:
                img = Image.fromarray(frame)
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=80)
                jpeg_bytes = buf.getvalue()
            else:
                # Absolute fallback: raw bytes (won't display but won't crash)
                jpeg_bytes = frame.tobytes()

            yield (
                b"--frame\r\n"
                b"Content-Type: image/jpeg\r\n\r\n" +
                jpeg_bytes +
                b"\r\n"
            )

        except Exception as e:
            print(f"  ⚠️  Frame error: {e}")
            time.sleep(0.2)
            continue

        # ~30fps — increase for slower Pi (0.066 = ~15fps)
        time.sleep(0.033)


@app.route("/video_feed")
def video_feed():
    """MJPEG stream endpoint."""
    return Response(
        generate_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )


# ─── Transform Routes ───────────────────────────────────────
@app.route("/api/flip_h", methods=["POST"])
def toggle_flip_h():
    global flip_h
    flip_h = not flip_h
    return jsonify({"flip_h": flip_h, "flip_v": flip_v})


@app.route("/api/flip_v", methods=["POST"])
def toggle_flip_v():
    global flip_v
    flip_v = not flip_v
    return jsonify({"flip_h": flip_h, "flip_v": flip_v})


@app.route("/api/transforms", methods=["GET"])
def get_transforms():
    return jsonify({"flip_h": flip_h, "flip_v": flip_v})


# ─── Photo Capture ───────────────────────────────────────────
@app.route("/api/capture", methods=["POST"])
def capture_photo():
    if camera is None:
        return jsonify({"success": False, "error": "Camera not available. Visit /debug for details."}), 503

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"photo_{timestamp}.jpg"
    filepath = os.path.join(PHOTOS_FOLDER, filename)

    try:
        with camera_lock:
            frame = camera.capture_array()

        # Apply flips
        if HAS_NUMPY:
            if flip_v:
                frame = np.flipud(frame)
            if flip_h:
                frame = np.fliplr(frame)

        img = Image.fromarray(frame)
        img.save(filepath, format="JPEG", quality=95)

        print(f"  📸 Photo saved: {filename}")
        return jsonify({"success": True, "filename": filename})

    except Exception as e:
        error_msg = f"{type(e).__name__}: {e}"
        print(f"  ❌ Capture error: {error_msg}")
        traceback.print_exc()
        return jsonify({"success": False, "error": error_msg}), 500


# ─── Video Recording ────────────────────────────────────────
@app.route("/api/record/start", methods=["POST"])
def start_recording():
    global is_recording, encoder, output

    if camera is None:
        return jsonify({"success": False, "error": "Camera not available. Visit /debug for details."}), 503

    with recording_lock:
        if is_recording:
            return jsonify({"success": False, "error": "Already recording"}), 400

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"video_{timestamp}.mp4"
        filepath = os.path.join(VIDEOS_FOLDER, filename)

        try:
            encoder = H264Encoder(bitrate=10000000)
            output = FfmpegOutput(filepath)
            camera.start_encoder(encoder, output)
            is_recording = True
            print(f"  🔴 Recording started: {filename}")
            return jsonify({"success": True, "filename": filename})
        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            print(f"  ❌ Record start error: {error_msg}")
            traceback.print_exc()
            return jsonify({"success": False, "error": error_msg}), 500


@app.route("/api/record/stop", methods=["POST"])
def stop_recording():
    global is_recording, encoder, output

    with recording_lock:
        if not is_recording:
            return jsonify({"success": False, "error": "Not recording"}), 400

        try:
            camera.stop_encoder()
            is_recording = False
            encoder = None
            output = None
            print("  ⏹ Recording stopped")
            return jsonify({"success": True})
        except Exception as e:
            error_msg = f"{type(e).__name__}: {e}"
            print(f"  ❌ Record stop error: {error_msg}")
            traceback.print_exc()
            return jsonify({"success": False, "error": error_msg}), 500


@app.route("/api/record/status", methods=["GET"])
def recording_status():
    return jsonify({"is_recording": is_recording})


# ─── Library / Media Routes ─────────────────────────────────
@app.route("/api/media", methods=["GET"])
def list_media():
    try:
        photos = []
        for f in os.listdir(PHOTOS_FOLDER):
            if f.lower().endswith((".jpg", ".jpeg", ".png")):
                filepath = os.path.join(PHOTOS_FOLDER, f)
                photos.append({
                    "filename": f,
                    "type": "photo",
                    "size": os.path.getsize(filepath),
                    "created": os.path.getmtime(filepath)
                })

        videos = []
        for f in os.listdir(VIDEOS_FOLDER):
            if f.lower().endswith((".mp4", ".h264", ".avi")):
                filepath = os.path.join(VIDEOS_FOLDER, f)
                videos.append({
                    "filename": f,
                    "type": "video",
                    "size": os.path.getsize(filepath),
                    "created": os.path.getmtime(filepath)
                })

        photos.sort(key=lambda x: x["created"], reverse=True)
        videos.sort(key=lambda x: x["created"], reverse=True)

        return jsonify({"photos": photos, "videos": videos})

    except Exception as e:
        traceback.print_exc()
        return jsonify({"photos": [], "videos": [], "error": str(e)})


@app.route("/media/photos/<filename>")
def serve_photo(filename):
    return send_from_directory(PHOTOS_FOLDER, filename)


@app.route("/media/videos/<filename>")
def serve_video(filename):
    return send_from_directory(VIDEOS_FOLDER, filename)


@app.route("/api/media/delete", methods=["POST"])
def delete_media():
    data = request.get_json()
    if data is None:
        return jsonify({"success": False, "error": "No JSON body received"}), 400

    filename = data.get("filename", "")
    media_type = data.get("type", "")

    if "/" in filename or "\\" in filename or ".." in filename:
        return jsonify({"success": False, "error": "Invalid filename"}), 400

    if media_type == "photo":
        filepath = os.path.join(PHOTOS_FOLDER, filename)
    elif media_type == "video":
        filepath = os.path.join(VIDEOS_FOLDER, filename)
    else:
        return jsonify({"success": False, "error": "Invalid type"}), 400

    try:
        if os.path.exists(filepath):
            os.remove(filepath)
            return jsonify({"success": True})
        else:
            return jsonify({"success": False, "error": "File not found"}), 404
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500


# ═══════════════════════════════════════════════════════════════
#  START
# ═══════════════════════════════════════════════════════════════
if __name__ == "__main__":
    print()
    print("  🎥 PiCam Studio is running!")
    print(f"  Camera: {'✅ Ready' if camera else '❌ Not available'}")
    if missing_packages:
        print(f"  ⚠️  Missing packages: {', '.join(missing_packages)}")
        print(f"     Run: pip install {' '.join(missing_packages)}")
    print()
    print("  Open http://<your-pi-ip>:5000 in your browser")
    print("  Having issues? Visit http://<your-pi-ip>:5000/debug")
    print()

    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
