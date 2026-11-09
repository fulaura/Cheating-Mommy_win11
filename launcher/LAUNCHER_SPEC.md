# Cheating Mommy - Unified Launcher Specification & Architecture

## 1. Overview & Vision
The **Unified Launcher** is a precision-engineered, Linear-inspired midnight command center for *Cheating Mommy*. It replaces disjointed command-line utilities and multiple desktop shortcuts with a single, unified, modern application.

### Key Experience Flow
1. **Startup & Splash (1.5 – 2.0s)**:
   - Starts with a minimal, precision splash animation (dummy ambient pulse / monogram).
   - Smoothly cross-fades into the Main Dashboard (can be toggled off in settings for instant launch).
2. **Main Page (Hero Section Style)**:
   - Full-bleed near-black canvas (`#08090a`) with atmospheric linear gradient.
   - Seamless custom frameless header with draggable region, window controls (min, max, close), and icon-only triggers for **Settings** and **Config** with hover tooltips.
   - Hero typography: "Cheating mommy" centered, tight tracking (`-0.022em`), low-weight high-contrast precision text.
   - Two side-by-side action cards:
     - **Cheating Mommy (GUI)** — Stealth overlay mode.
     - **Cheating Mommy Console** — Debug & terminal mode.
   - Clicking either card launches the respective process detached and cleanly auto-closes the launcher.
   - Faded version indicator in the bottom-right corner (`v2.0.0`).
3. **Settings Page (Icon Button in Header -> Page)**:
   - Full-screen view inside launcher with back button (`← Back to Launcher`).
   - Tab switcher:
     - **API & Credentials**: Form fields for `SERVER_URL`, `LLM`, `MODEL`, `API_KEY`, `ACCESS_KEY` with password reveal toggles and instant validation.
     - **Launcher Preferences**: Screensaver splash toggle on/off, Screen Capture Exclusion (`WDA_EXCLUDEFROMCAPTURE`) toggle for launcher stealth.
4. **Config Page (Icon Button in Header -> Page)**:
   - Full-screen view inside launcher with back button (`← Back to Launcher`).
   - Interactive **Hotkey Assigner** (visual key recorder for answer, copy, info, context, toggle keys).
   - Sliders and inputs for UI overlay settings, mouse path settings, and OCR thresholds.
   - One-click *"Fix / Add Missing Defaults"* button (built-in `fix_config` integration).

---

## 2. Design System Tokens (Linear Design System)

Derived from `launcher/DESIGN.md`:

### Colors
- **Void (Canvas)**: `#08090a`
- **Carbon (Cards/Surfaces)**: `#0f1011`
- **Obsidian (Elevated Panels)**: `#161718`
- **Graphite (Hairline Borders)**: `#23252a`
- **Smoke (Dividers)**: `#383b3f`
- **Ash (Muted metadata)**: `#62666d`
- **Fog (Placeholders / Icons)**: `#8a8f98`
- **Mist (Secondary text)**: `#d0d6e0`
- **Paper (Headings / Emphases)**: `#ffffff`
- **Acid Lime (Single CTA Accent)**: `#e4f222`

### Typography & Fonts
- Local variable fonts from `launcher/web/fonts/`:
  - `MedeoSansVariable.woff2` / `MedeoSansVariable-Italic.woff2` as primary sans-serif.
  - `MedeoMonoVariable.woff2` for shortcuts, issue IDs, and code inputs.
- Fallback: Inter Variable, system-ui.

### Background Atmospheric Linear Gradient
- `linear-gradient(180deg, #08090a 0%, #0d0f12 60%, #15181e 100%)` (Linear gradient, no point/radial circles).

---

## 3. Directory Layout

```
launcher/
├── DESIGN.md                  # Linear design system reference
├── LAUNCHER_SPEC.md           # This specification document
├── __init__.py                # Package init
├── main.py                    # PyWebView runner & window lifecycle
├── api.py                     # Python-to-JavaScript IPC bridge
├── settings.py                # Launcher-specific settings manager
└── web/
    ├── fonts/
    │   ├── MedeoMonoVariable.woff2
    │   ├── MedeoSansVariable-Italic.woff2
    │   └── MedeoSansVariable.woff2
    ├── css/
    │   ├── style.css          # Design tokens, Linear layout, cards, typography
    │   └── animations.css     # Splash animation, seamless page cross-fades
    ├── js/
    │   ├── app.js             # Navigation, actions, backend API bindings
    │   └── hotkeys.js         # Interactive hotkey recorder
    └── index.html             # Single-page application structure
```

---

## 4. Implementation Strategy: UI-First Approach

1. **Phase 1: UI Without Functions (Visual Fidelity)**:
   - Build `index.html`, `style.css`, and `app.js` with mock state and interactive page transitions.
   - Implement custom frameless header with drag, minimize, maximize/restore, close.
   - Implement 1.5–2s splash screensaver transitioning into the hero main page.
   - Implement the two hero cards (GUI vs Console) with hover effects.
   - Implement Settings page (tabbed: API/Credentials, Launcher Settings) and Config page (Hotkeys, UI, Mouse/OCR).
   - Verify layout tightness, fonts, ambient line gradient, and responsiveness.
2. **Phase 2: Python Backend Wiring (`api.py` & `main.py`)**:
   - Expose methods: `launch_app(mode)`, `get_credentials()`, `save_credentials()`, `get_config()`, `save_config()`, `minimize()`, `maximize()`, `close()`.
   - Implement detached subprocess launching so launcher exits cleanly upon starting the chosen app.
   - Wire up `WDA_EXCLUDEFROMCAPTURE` stealth support for the launcher window.
3. **Phase 3: Installer & Packaging Integration**:
   - Update `build.bat` to build `Cheating Mommy Launcher.exe`.
   - Update `installer.iss` to place Launcher shortcut on desktop as primary app entry point.
