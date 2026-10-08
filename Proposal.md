# Architecture & Optimization Proposal

## 1. Executive Summary & Goals
The objective of this architecture overhaul is to transform the codebase from a monolithic script (`main.py`) into a clean, modular, high-performance system. This restructuring achieves four key goals:
1. **Zero Divergence Between Local and Cloud AI**: Prompts, output schemas, and response parsers are defined once in a unified AI engine, eliminating duplicated logic.
2. **Extreme Speed & Low Latency**: Running OCR and AI calls in parallel, utilizing persistent HTTP session pools, and optimizing screen capture to reduce overall response time by ~500ms per action.
3. **Dedicated UI Layer**: Isolating all Tkinter overlay and stealth capture-exclusion code into a standalone UI module, making future visual customization simple and risk-free.
4. **Clean Build Boundaries (Monorepo)**: Keeping GCP deployment files completely isolated so PyInstaller never bundles cloud libraries (`google-cloud-firestore`, `google-cloud-pubsub`) into the Windows `.exe`.

---

## 2. Core Architectural Pillars

### Pillar A: Universal AI Engine (`server/`)
- **Shared Logic**: All prompt construction, system instructions, temperature/model configuration, and JSON response extraction live in a dedicated `server/` module.
- **Local Desktop Execution**: The desktop app calls the AI engine directly in-process as a Python module. There are no local HTTP ports, no network socket overhead, and no firewall warnings.
- **Cloud Server Execution**: The `google_server/` deployment package imports or mirrors the exact same engine. It wraps it with GCP-specific authentication (Firestore balance checks) and logging (Pub/Sub) before calling the engine.
- **Provider Support**: Seamless routing between Local DeepSeek, Local Gemini, and Remote Cloud endpoints.

### Pillar B: Parallel Execution Pipeline (Concurrency)
- **Current Flow**:
  $$\text{Screenshot} \rightarrow \text{OCR (300-500ms)} \rightarrow \text{AI Call (800-1200ms)} \rightarrow \text{Match \& Click}$$
  *Total Latency: ~1.4s – 1.8s*
- **Optimized Parallel Flow**:
  $$\text{Screenshot} \rightarrow \begin{cases} \text{OCR Engine (Background CPU Worker)} \\ \text{AI API Call (Background Network I/O Worker)} \end{cases} \rightarrow \text{Match \& Click}$$
  *Total Latency: $\max(\text{OCR}, \text{AI}) \approx 0.8\text{s} - 1.1\text{s}$*
- Since the AI model inspects the raw image directly, it does not depend on OCR output. Both tasks run concurrently, saving 400ms – 600ms on every single solve action.

### Pillar C: Isolated UI & Stealth Presentation (`ui/`)
- A self-contained `OverlayWindow` class managing:
  - Transparent, borderless, floating Tkinter canvas.
  - Windows API capture exclusion (`SetWindowDisplayAffinity`).
  - Taskbar icon hiding (`WS_EX_TOOLWINDOW`).
  - Draggable repositioning and cursor-relative snapping.
  - Action logging, history limits, and color themes.
- **Benefit**: The UI can be redesigned, restyled, or swapped (e.g. CustomTkinter, Webview) in the future without touching any core bot logic.

### Pillar D: Input & Hotkey Engine (`input/`)
- Dedicated controller encapsulating all keyboard and mouse listeners (`pynput`).
- Handles:
  - Global hotkey matching with modifier keys (`ctrl+`, `alt+`, `shift+`, `win+`).
  - Mouse button bindings (`left`, `right`, `middle`, `x1`, `x2`, wheel scroll).
  - Multi-click detection (double click, triple click chaining with time window reset).
- Emits clean callback events (`on_solve`, `on_copy`, `on_log_only`, `on_toggle`, `on_exit`).

### Pillar E: Vision & OCR Pipeline (`vision/`)
- Fast multi-monitor screenshot capture.
- Configurable Tesseract wrapper supporting multi-language OCR (`rus+eng`, `kaz`, etc.) with automatic fallback.
- Advanced answer matching engine:
  - Option prefix stripping (`A.`, `b)`, `1.`).
  - Unicode normalization and accent stripping (`Schrödinger` $\rightarrow$ `schroedinger`).
  - Greek and LaTeX symbol mapping ($\nu \rightarrow v$, $\times \rightarrow *$).
  - Multi-line sliding window search across up to 10 lines.
  - Fuzzy sequence similarity (`difflib.SequenceMatcher`) with token overlap fallback.
  - Safe boundary detection for short numerical answers (`(?<![0-9/])5(?![0-9/])`).

---

## 3. Performance & Reliability Optimizations

1. **Persistent HTTP Session Pooling**:
   - Reuse TCP / TLS handshakes across calls using `requests.Session()` with connection pooling.
   - Saves 100ms – 200ms of handshake latency per request.
2. **Perceptual Screen Hash (Deduplication)**:
   - Calculate a fast difference hash (dHash) of the cropped screenshot.
   - Prevents duplicate paid API calls if the user accidentally double-taps the trigger hotkey.
3. **Unified `AppContext` State Management**:
   - Replaces 10+ scattered global variables with a single immutable/managed context dataclass holding references to configuration, credentials, UI, and vision services.
4. **Performance Telemetry (`[Perf]` Logging)**:
   - Detailed microsecond timing breakdowns logged in debug mode:
     `[Perf] Capture: 14ms | AI: 620ms | OCR: 390ms | Match: 2ms | Total: 642ms`

---

## 4. Build & Deployment Boundary (Monorepo Isolation)

- **Client Packaging**:
  - `build.bat` executes PyInstaller targeting only the client application.
  - Because GCP dependencies (`google-cloud-firestore`, `google-cloud-pubsub`, `functions-framework`) are never imported by the client, PyInstaller produces a lean, lightweight `.exe` with zero cloud bloat.
- **Cloud Deployment**:
  - The `google_server/` folder remains an independent deployment package with its own `requirements.txt`.
  - Deployable via a single command (e.g. `gcloud run deploy` or `gcloud functions deploy --source ./google_server`).

---

## 5. Implementation Roadmap

1. **Phase 1: Project Skeleton & Shared Core**
   - Establish directory layout.
   - Extract configuration loading, credentials management, and models into clean modules.
2. **Phase 2: Vision & OCR Extraction**
   - Move Tesseract runner, text normalizer, sliding window fuzzy matcher, and mouse clicking logic into `vision/`.
3. **Phase 3: Input & Hotkey Controller Extraction**
   - Relocate `pynput` listeners, modifier parsing, and multi-click tracking into `input/`.
4. **Phase 4: Dedicated UI Module**
   - Encapsulate Tkinter window, stealth capture exclusion, and logging listbox into `ui/`.
5. **Phase 5: Universal AI Engine & Concurrency**
   - Unify local and remote AI calling logic into `server/`.
   - Implement concurrent execution of OCR and AI calls in `AppContext`.
6. **Phase 6: Verification & Final Build**
   - Compile and verify through `build.bat` and Inno Setup installer.

---

## 6. Target Project File Structure

```text
Cheating Mommy/
│
├── core/                           # Foundation: Config, Credentials, Context & Logging
│   ├── __init__.py
│   ├── config.py                   # Loads & validates config.json
│   ├── credentials.py              # Manages AppData credentials.txt
│   ├── context.py                  # AppContext (holds active instances, eliminates globals)
│   └── logger.py                   # Formatted console & UI logger + [Perf] telemetry
│
├── input/                          # User Controls & Hardware Event Tracking
│   ├── __init__.py
│   ├── listener.py                 # pynput keyboard & mouse global hook
│   ├── bindings.py                 # Hotkey & modifier parser (ctrl+, alt+, shift+, etc.)
│   └── click_tracker.py            # Double-click & triple-click state machine
│
├── vision/                         # Screen Capture, OCR & Spatial Matching
│   ├── __init__.py
│   ├── capture.py                  # Fast multi-monitor screenshot capture
│   ├── ocr_engine.py               # Tesseract runner with lang="rus+eng" & fallback
│   ├── normalizer.py               # Strips prefixes (A.), normalizes LaTeX/Greek & accents
│   ├── matcher.py                  # Sliding window (up to 10 lines) + SequenceMatcher
│   └── mouse_clicker.py            # Coordinate generator & smooth cursor movement
│
├── server/                         # Universal AI Brain (Used both Locally & on Cloud)
│   ├── __init__.py
│   ├── prompts.py                  # Single source of truth for prompt templates
│   ├── schemas.py                  # JSON output structure & option cleaner
│   ├── client_deepseek.py          # Direct DeepSeek API client (with connection pool)
│   ├── client_gemini.py            # Direct Gemini API client (with connection pool)
│   ├── client_cloud.py             # HTTP client calling remote GCP Cloud Run / Functions
│   └── engine.py                   # Dispatcher: solve_quiz(image, prompt, provider)
│
├── ui/                             # Dedicated Presentation Layer
│   ├── __init__.py
│   ├── overlay.py                  # Floating Tkinter window class (geometry, dragging)
│   ├── stealth.py                  # Windows capture exclusion (SetWindowDisplayAffinity)
│   └── styles.py                   # Colors, transparency, borders, fonts
│
├── google_server/                  # Standalone Cloud Deployment (Isolated Monorepo Boundary)
│   ├── main.py                     # Cloud Run / Functions entrypoint (Flask + Pub/Sub + Firestore)
│   ├── requirements.txt            # Cloud-only dependencies (google-cloud-firestore, etc.)
│   └── ...                         # (Unchanged, PyInstaller never touches this folder)
│
├── main.py                         # Clean application entrypoint (<150 lines, wires components)
├── build.bat                       # Builds client executables & Inno Setup installer
├── installer.iss                   # Inno Setup installation script
├── config.json                     # User-facing JSON settings
├── config_guide.txt                # Configuration documentation
│
└── tools (C++ helpers)/
    ├── hotkey_configuration.cpp    # Interactive hotkey config tool
    ├── update_credentials.cpp      # Interactive API key & access key manager
    └── crop_region.cpp             # Interactive crop region selector tool
```

