from __future__ import annotations

import os
from typing import Any
from PIL import Image

from core.config import DEFAULT_SERVER_URL, DEFAULT_API_KEY
from server.client_cloud import call_remote_cloud_server
from server.client_deepseek import call_local_deepseek
from server.client_gemini import call_local_gemini
from server.prompts import DEFAULT_USER_PROMPT


def get_ai_setting(
    key: str,
    config: dict[str, Any],
    creds: dict[str, str],
    default: str = "",
) -> str:
    # 1. Check AppData credentials.txt (creds) first
    for variant in (key, key.upper(), key.lower()):
        if variant in creds and str(creds[variant]).strip():
            return str(creds[variant]).strip()

    # 2. Check environment variables
    for env_key in (key, key.upper(), f"AI_{key.upper()}"):
        env_val = os.environ.get(env_key)
        if env_val and env_val.strip():
            return env_val.strip()

    # 3. Fallback to config (if configured in config.json)
    ai_cfg = config.get("ai")
    if isinstance(ai_cfg, dict):
        val = ai_cfg.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    api_cfg = config.get("api")
    if isinstance(api_cfg, dict):
        val = api_cfg.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    val = config.get(key)
    if val is not None and str(val).strip():
        return str(val).strip()
    return default


def get_api_key(llm: str, config: dict[str, Any], creds: dict[str, str]) -> str:
    for k in ("api", "api_key", f"{llm}_api", f"{llm}_api_key", f"{llm}_key"):
        val = get_ai_setting(k, config, creds)
        if val:
            return val

    if llm == "deepseek":
        for k in ("DEEPSEEK_API_KEY", "DEEPSEEK_API", "deepseek_api_key", "deepseek_api"):
            val = creds.get(k)
            if val and str(val).strip():
                return str(val).strip()
        env_val = os.environ.get("DEEPSEEK_API_KEY")
        if env_val:
            return env_val
    elif llm == "gemini":
        for k in ("GEMINI_API_KEY", "GEMINI_API", "gemini_api_key", "gemini_api"):
            val = creds.get(k)
            if val and str(val).strip():
                return str(val).strip()
        env_val = os.environ.get("GEMINI_API_KEY")
        if env_val:
            return env_val
    return ""


def get_effective_ai_mode_and_url(config: dict[str, Any], creds: dict[str, str]) -> tuple[str, str]:
    explicit_mode = get_ai_setting("mode", config, creds).lower().strip()
    if explicit_mode == "local":
        return "local", ""

    cred_url = ""
    for k in ("SERVER_URL", "server_url", "URL", "url"):
        if k in creds and str(creds[k]).strip():
            cred_url = str(creds[k]).strip()
            break

    if cred_url:
        if cred_url.lower() in ("", "local"):
            return "local", ""
        return "server", cred_url

    ai_cfg = config.get("ai") if isinstance(config.get("ai"), dict) else {}
    for k in ("url", "server_url"):
        if k in ai_cfg and str(ai_cfg[k]).strip():
            c_url = str(ai_cfg[k]).strip()
            if c_url.lower() in ("", "local"):
                return "local", ""
            return "server", c_url
        elif k in config and str(config[k]).strip():
            c_url = str(config[k]).strip()
            if c_url.lower() in ("", "local"):
                return "local", ""
            return "server", c_url

    if explicit_mode == "server":
        return "server", DEFAULT_SERVER_URL

    return "server", DEFAULT_SERVER_URL


def solve_quiz(
    image: Image.Image | None,
    *,
    prompt: str = "",
    config: dict[str, Any],
    creds: dict[str, str],
    app_version: str = "1.3.1",
    enable_google_search: bool = False,
    context: str = "",
) -> dict:
    mode, server_url = get_effective_ai_mode_and_url(config, creds)
    effective_prompt = prompt if prompt else DEFAULT_USER_PROMPT
    if context and str(context).strip():
        effective_prompt = f"{effective_prompt}\n\nContext:\n{str(context).strip()}"

    if mode == "local":
        llm = get_ai_setting("llm", config, creds, default="gemini").lower().strip()
        api_key = get_api_key(llm, config, creds)
        model = get_ai_setting("model", config, creds, default="").strip()

        if llm == "gemini":
            target_model = model or ("gemini-3-flash-preview" if enable_google_search else "gemini-2.5-flash")
            print(f"Calling local Gemini API (model={target_model}, search={enable_google_search})...", flush=True)
            return call_local_gemini(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=model,
                enable_google_search=enable_google_search,
            )
        elif llm in ("deepseek", "deep-seek"):
            target_model = model or "deepseek-flash"
            print(f"Calling local DeepSeek API (model={target_model})...", flush=True)
            return call_local_deepseek(
                image=image,
                prompt=effective_prompt,
                api_key=api_key,
                model=model,
            )
        else:
            raise ValueError(f"Unknown llm {llm!r}. Supported values are 'gemini' or 'deepseek'.")

    # Mode == "server"
    search_desc = " with Google Search" if enable_google_search else ""
    print(f"Calling remote server{search_desc} ({server_url})...", flush=True)

    client_api_key = creds.get("API_KEY") or DEFAULT_API_KEY
    access_key = creds.get("ACCESS_KEY", "")

    return call_remote_cloud_server(
        server_url,
        api_key=client_api_key,
        access_key=access_key,
        app_version=app_version,
        image=image,
        prompt=effective_prompt,
        enable_google_search=enable_google_search,
    )
