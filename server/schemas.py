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


def normalize_device_response(raw_data: Any) -> dict[str, Any]:
    """
    Normalizes AI model output for ESP32 device queries into:
    {
        "question": str, # Identified question text (or empty string)
        "number": int,   # Question number (0 if not visible)
        "option": int,   # 1-based option index: 1=A, 2=B, 3=C, 4=D...
        "answer": str    # Text of the correct answer
    }
    """
    data: dict[str, Any] = {}
    if isinstance(raw_data, str):
        data = parse_json_response(raw_data)
    elif isinstance(raw_data, dict):
        data = dict(raw_data)
    elif isinstance(raw_data, (list, tuple)) and raw_data:
        data = {"Correct option": list(raw_data)}
    else:
        data = {}

    # 1. Parse question text
    q_val = data.get("question")
    question_text = ""
    if isinstance(q_val, str):
        question_text = q_val.strip()
    elif not q_val:
        q_alt = data.get("question_text") or data.get("prompt") or ""
        if isinstance(q_alt, str):
            question_text = q_alt.strip()

    # 2. Parse question number
    num_val = (
        data.get("number")
        if data.get("number") is not None
        else data.get("question_number")
        if data.get("question_number") is not None
        else None
    )
    # If number not found in 'number' or 'question_number', check if 'question' was an integer (legacy format)
    if num_val is None and isinstance(q_val, (int, float)):
        num_val = q_val

    final_number = 0
    if isinstance(num_val, (int, float)):
        final_number = max(0, int(num_val))
    elif isinstance(num_val, str):
        num_clean = num_val.strip()
        if num_clean.lower() not in ("none", "null", "empty", "n/a", "no", "0"):
            digit_match = re.search(r"\d+", num_clean)
            if digit_match:
                final_number = int(digit_match.group(0))

    # Fallback: if final_number is still 0, check if question_text starts with a number like "1. " or "1) "
    if final_number == 0 and question_text:
        match_q_num = re.match(r"^(\d+)[\.\)]\s*", question_text)
        if match_q_num:
            final_number = int(match_q_num.group(1))

    # 3. Parse option (1-based index)
    opt_val = (
        data.get("option")
        if data.get("option") is not None
        else data.get("correct_option")
        if data.get("correct_option") is not None
        else data.get("choice")
    )
    final_option = 0

    letter_map = {"a": 1, "b": 2, "c": 3, "d": 4, "e": 5, "f": 6, "g": 7, "h": 8}
    word_map = {
        "first": 1, "1st": 1,
        "second": 2, "2nd": 2,
        "third": 3, "3rd": 3,
        "fourth": 4, "4th": 4,
        "fifth": 5, "5th": 5,
        "sixth": 6, "6th": 6,
    }

    if isinstance(opt_val, (int, float)):
        final_option = max(0, int(opt_val))
    elif isinstance(opt_val, str):
        opt_str = opt_val.strip().lower()
        if opt_str.isdigit():
            final_option = int(opt_str)
        elif opt_str in letter_map:
            final_option = letter_map[opt_str]
        elif opt_str in word_map:
            final_option = word_map[opt_str]
        else:
            # Check pattern like "Option B" or "(B)" or "b)"
            match_letter = re.search(r"(?:option|choice)?\s*[\(\[]?([a-h])[\)\]\.]?", opt_str)
            if match_letter and match_letter.group(1) in letter_map:
                final_option = letter_map[match_letter.group(1)]
            else:
                match_digit = re.search(r"\b(\d+)\b", opt_str)
                if match_digit:
                    final_option = int(match_digit.group(1))

    # 4. Parse answer text
    ans_val = data.get("answer")
    if ans_val is None:
        co = data.get("Correct option")
        if co:
            norm_co = normalize_correct_options(co)
            ans_val = ", ".join(norm_co)
        else:
            ans_val = str(data.get("text", "") or "")
    elif isinstance(ans_val, list):
        ans_val = ", ".join(str(x) for x in ans_val)
    else:
        ans_val = str(ans_val).strip()

    # Check if answer indicates uncertainty or recapture
    recapture_terms = ("recapture", "none", "unknown", "uncertain", "i don't know", "can't answer", "n/a", "no answer", "0", "")
    if ans_val.lower().strip() in recapture_terms:
        return {
            "question": question_text,
            "number": final_number,
            "option": 0,
            "answer": "recapture" if ans_val.lower().strip() == "recapture" else ans_val,
        }

    # If option wasn't found in option field, check answer prefix e.g. "A) Paris" or "2. Photosynthesis"
    if final_option == 0 and ans_val:
        prefix_letter = re.match(r"^[\(\[]?([A-Ha-h])[\)\]\.\:\-]\s*", ans_val)
        if prefix_letter and prefix_letter.group(1).lower() in letter_map:
            final_option = letter_map[prefix_letter.group(1).lower()]
        else:
            prefix_num = re.match(r"^[\(\[]?(\d+)[\)\]\.\:\-]\s*", ans_val)
            if prefix_num:
                final_option = int(prefix_num.group(1))

    # Do NOT force final_option = 1 if opt_val was explicitly 0 or if unable to determine
    # Only fall back if option wasn't provided at all (None) and answer has actual substantive content
    if final_option == 0 and opt_val is None and len(ans_val) > 1:
        final_option = 1

    return {
        "question": question_text,
        "number": final_number,
        "option": final_option,
        "answer": ans_val,
    }

