from typing import Dict, Any, Optional

from .config import settings
from utils.threads.screenshot import screenshot_thread as _screenshot
from utils.vi.tts import generate_audio_vi
from utils.video import generate_video_ffmpeg
from utils.threads.image import crop_screenshots as _crop


def screenshot_thread(**kwargs) -> Dict[str, str]:
    return _screenshot(settings_screenshot=settings.screenshot, **kwargs)


def generate_audio(
    manifest: Dict[str, Any],
    out_dir: str,
    voice: Optional[str] = None,
    normalize: bool = False,
    provider: Optional[str] = None,
    **kwargs,
) -> Dict[str, Any]:
    return generate_audio_vi(
        manifest=manifest,
        out_dir=out_dir,
        settings_tts=settings.tts,
        voice=voice,
        normalize=normalize,
        provider=provider,
        ref_audio=kwargs.get("ref_audio"),
        ref_text=kwargs.get("ref_text"),
    )


def generate_video(
    manifest: Dict[str, Any],
    out_dir: str,
    **_kwargs,
) -> str:
    return generate_video_ffmpeg(
        manifest=manifest,
        out_dir=out_dir,
        bg_path_raw=settings.video.background_video,
        video_width=settings.video.width,
        video_height=settings.video.height,
        bg_volume=settings.video.bg_volume,
        margin_time=settings.video.margin_time,
    )


def crop_screenshots(
    paths: Dict[str, str], out_dir: str, *, crop_debug: bool = False
) -> None:
    _crop(paths, out_dir, settings.screenshot, crop_debug=crop_debug)
