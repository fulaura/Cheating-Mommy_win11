# Cheating Mommy — Universal Server Deployment Guide

The [`server/`](./) folder contains a universal AI proxy server ([`main.py`](./main.py)) designed to run identically across **personal computers / LAN hosts / VPS instances** and **Google Cloud Platform (Cloud Run / Cloud Functions)**.

- Supports both **Gemini** (`gemini-2.5-flash`, `gemini-3-flash-preview`) and **DeepSeek** (`deepseek-flash` or any `--model` override).
- Can be copied standalone (just the `server/` folder) to any machine or Cloud Run workspace without requiring the rest of the repository.
- Exposes `GET /` (status/health check) and `POST /` (Cheating Mommy quiz evaluation returning `{"Correct option": [...]}`).

---

## Switching Between Gemini and DeepSeek on the Server

You can force the server's AI provider in any of 3 ways (listed in order of priority):

1. **CLI flag** (when self-hosting):
   - `--llm deepseek --deepseek-key "YOUR_DEEPSEEK_KEY"`
   - `--llm gemini --gemini-key "YOUR_GEMINI_KEY"`
2. **Environment variable** (`LLM=deepseek` or `LLM=gemini`):
   - If `DEEPSEEK_API_KEY` is set without `GEMINI_API_KEY` (and `LLM` is unset), the server **automatically selects `deepseek`**.
3. **Local credentials fallback** (when hosted on a PC where Cheating Mommy is installed):
   - Reads `LLM`, `DEEPSEEK_API_KEY`, or `GEMINI_API_KEY` from `%APPDATA%\Cheating Mommy\credentials.mommyfile` if no CLI/environment keys are set.

---

## Case 1: Hosting on a Personal Network, Friend's PC, or VPS

Use this mode when running the server on your own machine, a friend's computer, or a private Linux/Windows VPS. No Google Cloud dependencies are used (`AUTH_MODE=local` is selected automatically).

### 1. Prerequisites
If running inside the full project repository on Windows, the existing `.venv` already has the required packages.
If copying **only the `server/` folder** to another computer or VPS:
```bash
pip install fastapi uvicorn Pillow requests google-genai
```
*(Or `pip install -r requirements.txt` if you also want the GCP/Flask packages installed.)*

### 2. Start the Server

#### Option A: Hosting with DeepSeek
```powershell
# Using run_server.bat (from repo root)
.\run_server.bat --llm deepseek --deepseek-key "YOUR_DEEPSEEK_API_KEY"

# Or specify a custom model and client keys
.\run_server.bat --llm deepseek --model deepseek-chat --deepseek-key "YOUR_DEEPSEEK_API_KEY" --api-key "nbp_92fKxA7qQp1Z" --access-keys "friend1,friend2"
```
*(Note: Passing `--deepseek-key` alone without `--gemini-key` automatically sets `llm=deepseek`.)*

If running standalone from inside the copied `server/` folder:
```bash
python main.py --llm deepseek --deepseek-key "YOUR_DEEPSEEK_API_KEY"
```

#### Option B: Hosting with Gemini
```powershell
.\run_server.bat --llm gemini --gemini-key "YOUR_GEMINI_API_KEY"
```
If you already configured Gemini/DeepSeek keys in **Cheating Mommy Launcher -> Settings -> Credentials**, simply double-click `run_server.bat` with no flags and it will load your credentials automatically.

#### Option C: Authentication Control (`--auth-mode`)
- `--api-key "my_secret"` — Requires clients to send header `x-api-key: my_secret`.
- `--access-keys "alice,bob"` — Requires clients to send `x-access-key: alice` or `bob`.
- `--auth-mode none` — Disables all header checks (convenient for trusted home LANs).

### 3. Sharing Over LAN or the Internet
When the server starts, it prints your **Local URL** (`http://127.0.0.1:8080`) and **LAN URL** (`http://192.168.x.x:8080`):

- **Same Wi-Fi / LAN**:
  1. Allow TCP port `8080` through Windows Defender Firewall on the host PC:
     ```powershell
     netsh advfirewall firewall add rule name="Cheating Mommy Server" dir=in action=allow protocol=TCP localport=8080
     ```
  2. Use the host's LAN URL (e.g., `http://192.168.1.42:8080`) on client machines.

- **Different Networks / Over the Internet** (choose one):
  - **Cloudflare Quick Tunnel** (no port forwarding needed):
    ```bash
    cloudflared tunnel --url http://localhost:8080
    ```
    Copy the generated `https://*.trycloudflare.com` URL.
  - **Tailscale**: Put both PCs on the same Tailnet and use the host's Tailscale IP (`http://100.x.x.x:8080`).
  - **ngrok**: `ngrok http 8080` and copy the generated HTTPS URL.

### 4. Client Configuration
On the client PC, open **Cheating Mommy Launcher -> Settings -> Credentials** (or run `tools\update_credentials.exe`):
- `SERVER_URL`: Set to your host/tunnel URL (e.g., `http://192.168.1.42:8080` or `https://xxx.trycloudflare.com`).
- `API_KEY`: Match `--api-key` if enabled on the server (or default `nbp_92fKxA7qQp1Z`).
- `ACCESS_KEY`: Set to one of the server's `--access-keys` if configured.

---

## Case 2: Deploying to Google Cloud Platform (GCP Cloud Run)

When deployed inside Cloud Run / Cloud Functions, the server automatically detects GCP (`K_SERVICE` / `FUNCTION_TARGET`) and switches to `auth_mode=gcp`:
- Validates client `x-api-key` against `API_KEY` (if set).
- Verifies `x-access-key` (SHA-256 hashed) against Firestore database `user-access-keys` (`access_keys` collection, `enabled == true`).
- Transactionally checks `unlimited_until` or deducts `config/prices` (`per request`) from `balance`.
- Publishes uploaded images to Pub/Sub topic `image-uploads`.

### 1. Prerequisites
- Install and authenticate Google Cloud CLI (`gcloud auth login`, `gcloud config set project YOUR_PROJECT_ID`).
- Ensure your GCP service account has permissions for:
  - **Cloud Datastore User** (Firestore `user-access-keys` database access)
  - **Pub/Sub Publisher** (for `image-uploads` topic, if using upload logging)

### 2. Deploy Command (Gemini Backend)
Run from the repository root directory:
```powershell
gcloud run deploy server `
  --source ./server `
  --function hello_http `
  --region europe-west1 `
  --allow-unauthenticated `
  --set-env-vars "LLM=gemini,GEMINI_API_KEY=YOUR_GEMINI_API_KEY,API_KEY=nbp_92fKxA7qQp1Z"
```

### 3. Deploy Command (DeepSeek Backend)
To run DeepSeek instead of Gemini on Cloud Run:
```powershell
gcloud run deploy server `
  --source ./server `
  --function hello_http `
  --region europe-west1 `
  --allow-unauthenticated `
  --set-env-vars "LLM=deepseek,MODEL=deepseek-flash,DEEPSEEK_API_KEY=YOUR_DEEPSEEK_API_KEY,API_KEY=nbp_92fKxA7qQp1Z"
```
*(In PowerShell on Windows, wrap `--set-env-vars` in quotes or pass `--env-vars-file` so commas aren't split. On bash/Linux/macOS, replace backticks `` ` `` with `\`.)*

---

## Environment Variables & CLI Reference

| Env Variable | CLI Flag | Default | Description |
| :--- | :--- | :--- | :--- |
| `AUTH_MODE` | `--auth-mode` | `auto` | `auto` (`gcp` in Cloud Run, `local` otherwise), `gcp`, `local`, or `none`. |
| `LLM` | `--llm` | Auto (`gemini` or `deepseek`) | AI provider. Auto-selects `deepseek` if only `DEEPSEEK_API_KEY` is provided. |
| `MODEL` | `--model` | Provider default | `gemini-2.5-flash` / `gemini-3-flash-preview` / `deepseek-flash` / etc. |
| `GEMINI_API_KEY` | `--gemini-key` | Empty | Upstream Google Gemini API key. |
| `DEEPSEEK_API_KEY` | `--deepseek-key` | Empty | Upstream DeepSeek API key. |
| `API_KEY` | `--api-key` | Empty (optional) | Required client `x-api-key` header when non-empty. |
| `ACCESS_KEYS` | `--access-keys` | Empty (any) | Comma-separated allowed `x-access-key` values in `local` mode. |
| `PORT` | `--port` | `8080` | HTTP listen port for standalone mode. |
| `FIRESTORE_DB` | — | `user-access-keys` | Firestore database name in `gcp` mode. |
| `GCP_PROJECT_ID` | — | `gen-lang-client-0229110164` | GCP project ID for Pub/Sub topic publishing. |
| `PUBSUB_TOPIC_ID` | — | `image-uploads` | Pub/Sub topic ID for image upload logging. |
