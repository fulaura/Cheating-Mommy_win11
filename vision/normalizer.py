from __future__ import annotations

import re
import unicodedata


def clean_option_prefix(text: str) -> str:
    """Strip leading option markers like A., B), 1., 1), (a), etc."""
    return re.sub(r'^\s*(?:\([a-zA-Z0-9]+\)|[a-zA-Z0-9]+[\.\)\:\-])\s*', '', text)


def normalize_text_for_match(text: str) -> str:
    if not text:
        return ""
    text = clean_option_prefix(text.strip())
    reps = [
        (r'\\nu\b', 'v'), ('ν', 'v'), ('η', 'n'), ('—', '-'), ('–', '-'), ('−', '-'),
        ('“', '"'), ('”', '"'), ('«', '"'), ('»', '"'),
        ('‘', "'"), ('’', "'"), ('×', '*'), ('÷', '/'),
        ('≠', '!='), ('≤', '<='), ('≥', '>='), ('²', '^2'), ('³', '^3'),
        ('\n', ' ')
    ]
    for pat, rep in reps:
        if pat.startswith(r'\\'):
            text = re.sub(pat, rep, text, flags=re.IGNORECASE)
        else:
            text = text.replace(pat, rep)

    text = unicodedata.normalize('NFKD', text)
    text = "".join(c for c in text if not (0x0300 <= ord(c) <= 0x036F))
    text = text.lower()
    text = re.sub(r'\s*=\s*', '=', text)
    text = re.sub(r'[\s_]+', ' ', text).strip()
    return text
