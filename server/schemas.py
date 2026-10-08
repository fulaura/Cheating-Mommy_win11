from __future__ import annotations

import ast
import json
import re


def parse_json_response(raw: str) -> dict:
    if not raw:
        return {"Correct option": []}
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            for k in list(data.keys()):
                if k.lower().replace("_", " ").strip() in ("correct option", "correct options", "answer", "answers"):
                    data["Correct option"] = data[k]
            return data
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, dict):
                for k in list(data.keys()):
                    if k.lower().replace("_", " ").strip() in ("correct option", "correct options", "answer", "answers"):
                        data["Correct option"] = data[k]
                return data
        except Exception:
            pass

    co_match = re.search(r"Correct option\s*:\s*(\[[^\]]*\])", text, re.IGNORECASE)
    if co_match:
        try:
            parsed = ast.literal_eval(co_match.group(1))
            if isinstance(parsed, list):
                return {"Correct option": [str(x) for x in parsed]}
        except Exception:
            pass

    return {"Correct option": [text]}


def normalize_correct_options(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        s = value.strip()
        if s.startswith("[") and s.endswith("]"):
            try:
                parsed = ast.literal_eval(s)
                if isinstance(parsed, list):
                    return [str(v).strip() for v in parsed if str(v).strip()]
            except Exception:
                pass
        if s:
            return [s]
        return []
    return [str(value).strip()]
