from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

from utils.config_loader import load_settings

_SETTINGS_FILE = Path(__file__).parent / "settings.json"
PROJECT_ROOT = Path(__file__).parents[3]

# ── Typed setting groups ──────────────────────────────────────────────────────


@dataclass
class ScraperSettings:
    timeout_ms: int = 15_000
    max_scrolls: int = 2
    sub_reply_max_scrolls: int = 2
    fetch_media: bool = True
    group_author_posts: bool = False
    slow_mo: int = 50
    scroll_step: int = 3000
    sleep_time: float = 2.0
    sub_scroll_step: int = 2000
    sub_sleep_time: float = 1.5
    initial_sleep: float = 3.0
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
    viewport: Dict[str, int] = field(
        default_factory=lambda: {"width": 1280, "height": 800}
    )
    locale: str = "en-US"
    browser_channel: Optional[str] = "chrome"


@dataclass
class ScreenshotSettings:
    enabled: bool = True
    timeout_ms: int = 15_000
    slow_mo: int = 800
    viewport: Dict[str, int] = field(
        default_factory=lambda: {"width": 600, "height": 900}
    )
    device_scale_factor: int = 2
    crop_images: bool = True
    crop_debug: bool = False


@dataclass
class TtsPocketTtsSettings:
    # Built-in voices: alba, marius, javert, jean, fantine, cosette, eponine, azelma
    # Also accepts a path to a .wav or .safetensors file for voice cloning.
    voice: str = "alba"
    temperature: float = 0.7
    speed: float = 1.0
    keep_pitch: bool = True


@dataclass
class TtsSettings:
    enabled: bool = True
    pocket_tts: TtsPocketTtsSettings = field(default_factory=TtsPocketTtsSettings)


@dataclass
class VideoSettings:
    enabled: bool = True
    backend: str = "ffmpeg"
    width: int = 1080
    height: int = 1920
    background_video: str = "assets/backgrounds/minecraft"
    bg_volume: float = 0.1
    max_sub_replies: int = 1
    margin_time: float = 0.3


@dataclass
class FilterSettings:
    min_likes: int = 100
    min_sub_likes: int = 0


@dataclass
class OutputSettings:
    data_filename: str = "data.json"
    manifest_filename: str = "manifest.json"
    artifacts_dir: str = "artifacts/twitter"


@dataclass
class Settings:
    credentials_file: Path = field(
        default_factory=lambda: PROJECT_ROOT / "credentials" / "twitter_cookies.json"
    )
    output: OutputSettings = field(default_factory=OutputSettings)
    scraper: ScraperSettings = field(default_factory=ScraperSettings)
    filter: FilterSettings = field(default_factory=FilterSettings)
    screenshot: ScreenshotSettings = field(default_factory=ScreenshotSettings)
    tts: TtsSettings = field(default_factory=TtsSettings)
    video: VideoSettings = field(default_factory=VideoSettings)


# ── Module-level singleton ────────────────────────────────────────────────────

settings: Settings = load_settings(_SETTINGS_FILE, Settings())
