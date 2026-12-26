"""Small helpers for words."""

import unicodedata


def plain(s):
    """Lower case without accents."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def clean(v, limit):
    """One line, without the marks that nobody sees: WhatsApp starts its names with one."""
    if not isinstance(v, str):
        return ""
    return " ".join("".join(c for c in v if c == "\u200d" or unicodedata.category(c) != "Cf").split())[:limit]
