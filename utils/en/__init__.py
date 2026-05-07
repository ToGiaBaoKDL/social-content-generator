"""English text processing & TTS utilities."""

from .text_processor import normalize_for_tts
from .tts import generate_audio_en

__all__ = ["generate_audio_en", "normalize_for_tts"]
