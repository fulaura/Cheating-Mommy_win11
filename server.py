import socket
import threading
import time
from fastapi import FastAPI, Request
import uvicorn

app = FastAPI()

DISCOVERY_PORT = 4210
HTTP_PORT = 8000

def get_local_ip():
    """Gets the active local IPv4 address connected to the subnet."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Dummy connect to determine routing interface
        s.connect(('8.8.8.8', 80))
        ip = s.getsockname()[0]
    except Exception:
        ip = '127.0.0.1'
    finally:
        s.close()
    return ip

def udp_discovery_responder():
    """Listens for ESP32 broadcast queries and responds with the server IP."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(('', DISCOVERY_PORT))
    
    local_ip = get_local_ip()
    print(f"[*] Discovery listener active on port {DISCOVERY_PORT} (Serving from {local_ip})")

    while True:
        try:
            data, addr = sock.recvfrom(1024)
            message = data.decode('utf-8', errors='ignore').strip()
            
            if message == "DISCOVER_SERVER":
                # Re-fetch local IP in case hotspot lease changed
                current_ip = get_local_ip()
                response = f"SERVER_IP:{current_ip}:{HTTP_PORT}"
                sock.sendto(response.encode('utf-8'), addr)
                print(f"[+] Discovered by ESP32 at {addr[0]} -> Replied: {response}")
        except Exception as e:
            print(f"[!] UDP error: {e}")
            time.sleep(1)

@app.post("/upload")
async def receive_frame(request: Request):
    image_bytes = await request.body()
    if not image_bytes:
        return {"status": "error", "message": "Empty body"}

    timestamp = int(time.time())
    filename = f"capture_{timestamp}.jpg"
    with open(filename, "wb") as f:
        f.write(image_bytes)

    print(f"[+] Saved {filename} ({len(image_bytes)} bytes)")
    return {"status": "ok", "vibrate": True, "duration_ms": 200}

if __name__ == "__main__":
    # Launch UDP discovery in a daemon thread
    t = threading.Thread(target=udp_discovery_responder, daemon=True)
    t.start()

    # Launch FastAPI HTTP server
    uvicorn.run(app, host="0.0.0.0", port=HTTP_PORT)