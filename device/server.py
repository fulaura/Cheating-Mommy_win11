from __future__ import annotations

import asyncio
import io
import json
import os
import signal
import socket
import sys
import threading
import time
from datetime import datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.requests import ClientDisconnect
from starlette.responses import Response
import uvicorn
from PIL import Image, ImageEnhance, ImageOps

# Ensure project root is in sys.path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.config import get_base_dir, load_config
from core.credentials import load_credentials
from server.engine import get_ai_setting, get_effective_ai_mode_and_url, solve_device_query

DISCOVERY_PORT = 4210
HTTP_PORT = 8000

app = FastAPI(title="Mommy Tool", description="ESP32 Haptic Exam Assistant Device Server")


@app.exception_handler(ClientDisconnect)
async def client_disconnect_handler(request: Request, exc: ClientDisconnect):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [!] Client disconnected prematurely during upload.", file=sys.stderr)
    return Response(status_code=499)

# Session state
_STOP_EVENT = threading.Event()
_SESSION_START_TIME = datetime.now()
_SESSION_LOG_PATH: str | None = None
_SESSION_LOG_LOCK = threading.Lock()

# Multi-photo batch session state: client_ip -> list of {image, filename, time}
_BATCH_SESSIONS: dict[str, list[dict[str, Any]]] = {}
_BATCH_LOCK = threading.Lock()


def stitch_images_vertically(images: list[Image.Image]) -> Image.Image:
    """Stitches multiple PIL images vertically into a single seamless image."""
    if len(images) == 1:
        return images[0]

    max_w = max(img.width for img in images)
    resized = []
    for img in images:
        if img.width != max_w:
            new_h = int(img.height * (max_w / img.width))
            resized.append(img.resize((max_w, new_h), Image.LANCZOS))
        else:
            resized.append(img)

    total_h = sum(img.height for img in resized)
    stitched = Image.new("RGB", (max_w, total_h), (255, 255, 255))

    y = 0
    for img in resized:
        stitched.paste(img, (0, y))
        y += img.height

    return stitched


def enhance_for_ocr(image: Image.Image) -> Image.Image:
    """Auto-levels contrast and sharpens faint handwriting on paper for OCR."""
    try:
        if image.mode != "RGB":
            image = image.convert("RGB")
        enhanced = ImageOps.autocontrast(image, cutoff=2)
        enhanced = ImageEnhance.Contrast(enhanced).enhance(1.3)
        return enhanced
    except Exception:
        return image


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

    # Fallback to hostname resolution
    try:
        hostname = socket.gethostname()
        for ip in socket.gethostbyname_ex(hostname)[2]:
            if not ip.startswith("127."):
                return ip
    except Exception:
        pass

    return "127.0.0.1"


def get_session_log_path(log_dir_setting: str) -> str | None:
    """Resolves or initializes the session log path if enabled in config."""
    global _SESSION_LOG_PATH
    if not log_dir_setting or not log_dir_setting.strip():
        return None

    with _SESSION_LOG_LOCK:
        if _SESSION_LOG_PATH is not None:
            return _SESSION_LOG_PATH

        base_dir = get_base_dir()
        target_dir = log_dir_setting.strip()
        if not os.path.isabs(target_dir):
            target_dir = os.path.join(base_dir, target_dir)

        try:
            os.makedirs(target_dir, exist_ok=True)
            # Format: Mommy_tool_log_(YY-MM-DD)_(HH-MM).txt
            filename = _SESSION_START_TIME.strftime("Mommy_tool_log_(%y-%m-%d)_(%H-%M).txt")
            _SESSION_LOG_PATH = os.path.join(target_dir, filename)

            # Write session header if file is new
            if not os.path.exists(_SESSION_LOG_PATH):
                with open(_SESSION_LOG_PATH, "w", encoding="utf-8") as f:
                    f.write("======================================================================\n")
                    f.write(f"           MOMMY TOOL SESSION LOG - {_SESSION_START_TIME.strftime('%Y-%m-%d %H:%M:%S')}\n")
                    f.write("======================================================================\n\n")
            return _SESSION_LOG_PATH
        except Exception as e:
            print(f"[!] Warning: Could not initialize session log: {e}", file=sys.stderr)
            return None


def append_session_log(
    log_dir_setting: str,
    *,
    timestamp_str: str,
    photo_name: str | None,
    device_context: str,
    question_text: str = "",
    number: int,
    option: int,
    answer: str,
    elapsed_sec: float,
) -> None:
    """Appends an exam query record to the session log."""
    path = get_session_log_path(log_dir_setting)
    if not path:
        return

    letter = chr(ord('A') + option - 1) if (1 <= option <= 26) else "?"

    with _SESSION_LOG_LOCK:
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(f"[{timestamp_str}]\n")
                if photo_name:
                    f.write(f"Photo           : {photo_name}\n")
                if device_context:
                    f.write(f"Device Context  : {device_context}\n")
                f.write(f"Question Text   : {question_text if question_text else 'None'}\n")
                f.write(f"Question Number : {number if number > 0 else 'None (0)'}\n")
                f.write(f"Selected Option : {option} ({letter})\n")
                f.write(f"Answer Text     : {answer}\n")
                f.write(f"Processing Time : {elapsed_sec:.2f}s\n")
                f.write("----------------------------------------------------------------------\n\n")
        except Exception as e:
            print(f"[!] Warning: Failed writing to session log: {e}", file=sys.stderr)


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
    print(f"[*] UDP Discovery listener active on port {DISCOVERY_PORT} (Serving from {local_ip})")

    while not _STOP_EVENT.is_set():
        try:
            data, addr = sock.recvfrom(1024)
            message = data.decode("utf-8", errors="ignore").strip()

            if message == "DISCOVER_SERVER":
                current_ip = get_local_ip()
                response = f"SERVER_IP:{current_ip}:{HTTP_PORT}"
                sock.sendto(response.encode("utf-8"), addr)
                print(f"[+] Discovered by ESP32 at {addr[0]}:{addr[1]} -> Sent: {response}")
        except socket.timeout:
            continue
        except Exception as e:
            if not _STOP_EVENT.is_set():
                print(f"[!] UDP error: {e}")
            time.sleep(0.5)

    try:
        sock.close()
    except Exception:
        pass


@app.get("/")
def index():
    cfg = load_config()
    device_cfg = cfg.get("device", {})
    return {
        "status": "online",
        "service": "Mommy Tool - ESP32 Device Server",
        "device_active": bool(device_cfg.get("active", True)),
        "save_photo": bool(device_cfg.get("save_photo", True)),
        "device_context": device_cfg.get("device_context", ""),
        "local_ip": get_local_ip(),
        "http_port": HTTP_PORT,
    }


@app.post("/upload")
async def receive_frame(request: Request, seq: int = 1, total: int = 1):
    """
    Receives camera frame from ESP32, feeds into AI pipeline,
    and returns question number & option index for haptic vibration feedback.
    Supports multi-photo sequences (?seq=1&total=2, ?seq=2&total=2).
    """
    try:
        image_bytes = await request.body()
    except (ClientDisconnect, ConnectionResetError, asyncio.CancelledError):
        print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [!] Client disconnected before upload completed (partial frame dropped).", file=sys.stderr)
        return Response(status_code=499)

    if not image_bytes:
        print("[!] Received empty body from ESP32", file=sys.stderr)
        return JSONResponse(status_code=400, content={"error": "Empty body", "question": "", "number": 0, "option": 0})

    now = datetime.now()
    timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
    t0 = time.time()

    # Dynamic config reload so changes to active / context apply immediately
    cfg = load_config()
    device_cfg = cfg.get("device", {})
    active = bool(device_cfg.get("active", True))

    if not active:
        print(f"[{timestamp_str}] [REQ] Frame received ({len(image_bytes)} bytes) but device.active is FALSE. Skipping.")
        return {
            "status": "disabled",
            "message": "device.active is false in config.json",
            "question": "",
            "number": 0,
            "option": 0,
            "answer": "Device is set to inactive in config.json",
        }

    # Convert to PIL Image
    try:
        pil_image = Image.open(io.BytesIO(image_bytes))
    except Exception as e:
        print(f"[!] Error: Could not decode JPEG from ESP32: {e}", file=sys.stderr)
        return JSONResponse(status_code=400, content={"error": f"Invalid image format: {e}", "question": "", "number": 0, "option": 0})

    # Apply camera image rotation if configured (0, 90, 180, 270 degrees clockwise)
    rotation = int(device_cfg.get("image_rotation", 0) or 0)
    if rotation % 360 != 0:
        pil_image = pil_image.rotate(-rotation, expand=True)
        print(f"[*] Applied camera orientation: rotated {rotation}° clockwise")

    client_ip = request.client.host if request.client else "unknown"
    is_multi = total > 1
    part_suffix = f"_part{seq}" if is_multi else ""

    # Resolve save directory
    save_dir_cfg = device_cfg.get("save_dir", "device/captures")
    base_dir = get_base_dir()
    target_dir = save_dir_cfg if os.path.isabs(save_dir_cfg) else os.path.join(base_dir, save_dir_cfg)

    # Save photo part if enabled
    saved_filename = None
    if bool(device_cfg.get("save_photo", True)):
        try:
            os.makedirs(target_dir, exist_ok=True)
            saved_filename = f"capture_{now.strftime('%Y-%m-%d_%H-%M-%S')}{part_suffix}.jpg"
            saved_path = os.path.join(target_dir, saved_filename)
            if rotation % 360 != 0:
                pil_image.save(saved_path, format="JPEG", quality=95)
            else:
                with open(saved_path, "wb") as f:
                    f.write(image_bytes)
            print(f"[+] Photo saved: {saved_path} ({os.path.getsize(saved_path)} bytes)")
        except Exception as e:
            print(f"[!] Warning: Could not save photo: {e}", file=sys.stderr)

    # 1. Handle intermediate parts (seq < total)
    if is_multi and seq < total:
        with _BATCH_LOCK:
            if seq == 1 or client_ip not in _BATCH_SESSIONS:
                _BATCH_SESSIONS[client_ip] = []
            _BATCH_SESSIONS[client_ip].append({
                "image": pil_image,
                "filename": saved_filename,
                "time": time.time(),
            })

        print(f"[{timestamp_str}] [+] Multi-photo: Part {seq}/{total} received from {client_ip} (Saved: {saved_filename}). Waiting for next part...\n")
        return {
            "status": "part_received",
            "message": f"Part {seq}/{total} received. Waiting for next part.",
            "seq": seq,
            "total": total,
            "number": 0,
            "option": 0,
        }

    # 2. Handle final part of a multi-photo batch (seq >= total)
    if is_multi and seq >= total:
        with _BATCH_LOCK:
            previous_parts = _BATCH_SESSIONS.pop(client_ip, [])

        all_frames = [p["image"] for p in previous_parts] + [pil_image]
        all_filenames = [p["filename"] for p in previous_parts if p.get("filename")]
        if saved_filename:
            all_filenames.append(saved_filename)

        print(f"[{timestamp_str}] [*] Multi-photo: Stitching {len(all_frames)} parts vertically...")
        stitched_image = stitch_images_vertically(all_frames)

        # Save stitched image
        if bool(device_cfg.get("save_photo", True)):
            try:
                stitched_filename = f"capture_{now.strftime('%Y-%m-%d_%H-%M-%S')}_stitched.jpg"
                stitched_path = os.path.join(target_dir, stitched_filename)
                stitched_image.save(stitched_path, format="JPEG", quality=95)
                print(f"[+] Stitched photo saved: {stitched_path} ({stitched_image.size[0]}x{stitched_image.size[1]})")
                saved_filename = f"{stitched_filename} (parts: {', '.join(all_filenames)})"
            except Exception as e:
                print(f"[!] Warning: Could not save stitched photo: {e}", file=sys.stderr)

        pil_image = stitched_image

    device_context = str(device_cfg.get("device_context", "") or "").strip()
    if device_context:
        print(f"[*] Attached device_context: {device_context!r}")

    # Enhance contrast and dynamic range for OCR readability
    query_image = enhance_for_ocr(pil_image)

    # Call AI pipeline as module call
    try:
        ai_result = solve_device_query(
            query_image,
            config=cfg,
            creds=load_credentials(),
            device_context=device_context,
        )
    except Exception as exc:
        print(f"[!] Pipeline Error calling AI: {exc}", file=sys.stderr)
        return JSONResponse(
            status_code=500,
            content={
                "error": str(exc),
                "question": "",
                "number": 0,
                "option": 0,
                "answer": f"Error: {exc}",
            },
        )

    elapsed = time.time() - t0
    question_text = str(ai_result.get("question", "") or "").strip()
    number = int(ai_result.get("number", 0) or 0)
    option = int(ai_result.get("option", 0) or 0)
    answer = str(ai_result.get("answer", "") or "")

    letter = chr(ord('A') + option - 1) if (1 <= option <= 26) else "?"

    print("\n" + "=" * 60)
    print(f"[{timestamp_str}] EXAM RESULT (Processed in {elapsed:.2f}s)")
    print(f"  -> Question Text   : {question_text if question_text else 'None'}")
    print(f"  -> Question Number : {number if number > 0 else 'None (0)'}")
    print(f"  -> Selected Option : {option} ({letter})")
    print(f"  -> Answer Text     : {answer}")
    if option <= 0:
        print(f"  -> Haptic Payload  : 3 short warning bursts (RECAPTURE / UNCERTAIN)")
    else:
        print(f"  -> Haptic Payload  : {number} medium buzz(es) -> 1 long pulse -> {option} fast buzz(es)")
    print("=" * 60 + "\n", flush=True)

    # Session log
    save_session_log_cfg = str(device_cfg.get("save_session_log", "") or "").strip()
    if save_session_log_cfg:
        append_session_log(
            save_session_log_cfg,
            timestamp_str=timestamp_str,
            photo_name=saved_filename,
            device_context=device_context,
            question_text=question_text,
            number=number,
            option=option,
            answer=answer,
            elapsed_sec=elapsed,
        )

    # Response sent to ESP32:
    # If option <= 0 (illegible/unsure/blank), return HTTP 200 with option: 0.
    # The ESP32 firmware natively detects option <= 0 and triggers the 3-burst warning buzz ("Recapture needed")
    # cleanly without HTTP error status codes or connection resets.
    if option <= 0:
        print(f"[{timestamp_str}] [!] No confident answer found (Option 0). Sending RECAPTURE warning signal to ESP32 (Option 0 -> 3 short bursts).\n")
        return {
            "question": question_text,
            "number": number,
            "option": 0,
            "answer": answer or "recapture",
            "status": "recapture",
        }

    return {
        "question": question_text,
        "number": number,
        "option": option,
        "answer": answer,
        "status": "ok",
    }


def print_banner(cfg: dict[str, Any], creds: dict[str, str], local_ip: str) -> None:
    mode, server_url = get_effective_ai_mode_and_url(cfg, creds)
    llm = get_ai_setting("llm", cfg, creds, default="gemini")
    model = get_ai_setting("model", cfg, creds, default="default")
    device_cfg = cfg.get("device", {})

    active = bool(device_cfg.get("active", True))
    save_photo = bool(device_cfg.get("save_photo", True))
    save_dir = device_cfg.get("save_dir", "device/captures")
    session_log = device_cfg.get("save_session_log", "device/logs")
    dev_ctx = device_cfg.get("device_context", "")

    print("\n" + "=" * 70)
    print("               MOMMY TOOL - ESP32 DEVICE SERVER")
    print("=" * 70)
    print(f" [i] Host IP Address   : {local_ip}")
    print(f" [i] HTTP Endpoint     : http://{local_ip}:{HTTP_PORT}/upload")
    print(f" [i] UDP Discovery     : Port {DISCOVERY_PORT}")
    print(f" [i] AI Engine         : mode={mode} | llm={llm} | model={model}")
    print(f" [i] Device Active     : {active}")
    print(f" [i] Save Photos       : {save_photo} (Folder: {save_dir})")
    if session_log:
        log_path = get_session_log_path(session_log)
        print(f" [i] Session Log File  : {log_path}")
    else:
        print(" [i] Session Log File  : (Disabled, save_session_log is empty)")
    print(f" [i] Device Context    : {repr(dev_ctx) if dev_ctx else '(empty)'}")
    print("-" * 70)
    print(" [*] Ready! Waiting for ESP32 discovery or photo captures...")
    print(" [*] Press Ctrl+C at any time to safely shut down.")
    print("=" * 70 + "\n", flush=True)


def main():
    cfg = load_config()
    creds = load_credentials()
    local_ip = get_local_ip()

    print_banner(cfg, creds, local_ip)

    # Start UDP discovery in background daemon thread
    udp_thread = threading.Thread(target=udp_discovery_responder, daemon=True)
    udp_thread.start()

    # Setup graceful exit on SIGINT (Ctrl+C)
    def handle_sigint(sig, frame):
        print("\n[!] Mommy Tool received shutdown signal (Ctrl+C)...")
        _STOP_EVENT.set()
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_sigint)

    # Start Uvicorn HTTP server
    config = uvicorn.Config(app=app, host="0.0.0.0", port=HTTP_PORT, log_level="warning")
    server = uvicorn.Server(config)

    try:
        server.run()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        _STOP_EVENT.set()
        print("[!] Mommy Tool server stopped. Goodbye!")


if __name__ == "__main__":
    main()
