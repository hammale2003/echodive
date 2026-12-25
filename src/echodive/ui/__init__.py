"""The menu bar app and voice."""

NO_VOICE = "Voice is not installed. In the Echodive folder, run: bash install.sh voice"


def load_live(*parts, **more):
    from .live import Live

    return Live(*parts, **more).start()


def load_voice(cfg):
    """Your voice as text, or None without the voice install."""
    from ..mac.apps import languages

    try:
        from .voice import Voice
    except (ImportError, OSError):
        return None
    return Voice(cfg["whisper"], languages() if cfg["language"] == "auto" else [cfg["language"]])
