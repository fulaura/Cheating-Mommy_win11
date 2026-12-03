from __future__ import annotations

from typing import Any
from PIL import Image

from server.client_deepseek import image_to_jpeg_bytes
from server.prompts import AI_SYS_INSTRUCTION, DEFAULT_USER_PROMPT
from server.schemas import parse_json_response

try:
    from defaults import DEFAULT_GEMINI_MODEL, DEFAULT_GEMINI_SEARCH_MODEL
except ImportError:
    DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
    DEFAULT_GEMINI_SEARCH_MODEL = "gemini-3-flash-preview"

_GENAI_CLIENTS: dict[str, Any] = {}


def _get_local_gemini_client(api_key: str):
    try:
        from google import genai
    except ImportError:
        raise RuntimeError("google-genai package is not installed. Please run: pip install google-genai")

    if api_key not in _GENAI_CLIENTS:
        _GENAI_CLIENTS[api_key] = genai.Client(api_key=api_key)
    return _GENAI_CLIENTS[api_key]


def call_local_gemini(
    image: Image.Image | None,
    prompt: str = "",
    *,
    api_key: str,
    model: str = "",
    enable_google_search: bool = False,
    temperature: float = 0.75,
    system_instruction: str = "",
    response_schema: Any = None,
) -> dict:
    from google import genai
    from google.genai import types

    if not api_key:
        raise ValueError(
            "Missing Gemini API key. Set GEMINI_API_KEY in credentials.mommyfile or environment variable."
        )

    if not model:
        model = DEFAULT_GEMINI_SEARCH_MODEL if enable_google_search else DEFAULT_GEMINI_MODEL

    client = _get_local_gemini_client(api_key)

    parts: list[types.Part] = []
    if image is not None:
        img_bytes = image_to_jpeg_bytes(image)
        parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))

    effective_prompt = prompt if prompt else DEFAULT_USER_PROMPT
    parts.append(types.Part.from_text(text=effective_prompt))

    contents = [types.Content(role="user", parts=parts)]
    tools = [types.Tool(googleSearch=types.GoogleSearch())] if enable_google_search else []

    resp_schema = genai.types.Schema(
        type=genai.types.Type.OBJECT,
        required=["Correct option"],
        properties={
            "Correct option": genai.types.Schema(
                type=genai.types.Type.ARRAY,
                items=genai.types.Schema(type=genai.types.Type.STRING),
            ),
        },
    )

    safety_settings = [
        types.SafetySetting(category="HARM_CATEGORY_HARASSMENT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_HATE_SPEECH", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_SEXUALLY_EXPLICIT", threshold="BLOCK_NONE"),
        types.SafetySetting(category="HARM_CATEGORY_DANGEROUS_CONTENT", threshold="BLOCK_NONE"),
    ]

    target_sys_instruction = system_instruction if system_instruction else AI_SYS_INSTRUCTION
    target_schema = response_schema if response_schema is not None else resp_schema

    config_kwargs: dict[str, Any] = {
        "temperature": temperature,
        "safety_settings": safety_settings,
        "tools": tools,
        "system_instruction": [types.Part.from_text(text=target_sys_instruction)],
        "response_mime_type": "application/json",
        "response_schema": target_schema,
    }

    if model.startswith("gemini-3") or model.startswith("gemini-2.5"):
        try:
            config_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="HIGH")
        except Exception:
            pass

    config = types.GenerateContentConfig(**config_kwargs)

    try:
        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=config,
        )
    except Exception as e:
        if tools and "response_schema" in str(e).lower():
            config_kwargs.pop("response_schema", None)
            config = types.GenerateContentConfig(**config_kwargs)
            resp = client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        else:
            raise

    raw_text = getattr(resp, "text", "") or ""
    return parse_json_response(raw_text)
