"""Small helpers for words."""

import unicodedata


def plain(s):
    """Lower case without accents."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))
