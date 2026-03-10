# 🎥 PiCam-Studio

A modern camera web app for Raspberry Pi 5 with Picamera2.

## Important! ## Project Structure
1. You will have to make directories templates and media/photos and video
```
PiCam-Studio/
├── app.py                  # Flask backend (camera, API routes)
├── templates/
│   └── index.html          # Frontend (HTML + CSS + JS, all-in-one)
├── media/                  # Auto-created when you capture
│   ├── photos/             # Saved JPG photos
│   └── videos/             # Saved MP4 videos
└── README.md               # You are here
```


## Features

- **Live MJPEG stream** in the browser
- **Photo capture** (saved as JPG)
- **Video recording** (saved as MP4 via H264 + FFmpeg)
- **Horizontal & Vertical flip** (toggle on/off)
- **Library page** — browse, view, download, and delete your media
- **Lightbox viewer** — click any photo/video to view full-screen
- **Responsive** — works on desktop, tablet, and phone
- **Toast notifications** — instant feedback on actions

## Requirements

- Raspberry Pi 5 (or 4) with camera module connected
- Raspberry Pi OS (Bookworm recommended)
- Python 3.11+
- Picamera2 (pre-installed on Pi OS)
- Flask
- Pillow (PIL)
- FFmpeg (for video recording)

## Quick Setup


# 1. Make sure your camera works
$ rpicam-hello   # Should show a brief preview window

# 2. Install dependencies
$ sudo apt install python3-venv python3-pip
$ python3 -m venv .pyvenv
$ source .pyvenv/bin/activate
$ pip install flask pillow numpy

# 3. Make sure FFmpeg is installed (usually pre-installed)
$ sudo apt install ffmpeg -y

# 4. Clone or copy this project folder to your Pi

# 5. Run the app
$ cd PiCam-Studio
$ python3 app.py

# 6. Open your browser
# On the Pi:    http://localhost:5000
# From another device on the same network:
#               http://<your-pi-ip>:5000
```

To find your Pi's IP address:
$ ifconfig
$ ip -c a

## Customization Guide

### Changing Colors

Open `templates/index.html` and find the `:root` CSS variables at the top:

```css
:root {
    --lime:    #BEFE2C;    /* Change to any color */
    --cyan:    #2CBEFE;    /* Change to any color */
    --pink:    #FE2CBE;    /* Change to any color */
    --bg-dark: #0A0A0F;    /* Main background */
    /* ... more variables ... */
}
```

### Changing Fonts

Find the Google Fonts `<link>` tag in the `<head>` and the `--font-main` / `--font-mono` variables:

```css
--font-main: 'Outfit', sans-serif;      /* Body text */
--font-mono: 'JetBrains Mono', monospace; /* Code/numbers */
```

### Changing Stream Resolution

In `app.py`, adjust these values:

```python
STREAM_WIDTH = 1280    # Lower = smoother stream
STREAM_HEIGHT = 720    # Higher = better quality
```

### Changing Video Bitrate

In `app.py`, in the `start_recording()` function:

```python
encoder = H264Encoder(bitrate=10000000)  # 10 Mbps
# Try 5000000 for smaller files, 15000000 for higher quality
```

### Changing Photo Resolution

By default, photos use the stream resolution. For full-res photos, uncomment the alternative capture method in `app.py`:

```python
# Uncomment these lines in capture_photo():
# still_config = camera.create_still_configuration()
# camera.switch_mode_and_capture_file(still_config, filepath)
```

Note: Full-res capture briefly pauses the stream.

### Changing the Media Storage Path

In `app.py`:

```python
MEDIA_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "media")
# Change to any path, e.g.:
# MEDIA_FOLDER = "/home/pi/Pictures/picam"
```

### Adding the App to Startup (Auto-run on boot)

Create a systemd service:


$ sudo nano /etc/systemd/system/picam-studio.service


Paste this (adjust paths as needed):

```ini
[Unit]
Description=PiCam Studio
After=network.target

[Service]
ExecStart=/usr/bin/python3 /home/pi/pi-cam-app/app.py
WorkingDirectory=/home/pi/pi-cam-app
User=pi
Restart=always

[Install]
WantedBy=multi-user.target
```

Then enable it:


$ sudo systemctl enable picam-studio
$ sudo systemctl start picam-studio



## Troubleshooting

| Problem | Solution |
|---------|----------|
| Camera not detected | Run `rpicam-hello` to test. Check ribbon cable connection. |
| Stream is laggy | Lower `STREAM_WIDTH`/`STREAM_HEIGHT` in `app.py` |
| Videos won't play in browser | Make sure FFmpeg is installed: `sudo apt install ffmpeg` |
| Can't access from other devices | Check firewall, make sure you're on the same network |
| "Address already in use" error | Another instance is running. Kill it: `pkill -f app.py` |


## License

Do whatever you want with this. Have fun! 
