"""
utils/vi/tts.py — Vietnamese TTS providers shared by Noron and Threads pipelines.

Providers:
  • edge-tts  — Free Microsoft Edge neural voice (MP3).
  • vieneu    — Local Vietnamese TTS with voice cloning (WAV).
  • omnivoice — k2-fsa/OmniVoice zero-shot TTS with voice cloning (WAV, GPU).
"""

import os
import asyncio
import subprocess
import threading
import concurrent.futures
from typing import Dict, Any, Optional

import edge_tts
from utils.console import ConsoleFormatter
from utils.manifest import save_manifest
from utils.vi.text_processor import normalize_for_tts

# ── Edge-TTS ──────────────────────────────────────────────────────────────────


def _speed_to_rate_str(speed: float) -> str:
    """Convert a float speed (e.g. 1.2) to an edge-tts rate string (e.g. '+20%')."""
    if speed == 1.0:
        return "+0%"
    pct = int(round((speed - 1.0) * 100))
    return f"+{pct}%" if pct >= 0 else f"{pct}%"


def synth_edge(text: str, path: str, voice: str, speed: float = 1.0) -> None:
    """Edge-TTS synthesis → MP3."""
    rate_str = _speed_to_rate_str(speed)
    asyncio.run(edge_tts.Communicate(text, voice, rate=rate_str).save(path))


# ── VieNeu ────────────────────────────────────────────────────────────────────

_VIENEU_ENGINE = None
_vi_lock = threading.Lock()


def get_vieneu(settings_tts) -> Any:
    """Lazy-initialize VieNeu engine (singleton, kept in memory between calls)."""
    global _VIENEU_ENGINE
    if _VIENEU_ENGINE is None:
        try:
            import torch

            device = "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            device = "cpu"

        from vieneu import Vieneu

        _VIENEU_ENGINE = Vieneu(
            backbone_repo=settings_tts.vieneu.backbone_repo,
            gguf_filename=settings_tts.vieneu.gguf_filename,
            codec_repo=settings_tts.vieneu.codec_repo,
            backbone_device=device,
            codec_device=device,
        )
    return _VIENEU_ENGINE


def synth_vieneu(text: str, path: str, voice: str, settings_tts) -> None:
    """VieNeu-TTS synthesis → WAV, with optional speed adjustment via ffmpeg."""
    engine = get_vieneu(settings_tts)

    voice_data = None
    if voice:
        try:
            voice_data = engine.get_preset_voice(voice)
        except Exception:
            pass

    with _vi_lock:
        audio = engine.infer(
            text=text,
            voice=voice_data,
            temperature=settings_tts.vieneu.temperature,
            top_k=settings_tts.vieneu.top_k,
            crossfade_p=settings_tts.vieneu.crossfade_p,
            silence_p=settings_tts.vieneu.silence_p,
        )
        wav_path = os.path.splitext(path)[0] + ".wav"
        engine.save(audio, wav_path)

    speed = settings_tts.vieneu.speed
    keep_pitch = settings_tts.vieneu.keep_pitch
    if speed != 1.0:
        _apply_speed(wav_path, speed, keep_pitch)


def _apply_speed(wav_path: str, speed: float, keep_pitch: bool) -> None:
    """Apply speed change to a WAV file in-place."""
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
    except Exception as e:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise e


# ── OmniVoice ─────────────────────────────────────────────────────────────────

_OMNIVOICE_ENGINE = None
_omni_lock = threading.Lock()


def get_omnivoice(settings_tts) -> Any:
    """Lazy-initialize OmniVoice engine (singleton, GPU)."""
    global _OMNIVOICE_ENGINE
    if _OMNIVOICE_ENGINE is None:
        with _omni_lock:
            if _OMNIVOICE_ENGINE is None:
                import torch
                from omnivoice import OmniVoice

                cfg = settings_tts.omnivoice
                dtype = torch.float16 if cfg.dtype == "float16" else torch.float32

                ConsoleFormatter.print_colored(
                    f"  [omnivoice] Loading model {cfg.model} on {cfg.device} …",
                    "CYAN",
                )
                _OMNIVOICE_ENGINE = OmniVoice.from_pretrained(
                    cfg.model,
                    device_map=cfg.device,
                    dtype=dtype,
                )
                ConsoleFormatter.print_colored(
                    f"  [omnivoice] Model ready on {cfg.device}",
                    "GREEN",
                )
    return _OMNIVOICE_ENGINE


def synth_omnivoice(
    text: str,
    path: str,
    settings_tts,
    *,
    ref_audio_override: Optional[str] = None,
    ref_text_override: Optional[str] = None,
) -> None:
    """OmniVoice synthesis → WAV (voice cloning if ref_audio is set)."""
    import soundfile as sf

    engine = get_omnivoice(settings_tts)
    cfg = settings_tts.omnivoice

    wav_path = os.path.splitext(path)[0] + ".wav"

    # Resolve ref_audio: CLI override > config > None
    ref_audio = ref_audio_override if ref_audio_override is not None else cfg.ref_audio
    ref_text = ref_text_override if ref_text_override is not None else cfg.ref_text

    # Resolve ref_audio path relative to project root if needed
    if ref_audio and not os.path.isabs(ref_audio):
        project_root = os.path.dirname(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        )
        ref_audio = os.path.join(project_root, ref_audio)

    with _omni_lock:
        if ref_audio and os.path.exists(ref_audio):
            audio = engine.generate(
                text=text,
                ref_audio=ref_audio,
                ref_text=ref_text or None,
                num_step=cfg.num_step,
                speed=cfg.speed,
            )
        else:
            audio = engine.generate(
                text=text,
                num_step=cfg.num_step,
                speed=cfg.speed,
            )

        # audio is list[np.ndarray] at 24 kHz
        sf.write(wav_path, audio[0], 24000)


# ── Public API ─────────────────────────────────────────────────────────────────


def generate_audio_vi(
    manifest: Dict[str, Any],
    out_dir: str,
    settings_tts,
    voice: Optional[str] = None,
    normalize: bool = False,
    provider: Optional[str] = None,
    ref_audio: Optional[str] = None,
    ref_text: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate audio for every manifest entry that has text.

    Args:
        manifest:      build_manifest() output.
        out_dir:       Directory for audio files.
        settings_tts:  The `settings.tts` dataclass from the calling platform.
        voice:         Voice name/ID (edge-tts / vieneu). Ignored for omnivoice.
        normalize:     Pre-process text with normalize_for_tts().
        provider:      'edge-tts', 'vieneu', or 'omnivoice'. Default: settings_tts.active_provider.
        ref_audio:     OmniVoice reference audio path override (optional).
        ref_text:      OmniVoice reference text override (optional).

    Returns:
        Updated manifest with 'audio' (and optionally 'tts_text') fields.
    """
    active_provider = provider or settings_tts.active_provider
    if voice is None:
        if active_provider == "edge-tts":
            voice = settings_tts.edge_tts.voice
        elif active_provider == "vieneu":
            voice = settings_tts.vieneu.voice
        else:
            voice = ""  # omnivoice uses ref_audio, not voice ID

    if active_provider == "edge-tts":
        ext = ".mp3"
        speed = getattr(settings_tts.edge_tts, "speed", 1.0)

        def synth_fn(text, path, v):
            synth_edge(text, path, v, speed=speed)
    elif active_provider == "vieneu":
        ext = ".wav"
        get_vieneu(settings_tts)  # warm up

        def synth_fn(text, path, v):
            synth_vieneu(text, path, v, settings_tts)
    elif active_provider == "omnivoice":
        ext = ".wav"
        get_omnivoice(settings_tts)  # warm up

        def synth_fn(text, path, _v):
            synth_omnivoice(
                text, path, settings_tts,
                ref_audio_override=ref_audio,
                ref_text_override=ref_text,
            )
    else:
        raise ValueError(
            f"Unknown TTS provider: {active_provider!r}. Choose: ['edge-tts', 'vieneu', 'omnivoice']"
        )

    def _process(key: str, entry: Dict[str, Any]) -> None:
        raw_text = (entry.get("text") or "").strip()
        if not raw_text:
            return

        tts_text = normalize_for_tts(raw_text) if normalize else raw_text
        if normalize:
            entry["tts_text"] = tts_text

        stem = os.path.splitext(entry.get("image", key))[0]
        audio_file = f"{stem}{ext}"
        audio_path = os.path.join(out_dir, audio_file)

        try:
            synth_fn(tts_text, audio_path, voice)
            entry["audio"] = audio_file
        except Exception as exc:
            ConsoleFormatter.print_colored(f"  [tts] FAIL {key}: {exc}", "RED")

    max_workers = min(len(manifest), (os.cpu_count() or 4) * 2)
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        concurrent.futures.wait(
            [pool.submit(_process, key, entry) for key, entry in manifest.items()]
        )

    save_manifest(manifest, out_dir)
    return manifest
