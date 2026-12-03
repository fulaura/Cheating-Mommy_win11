# Cheating Mommy — Telegram Bot Server

Unified Telegram bot service for Cloud Run (`webhook` mode) and local development (`polling` mode), backed directly by Cloud Firestore (`user-access-keys`).

## Features
- **Interactive UI Menus**: Edit-in-place inline dashboards (`/start`, `/menu`), 1-tap `Copy Key` button, guided Top Up & Promo flows.
- **Unified Plans (`/plans`)**: Dynamic plans from Firestore (`config/prices`), purchase confirmation, and automatic duration stacking if unlimited is already active.
- **Direct Firestore Transactions**: Eliminates the separate `register` Cloud Run service; guarantees atomic key rotation (`user_list.key_hash` + `access_keys`), promo redemption, and balance adjustments.
- **Persistent State Across Cloud Run Restarts**: Pending top-ups (`pending_topups`), multi-step form sessions (`bot_sessions`), and support reply mappings (`support_links`) are stored in Firestore rather than memory.
- **Admin Panel (`/admin`)**:
  - 1-tap Approve / Reject on incoming top-up notifications (with optional receipt photo) and in Pending Topups list.
  - User lookup by Telegram ID, `@username`, or `access_key` with quick topup / toggle / unlimited grant / direct message actions.
  - Native Telegram Reply forwarding (reply directly to any forwarded user message or photo to respond).
  - Guided Promo Code manager, live Price & Payment Instructions editor, Stats, and Broadcast.

## Environment Variables
Copy `.env.example` to `.env` (or keep secrets in your gitignored `deploy/` folder):
- `BOT_TOKEN` (required)
- `ADMIN_USER_IDS` (comma-separated Telegram user IDs)
- `FIRESTORE_DB` (default: `user-access-keys`)
- `REGISTER_DEFAULT_BALANCE` (default: `50`)
- `BOT_MODE` (`auto`, `webhook`, or `polling`)
- `WEBHOOK_URL`, `WEBHOOK_PATH`, `WEBHOOK_SECRET_TOKEN`, `WEBHOOK_SET_ON_START`
