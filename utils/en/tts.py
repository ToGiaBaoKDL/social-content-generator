"""
utils/en/tts.py — English Text-to-Speech via Pocket-TTS (Kyutai Labs).

Pocket-TTS is a lightweight CPU-optimised TTS (~100 M params, English).
https://github.com/kyutai-labs/pocket-tts

This module is the single source of truth for English TTS across all
English-language platforms (Twitter/X, Reddit, etc.).

Configure via each platform's settings.json → tts.pocket_tts section.
"""

import os
import subprocess
from typing import Dict, Any, Optional

from utils.console import ConsoleFormatter
from utils.manifest import save_manifest
from utils.en.text_processor import normalize_for_tts

# ── Lazy singletons ──────────────────────────────────────────────────────────

_MODEL = None
_VOICE_STATES: Dict[str, Any] = {}


def _get_model(cfg):
    """Lazy-load the Pocket-TTS model (kept in memory between calls)."""
    global _MODEL
    if _MODEL is None:
        from pocket_tts import TTSModel

        ConsoleFormatter.print_colored(
            f"  [pocket-tts] Loading model (temp={cfg.temperature}) …", "CYAN"
        )
        _MODEL = TTSModel.load_model(temp=cfg.temperature)
        ConsoleFormatter.print_colored(
            f"  [pocket-tts] Model ready on {_MODEL.device}", "GREEN"
        )
    return _MODEL


def _get_voice_state(model, voice: str):
    """Return a (cached) voice state dict for *voice*.

    *voice* may be one of the built-in preset names
    (e.g. ``"alba"``, ``"marius"``) or a path/URL to a ``.wav`` /
    ``.safetensors`` file.
    """
    if voice not in _VOICE_STATES:
        ConsoleFormatter.print_colored(
            f"  [pocket-tts] Preparing voice '{voice}' …", "CYAN"
        )
        _VOICE_STATES[voice] = model.get_state_for_audio_prompt(voice)
    return _VOICE_STATES[voice]


# ── Speed adjustment ─────────────────────────────────────────────────────────


def _apply_speed(wav_path: str, speed: float, keep_pitch: bool) -> None:
    """Post-process *wav_path* in-place with ffmpeg ``atempo`` filter."""
    if speed == 1.0:
        return
    temp_path = wav_path + ".tmp.wav"
    try:
        if keep_pitch:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    wav_path,
                    "-filter:a",
                    f"atempo={speed}",
                    temp_path,
                ],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            os.replace(temp_path, wav_path)
            ConsoleFormatter.print_colored(
                f"         [speed] x{speed} applied (pitch preserved)", "GREEN"
            )
        else:
            from pydub import AudioSegment

            sound = AudioSegment.from_file(wav_path)
            faster = sound._spawn(
                sound.raw_data,
                overrides={
                    "frame_rate": int(sound.frame_rate * speed),
                },
            ).set_frame_rate(sound.frame_rate)
            faster.export(wav_path, format="wav")
            ConsoleFormatter.print_colored(
                f"         [speed] x{speed} applied (pitch shifted)", "GREEN"
            )
    except Exception as exc:
        ConsoleFormatter.print_colored(f"         [speed] FAILED: {exc}", "RED")
        if os.path.exists(temp_path):
            os.remove(temp_path)


# ── Public API ────────────────────────────────────────────────────────────────


def generate_audio_en(
    manifest: Dict[str, Any],
    out_dir: str,
    settings_tts,
    voice: Optional[str] = None,
    normalize: bool = False,
    **_kwargs,
) -> Dict[str, Any]:
    """Generate audio for every manifest entry that has text.

    Args:
        manifest:      ``build_manifest()`` output.
        out_dir:       Directory for audio files.
        settings_tts:  The ``TtsSettings`` dataclass for the active platform.
                       Must have a ``pocket_tts`` sub-config with
                       ``voice``, ``temperature``, ``speed``, ``keep_pitch``.
        voice:         Voice name / path override. Default: ``settings_tts.pocket_tts.voice``.
        normalize:     Pre-process text with ``normalize_for_tts()``.

    Returns:
        Updated *manifest* with ``"audio"`` (and optionally ``"tts_text"``)
        fields populated.
    """
    import scipy.io.wavfile

    cfg = settings_tts.pocket_tts
    voice = voice or cfg.voice

    model = _get_model(cfg)
    voice_state = _get_voice_state(model, voice)

    ConsoleFormatter.print_colored(f"\n  [tts] pocket-tts, voice={voice}", "CYAN")

    for key, entry in manifest.items():
        raw_text = (entry.get("text") or "").strip()
        if not raw_text:
            continue

        tts_text = normalize_for_tts(raw_text) if normalize else raw_text
        if normalize:
            entry["tts_text"] = tts_text

        stem = os.path.splitext(entry.get("image", key))[0]
        audio_file = f"{stem}.wav"
        audio_path = os.path.join(out_dir, audio_file)

        ConsoleFormatter.print_colored(f"  [tts] {key:12s} → {audio_file}", "CYAN")
        if normalize:
            ConsoleFormatter.print_colored(
                f"         original : {raw_text[:60]}{'…' if len(raw_text) > 60 else ''}",
                "YELLOW",
            )
            ConsoleFormatter.print_colored(
                f"         tts_text : {tts_text[:60]}{'…' if len(tts_text) > 60 else ''}",
                "YELLOW",
            )

        try:
            audio = model.generate_audio(voice_state, tts_text)
            scipy.io.wavfile.write(audio_path, model.sample_rate, audio.numpy())
            _apply_speed(audio_path, cfg.speed, cfg.keep_pitch)
            entry["audio"] = audio_file
        except Exception as exc:
            ConsoleFormatter.print_colored(f"  [tts] FAIL {key}: {exc}", "RED")

    save_manifest(manifest, out_dir)
    return manifest
