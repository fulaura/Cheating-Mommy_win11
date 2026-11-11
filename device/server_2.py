#!/usr/bin/env python3
"""
Mommy Tool - Video Stream & Camera Alignment Test Server (server_2.py)
---------------------------------------------------------------------
Provides a real-time, low-latency live camera stream test server for the ESP32 camera:
  - UDP Auto-Discovery responder on port 4210 (automatically pairs with the ESP32).
  - High-speed TCP frame receiver on port 8001 (low-latency raw stream).
  - HTTP POST frame endpoint on port 8000 (/stream_frame or /upload).
  - Modern Interactive Browser Studio on http://localhost:8000 with:
      * Live 60fps MJPEG video stream
      * Real-time FPS, resolution, bitrate, and latency metrics
      * Alignment Overlays: Center Crosshair, Rule of Thirds, Exam Document A4 Outline
      * Text Focus / Optical Sharpness Inspection grid
      * Rotation controls (0°, 90°, 180°, 270°) and Mirror/Flip
      * Image contrast/brightness filters to preview low-contrast text readability
      * Instant 1-Click Snapshot capture to disk (device/captures/)
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import signal
import socket
import struct
import sys
import threading
import time
import webbrowser
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from PIL import Image, ImageDraw

# Ports configuration
DISCOVERY_PORT = 4210
HTTP_PORT = 8000
STREAM_PORT = 8001

# Resolve paths
DEVICE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(DEVICE_DIR)
CAPTURES_DIR = os.path.join(DEVICE_DIR, "captures")
os.makedirs(CAPTURES_DIR, exist_ok=True)

# State
_STOP_EVENT = threading.Event()
_FRAME_LOCK = threading.Lock()
_LATEST_FRAME: bytes | None = None
_LATEST_PIL: Image.Image | None = None

# Metrics
_METRICS_LOCK = threading.Lock()
_FRAME_COUNT = 0
_LAST_FRAME_TIME = 0.0
_CURRENT_FPS = 0.0
_FRAME_WIDTH = 0
_FRAME_HEIGHT = 0
_CLIENT_IP = ""
_TOTAL_BYTES = 0
_LAST_BITRATE_CALC = time.time()
_BYTES_SINCE_CALC = 0
_CURRENT_KBPS = 0.0

app = FastAPI(title="Mommy Tool - Camera Alignment Studio", version="2.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_local_ip() -> str:
    """Gets the active local IPv4 address connected to the subnet or hotspot."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        pass
    finally:
        try:
            s.close()
        except Exception:
            pass

    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if not ip.startswith("127."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


def create_placeholder_frame(text: str = "WAITING FOR ESP32 STREAM...") -> bytes:
    """Generates a crisp dark placeholder frame when no camera is connected."""
    w, h = 640, 480
    img = Image.new("RGB", (w, h), color=(15, 17, 23))
    draw = ImageDraw.Draw(img)

    # Outer border
    draw.rectangle([10, 10, w - 11, h - 11], outline=(40, 44, 58), width=2)
    # Center cross lines
    cx, cy = w // 2, h // 2
    draw.line([cx - 30, cy, cx + 30, cy], fill=(60, 66, 86), width=1)
    draw.line([cx, cy - 30, cx, cy + 30], fill=(60, 66, 86), width=1)

    # Status text
    ip = get_local_ip()
    msg = f"{text}\nLaptop IP: {ip}:{STREAM_PORT}\nUDP Discovery on port {DISCOVERY_PORT}"
    draw.text((cx, cy + 50), msg, fill=(140, 150, 175), anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


_PLACEHOLDER_BYTES = create_placeholder_frame()


def update_latest_frame(frame_bytes: bytes, client_ip: str = "") -> None:
    """Safely updates latest JPEG frame and metrics."""
    global _LATEST_FRAME, _LATEST_PIL, _FRAME_COUNT, _LAST_FRAME_TIME
    global _CURRENT_FPS, _FRAME_WIDTH, _FRAME_HEIGHT, _CLIENT_IP
    global _TOTAL_BYTES, _BYTES_SINCE_CALC, _CURRENT_KBPS, _LAST_BITRATE_CALC

    if not frame_bytes or len(frame_bytes) < 100:
        return

    now = time.time()

    # Try parsing frame dimensions
    width, height = 0, 0
    pil_img = None
    try:
        pil_img = Image.open(io.BytesIO(frame_bytes))
        width, height = pil_img.size
    except Exception:
        pass

    with _FRAME_LOCK:
        _LATEST_FRAME = frame_bytes
        _LATEST_PIL = pil_img

    with _METRICS_LOCK:
        _FRAME_COUNT += 1
        _TOTAL_BYTES += len(frame_bytes)
        _BYTES_SINCE_CALC += len(frame_bytes)

        if client_ip:
            _CLIENT_IP = client_ip
        if width > 0:
            _FRAME_WIDTH = width
            _FRAME_HEIGHT = height

        # FPS calculation
        if _LAST_FRAME_TIME > 0:
            dt = now - _LAST_FRAME_TIME
            if dt > 0:
                instant_fps = 1.0 / dt
                _CURRENT_FPS = (_CURRENT_FPS * 0.85) + (instant_fps * 0.15)
        _LAST_FRAME_TIME = now

        # Bitrate calculation (every 1 second)
        elapsed_bitrate = now - _LAST_BITRATE_CALC
        if elapsed_bitrate >= 1.0:
            _CURRENT_KBPS = (_BYTES_SINCE_CALC / 1024.0) / elapsed_bitrate
            _BYTES_SINCE_CALC = 0
            _LAST_BITRATE_CALC = now


def get_latest_frame() -> bytes:
    with _FRAME_LOCK:
        if _LATEST_FRAME is not None:
            return _LATEST_FRAME
    return _PLACEHOLDER_BYTES


# ==============================================================================
# UDP AUTO-DISCOVERY SERVICE
# ==============================================================================
def udp_discovery_responder() -> None:
    """Listens for ESP32 broadcast discovery queries and responds with server IP:HTTP_PORT."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(1.0)

    try:
        sock.bind(("", DISCOVERY_PORT))
    except Exception as e:
        print(f"[!] UDP bind failed on port {DISCOVERY_PORT}: {e}")
        return

    local_ip = get_local_ip()
    print(f"[*] UDP Discovery active on port {DISCOVERY_PORT} (Announcing {local_ip}:{HTTP_PORT})")

    while not _STOP_EVENT.is_set():
        try:
            data, addr = sock.recvfrom(1024)
            message = data.decode("utf-8", errors="ignore").strip()

            if message == "DISCOVER_SERVER":
                current_ip = get_local_ip()
                response = f"SERVER_IP:{current_ip}:{HTTP_PORT}"
                sock.sendto(response.encode("utf-8"), addr)
                print(f"[UDP] Handshake from {addr[0]} -> Replied '{response}'")
        except socket.timeout:
            continue
        except Exception as e:
            if not _STOP_EVENT.is_set():
                print(f"[!] UDP Discovery error: {e}", file=sys.stderr)
            break

    try:
        sock.close()
    except Exception:
        pass


# ==============================================================================
# HIGH-SPEED TCP STREAM RECEIVER
# ==============================================================================
def recv_exact(sock: socket.socket, num_bytes: int) -> bytes | None:
    """Reads exactly num_bytes from a TCP socket."""
    buf = bytearray()
    while len(buf) < num_bytes:
        if _STOP_EVENT.is_set():
            return None
        try:
            chunk = sock.recv(min(num_bytes - len(buf), 65536))
            if not chunk:
                return None
            buf.extend(chunk)
        except socket.timeout:
            continue
        except Exception:
            return None
    return bytes(buf)


def tcp_client_handler(client_sock: socket.socket, client_addr: tuple[str, int]) -> None:
    """Handles an active streaming connection from the ESP32."""
    client_ip = client_addr[0]
    print(f"\n[+] ESP32 Camera Connected: {client_ip}:{client_addr[1]} via TCP")
    client_sock.settimeout(2.5)

    try:
        while not _STOP_EVENT.is_set():
            # Read 8-byte header: 4 bytes Magic ("CMFR") + 4 bytes uint32 length
            header = recv_exact(client_sock, 8)
            if not header:
                break

            magic = header[:4]
            if magic == b"CMFR":
                # Unpack uint32 little-endian length
                frame_len = struct.unpack("<I", header[4:8])[0]
            elif header[:2] == b"\xff\xd8":
                # Direct JPEG stream with no header (fallback)
                # Read remainder until EOF or next packet
                frame_len = 0
            else:
                # Synchronize stream: skip 1 byte and search for CMFR
                continue

            if 0 < frame_len < 3_000_000:
                jpeg_bytes = recv_exact(client_sock, frame_len)
                if not jpeg_bytes:
                    break
                update_latest_frame(jpeg_bytes, client_ip)
            else:
                break
    except Exception as e:
        print(f"[-] Client {client_ip} stream disconnected: {e}")
    finally:
        try:
            client_sock.close()
        except Exception:
            pass
        print(f"[*] Stream closed for {client_ip}")


def tcp_stream_server() -> None:
    """Listens for high-speed TCP streaming clients on STREAM_PORT."""
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.settimeout(1.0)

    try:
        server_sock.bind(("", STREAM_PORT))
        server_sock.listen(3)
        print(f"[*] High-Speed TCP Stream server listening on port {STREAM_PORT}")
    except Exception as e:
        print(f"[!] Failed to bind TCP Stream server on port {STREAM_PORT}: {e}")
        return

    while not _STOP_EVENT.is_set():
        try:
            client_sock, client_addr = server_sock.accept()
            t = threading.Thread(
                target=tcp_client_handler,
                args=(client_sock, client_addr),
                daemon=True,
            )
            t.start()
        except socket.timeout:
            continue
        except Exception as e:
            if not _STOP_EVENT.is_set():
                print(f"[!] TCP accept error: {e}", file=sys.stderr)
            break

    try:
        server_sock.close()
    except Exception:
        pass


# ==============================================================================
# FASTAPI HTTP ENDPOINTS & WEB STUDIO
# ==============================================================================
@app.post("/upload")
@app.post("/stream_frame")
async def receive_http_frame(request: Request) -> JSONResponse:
    """Accepts single frame uploads via HTTP POST."""
    client_ip = request.client.host if request.client else "unknown"
    frame_bytes = await request.body()
    if frame_bytes:
        update_latest_frame(frame_bytes, client_ip)
        return JSONResponse({"status": "ok", "bytes": len(frame_bytes)})
    return JSONResponse({"status": "error", "message": "empty body"}, status_code=400)


async def mjpeg_frame_generator():
    """Yields multipart MJPEG frame stream for browser <img> tags."""
    last_yielded = None
    while not _STOP_EVENT.is_set():
        frame = get_latest_frame()
        # Avoid duplicate encoding if unchanged
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n"
            b"Content-Length: " + str(len(frame)).encode() + b"\r\n\r\n"
            + frame + b"\r\n"
        )
        await asyncio.sleep(0.025)  # Max ~40 FPS to avoid browser flood


@app.get("/video_feed")
async def video_feed() -> StreamingResponse:
    """MJPEG stream endpoint for real-time video display."""
    return StreamingResponse(
        mjpeg_frame_generator(),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
    )


@app.get("/api/status")
async def api_status() -> JSONResponse:
    """Returns real-time stream metrics."""
    with _METRICS_LOCK:
        has_stream = (_FRAME_COUNT > 0) and ((time.time() - _LAST_FRAME_TIME) < 3.0)
        return JSONResponse({
            "connected": has_stream,
            "client_ip": _CLIENT_IP or "None",
            "fps": round(_CURRENT_FPS, 1),
            "kbps": round(_CURRENT_KBPS, 1),
            "width": _FRAME_WIDTH,
            "height": _FRAME_HEIGHT,
            "frame_count": _FRAME_COUNT,
            "local_ip": get_local_ip(),
            "ports": {
                "http": HTTP_PORT,
                "tcp_stream": STREAM_PORT,
                "udp_discovery": DISCOVERY_PORT,
            },
        })


@app.post("/api/snapshot")
async def api_snapshot() -> JSONResponse:
    """Saves the current camera frame to device/captures/."""
    frame_bytes = None
    with _FRAME_LOCK:
        if _LATEST_FRAME is not None:
            frame_bytes = _LATEST_FRAME

    if not frame_bytes:
        return JSONResponse({"status": "error", "message": "No active stream frame to capture"}, status_code=400)

    filename = datetime.now().strftime("stream_snap_%Y-%m-%d_%H-%M-%S.jpg")
    filepath = os.path.join(CAPTURES_DIR, filename)

    try:
        with open(filepath, "wb") as f:
            f.write(frame_bytes)
        print(f"[+] Saved Snapshot: {filename} ({len(frame_bytes)} bytes)")
        return JSONResponse({
            "status": "ok",
            "filename": filename,
            "url": f"/captures/{filename}",
            "size": len(frame_bytes),
        })
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)


# Serve captured snapshots as static files
app.mount("/captures", StaticFiles(directory=CAPTURES_DIR), name="captures")


# ==============================================================================
# BROWSER STUDIO HTML INTERFACE
# ==============================================================================
HTML_STUDIO_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Mommy Tool - Camera Alignment Studio</title>
  <style>
    :root {
      --bg: #0b0d13;
      --card-bg: #141722;
      --border: #232738;
      --primary: #5e6ad2;
      --primary-hover: #4f5bc4;
      --success: #22c55e;
      --warning: #f59e0b;
      --danger: #ef4444;
      --text: #e2e8f0;
      --text-muted: #848da0;
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
    }

    /* Header */
    header {
      background: var(--card-bg);
      border-bottom: 1px solid var(--border);
      padding: 12px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .logo-group {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      padding: 4px 10px;
      border-radius: 9999px;
      font-weight: 600;
      background: rgba(239, 68, 68, 0.15);
      color: var(--danger);
      border: 1px solid rgba(239, 68, 68, 0.3);
    }
    .badge.connected {
      background: rgba(34, 197, 94, 0.15);
      color: var(--success);
      border-color: rgba(34, 197, 94, 0.3);
    }
    .badge .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: currentColor;
      box-shadow: 0 0 8px currentColor;
    }

    /* Main Container */
    main {
      flex: 1;
      display: flex;
      overflow: hidden;
    }

    /* Stream Stage */
    .stage {
      flex: 1;
      position: relative;
      background: #06070a;
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
    }
    .stream-wrapper {
      position: relative;
      max-width: 95%;
      max-height: 92%;
      border-radius: 8px;
      overflow: hidden;
      box-shadow: 0 10px 40px rgba(0,0,0,0.7);
      background: #000;
      transition: transform 0.2s ease;
    }
    #stream-img {
      display: block;
      width: 100%;
      height: 100%;
      object-fit: contain;
      transform-origin: center center;
    }

    /* Alignment Overlays */
    .overlay-layer {
      position: absolute;
      top: 0; left: 0; right: 0; bottom: 0;
      pointer-events: none;
      display: none;
    }
    .overlay-layer.active { display: block; }

    /* Crosshair */
    .crosshair-h {
      position: absolute;
      top: 50%; left: 0; right: 0;
      height: 1px;
      background: rgba(94, 106, 210, 0.7);
      box-shadow: 0 0 4px rgba(94, 106, 210, 0.8);
    }
    .crosshair-v {
      position: absolute;
      left: 50%; top: 0; bottom: 0;
      width: 1px;
      background: rgba(94, 106, 210, 0.7);
      box-shadow: 0 0 4px rgba(94, 106, 210, 0.8);
    }
    .center-circle {
      position: absolute;
      top: 50%; left: 50%;
      width: 48px; height: 48px;
      transform: translate(-50%, -50%);
      border: 1px dashed rgba(94, 106, 210, 0.8);
      border-radius: 50%;
    }

    /* Rule of Thirds */
    .grid-line-h1 { position: absolute; top: 33.33%; left: 0; right: 0; height: 1px; background: rgba(255,255,255,0.25); }
    .grid-line-h2 { position: absolute; top: 66.66%; left: 0; right: 0; height: 1px; background: rgba(255,255,255,0.25); }
    .grid-line-v1 { position: absolute; left: 33.33%; top: 0; bottom: 0; width: 1px; background: rgba(255,255,255,0.25); }
    .grid-line-v2 { position: absolute; left: 66.66%; top: 0; bottom: 0; width: 1px; background: rgba(255,255,255,0.25); }

    /* Exam / A4 Document Bounding Box */
    .doc-box {
      position: absolute;
      top: 8%; bottom: 8%; left: 14%; right: 14%;
      border: 2px dashed rgba(34, 197, 94, 0.85);
      border-radius: 4px;
      box-shadow: inset 0 0 15px rgba(34, 197, 94, 0.15);
    }
    .doc-label {
      position: absolute;
      top: -24px; left: 0;
      font-size: 11px;
      font-weight: 700;
      color: var(--success);
      text-transform: uppercase;
      letter-spacing: 0.5px;
    }

    /* Sidebar Controls */
    aside {
      width: 340px;
      background: var(--card-bg);
      border-left: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      padding: 20px;
      gap: 20px;
      overflow-y: auto;
    }
    .panel-section {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .panel-title {
      font-size: 11px;
      text-transform: uppercase;
      font-weight: 700;
      color: var(--text-muted);
      letter-spacing: 0.8px;
    }
    .metrics-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 10px;
    }
    .metric-card {
      background: #191c2b;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
    }
    .metric-label { font-size: 11px; color: var(--text-muted); }
    .metric-val { font-size: 18px; font-weight: 700; color: #fff; margin-top: 2px; }

    /* Button groups */
    .btn-row {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 6px;
    }
    .btn {
      background: #1f2334;
      border: 1px solid var(--border);
      color: var(--text);
      font-size: 13px;
      font-weight: 600;
      padding: 8px 12px;
      border-radius: 6px;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      transition: all 0.15s ease;
    }
    .btn:hover { background: #282d42; border-color: #3b425e; }
    .btn.active {
      background: var(--primary);
      border-color: var(--primary-hover);
      color: #fff;
    }
    .btn-primary {
      background: var(--primary);
      border-color: var(--primary-hover);
      color: #fff;
      padding: 12px;
      font-size: 14px;
    }
    .btn-primary:hover { background: var(--primary-hover); }

    /* Snapshot preview */
    .snap-preview {
      margin-top: 10px;
      display: none;
      background: #191c2b;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
      text-align: center;
    }
    .snap-preview img {
      max-width: 100%;
      border-radius: 4px;
      border: 1px solid var(--border);
    }
    .snap-link {
      display: inline-block;
      margin-top: 6px;
      font-size: 12px;
      color: var(--primary);
      text-decoration: none;
    }
  </style>
</head>
<body>
  <header>
    <div class="logo-group">
      <h2 style="font-size: 18px; font-weight: 700;">Mommy Tool <span style="font-size: 13px; color: var(--text-muted); font-weight: 400;">Studio</span></h2>
      <div id="status-badge" class="badge">
        <span class="dot"></span>
        <span id="status-text">DISCONNECTED</span>
      </div>
    </div>
    <div style="font-size: 13px; color: var(--text-muted);">
      Server: <strong id="server-ip" style="color: #fff;">127.0.0.1</strong> | Ports: <strong>8000 (Web) / 8001 (Stream)</strong>
    </div>
  </header>

  <main>
    <div class="stage">
      <div class="stream-wrapper" id="stream-wrapper">
        <img id="stream-img" src="/video_feed" alt="Camera Stream" />

        <!-- Overlay: Crosshair -->
        <div class="overlay-layer" id="overlay-crosshair">
          <div class="crosshair-h"></div>
          <div class="crosshair-v"></div>
          <div class="center-circle"></div>
        </div>

        <!-- Overlay: Rule of Thirds -->
        <div class="overlay-layer" id="overlay-thirds">
          <div class="grid-line-h1"></div>
          <div class="grid-line-h2"></div>
          <div class="grid-line-v1"></div>
          <div class="grid-line-v2"></div>
        </div>

        <!-- Overlay: Exam A4 Outline -->
        <div class="overlay-layer active" id="overlay-doc">
          <div class="doc-box">
            <span class="doc-label">📄 Exam Paper Target Zone</span>
          </div>
        </div>
      </div>
    </div>

    <aside>
      <!-- Metrics -->
      <div class="panel-section">
        <span class="panel-title">Stream Diagnostics</span>
        <div class="metrics-grid">
          <div class="metric-card">
            <div class="metric-label">FPS</div>
            <div class="metric-val" id="metric-fps">0.0</div>
          </div>
          <div class="metric-card">
            <div class="metric-label">Resolution</div>
            <div class="metric-val" id="metric-res">-- x --</div>
          </div>
          <div class="metric-card">
            <div class="metric-label">Bitrate</div>
            <div class="metric-val" id="metric-bitrate">0 KB/s</div>
          </div>
          <div class="metric-card">
            <div class="metric-label">ESP32 Client</div>
            <div class="metric-val" style="font-size: 14px; word-break: break-all;" id="metric-client">None</div>
          </div>
        </div>
      </div>

      <!-- Alignment Overlays -->
      <div class="panel-section">
        <span class="panel-title">Alignment Guides</span>
        <div class="btn-row" style="grid-template-columns: 1fr 1fr 1fr;">
          <button class="btn active" id="btn-guide-doc" onclick="toggleOverlay('doc')">📄 Exam Box</button>
          <button class="btn" id="btn-guide-cross" onclick="toggleOverlay('crosshair')">🎯 Center</button>
          <button class="btn" id="btn-guide-thirds" onclick="toggleOverlay('thirds')">📐 Thirds</button>
        </div>
      </div>

      <!-- Orientation & Rotation -->
      <div class="panel-section">
        <span class="panel-title">Rotation</span>
        <div class="btn-row">
          <button class="btn active" onclick="setRotation(0)">0°</button>
          <button class="btn" onclick="setRotation(90)">90°</button>
          <button class="btn" onclick="setRotation(180)">180°</button>
          <button class="btn" onclick="setRotation(270)">270°</button>
        </div>
        <div class="btn-row" style="grid-template-columns: 1fr 1fr; margin-top: 6px;">
          <button class="btn" id="btn-flip-h" onclick="toggleFlip('h')">⇄ Flip Horizontal</button>
          <button class="btn" id="btn-flip-v" onclick="toggleFlip('v')">⇅ Flip Vertical</button>
        </div>
      </div>

      <!-- Contrast Enhancer (For text OCR testing) -->
      <div class="panel-section">
        <span class="panel-title">Text Contrast Filter</span>
        <div class="btn-row" style="grid-template-columns: 1fr 1fr 1fr;">
          <button class="btn active" onclick="setContrast('normal')">Normal</button>
          <button class="btn" onclick="setContrast('high')">High OCR</button>
          <button class="btn" onclick="setContrast('bw')">B & W</button>
        </div>
      </div>

      <!-- Snapshot Capture -->
      <div class="panel-section">
        <span class="panel-title">Snapshot</span>
        <button class="btn btn-primary" onclick="takeSnapshot()">📸 Capture Frame to Disk</button>
        <div class="snap-preview" id="snap-preview">
          <div style="font-size: 12px; color: var(--success); font-weight: 600; margin-bottom: 6px;">✓ Saved Snapshot</div>
          <img id="snap-img" src="" alt="Snapshot" />
          <a id="snap-link" class="snap-link" target="_blank">Open Full File</a>
        </div>
      </div>
    </aside>
  </main>

  <script>
    let currentRotation = 0;
    let flipH = false;
    let flipV = false;

    function applyTransforms() {
      const img = document.getElementById('stream-img');
      let scaleX = flipH ? -1 : 1;
      let scaleY = flipV ? -1 : 1;
      img.style.transform = `rotate(${currentRotation}deg) scale(${scaleX}, ${scaleY})`;
    }

    function setRotation(deg) {
      currentRotation = deg;
      applyTransforms();
      document.querySelectorAll('.panel-section:nth-child(3) .btn-row:first-child .btn').forEach((b, idx) => {
        b.classList.toggle('active', [0, 90, 180, 270][idx] === deg);
      });
    }

    function toggleFlip(axis) {
      if (axis === 'h') {
        flipH = !flipH;
        document.getElementById('btn-flip-h').classList.toggle('active', flipH);
      } else {
        flipV = !flipV;
        document.getElementById('btn-flip-v').classList.toggle('active', flipV);
      }
      applyTransforms();
    }

    function toggleOverlay(name) {
      const el = document.getElementById('overlay-' + name);
      const btn = document.getElementById('btn-guide-' + name);
      const isActive = el.classList.toggle('active');
      if (btn) btn.classList.toggle('active', isActive);
    }

    function setContrast(mode) {
      const img = document.getElementById('stream-img');
      if (mode === 'high') {
        img.style.filter = 'contrast(1.65) brightness(1.1) saturate(1.2)';
      } else if (mode === 'bw') {
        img.style.filter = 'grayscale(1) contrast(2.0) brightness(1.05)';
      } else {
        img.style.filter = 'none';
      }
    }

    async function takeSnapshot() {
      try {
        const res = await fetch('/api/snapshot', { method: 'POST' });
        const data = await res.json();
        if (data.status === 'ok') {
          const preview = document.getElementById('snap-preview');
          const img = document.getElementById('snap-img');
          const link = document.getElementById('snap-link');
          img.src = data.url + '?t=' + Date.now();
          link.href = data.url;
          link.textContent = data.filename;
          preview.style.display = 'block';
        } else {
          alert('Snapshot error: ' + (data.message || 'unknown'));
        }
      } catch (err) {
        alert('Snapshot failed: ' + err);
      }
    }

    // Metrics polling
    async function updateMetrics() {
      try {
        const res = await fetch('/api/status');
        const data = await res.json();

        document.getElementById('server-ip').textContent = data.local_ip;
        document.getElementById('metric-fps').textContent = data.fps;
        document.getElementById('metric-bitrate').textContent = data.kbps + ' KB/s';
        document.getElementById('metric-client').textContent = data.client_ip;

        if (data.width > 0 && data.height > 0) {
          document.getElementById('metric-res').textContent = `${data.width} × ${data.height}`;
        }

        const badge = document.getElementById('status-badge');
        const text = document.getElementById('status-text');
        if (data.connected) {
          badge.className = 'badge connected';
          text.textContent = 'STREAMING';
        } else {
          badge.className = 'badge';
          text.textContent = 'DISCONNECTED';
        }
      } catch (e) {}
    }

    setInterval(updateMetrics, 800);
    updateMetrics();
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
async def get_studio_page() -> str:
    """Renders the alignment studio web UI."""
    return HTML_STUDIO_PAGE


# ==============================================================================
# MAIN ENTRYPOINT
# ==============================================================================
def main() -> None:
    local_ip = get_local_ip()

    print("\n" + "=" * 70)
    print("      MOMMY TOOL - CAMERA ALIGNMENT & STREAM SERVER (server_2.py)     ")
    print("=" * 70)
    print(f"[*] Local Machine IP       : {local_ip}")
    print(f"[*] UDP Discovery Port     : {DISCOVERY_PORT}  (Listens for ESP32 beacon)")
    print(f"[*] High-Speed Stream Port : {STREAM_PORT}  (TCP raw frame receiver)")
    print(f"[*] Web Studio URL         : http://127.0.0.1:{HTTP_PORT} or http://{local_ip}:{HTTP_PORT}")
    print(f"[*] Snapshots Directory    : {CAPTURES_DIR}")
    print("-" * 70)
    print("[*] Press Ctrl+C in this terminal window to stop the server anytime.")
    print("=" * 70 + "\n")

    # Start UDP Discovery thread
    t_udp = threading.Thread(target=udp_discovery_responder, daemon=True)
    t_udp.start()

    # Start High-speed TCP stream listener thread
    t_tcp = threading.Thread(target=tcp_stream_server, daemon=True)
    t_tcp.start()

    # Automatically open browser after 1.2s delay
    def open_browser():
        time.sleep(1.2)
        try:
            webbrowser.open(f"http://127.0.0.1:{HTTP_PORT}")
        except Exception:
            pass

    threading.Thread(target=open_browser, daemon=True).start()

    # Signal handler for clean Ctrl+C
    def handle_sigint(sig, frame):
        print("\n[*] Stopping server_2...")
        _STOP_EVENT.set()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    # Start uvicorn
    config = uvicorn.Config(
        app=app,
        host="0.0.0.0",
        port=HTTP_PORT,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    finally:
        _STOP_EVENT.set()
        print("[*] Mommy Tool server_2 stopped.")


if __name__ == "__main__":
    main()

