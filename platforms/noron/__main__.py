import typer
from typing import Annotated, Any, Dict, Optional
from .scraper import NoronScraper
from utils.auth import interactive_login
from utils.console import ConsoleFormatter
from .pipeline import (
    screenshot_thread,
    generate_audio,
    generate_video,
    crop_screenshots,
)
from utils.storage import artifact_dir as _artifact_dir, save_post as _save_post
from .config import settings, PROJECT_ROOT
from utils.pipeline_runner import run_pipeline, PipelineConfig

app = typer.Typer(add_completion=False, help="Noron scraper & content pipeline.")


@app.command()
def scrape(
    url: Annotated[str, typer.Argument(help="Full Noron post URL")],
    min_upvotes: Annotated[
        int, typer.Option("-l", "--min-upvotes", help="Min upvotes for answers.")
    ] = settings.filter.min_upvotes,
    min_sub_likes: Annotated[
        int,
        typer.Option(
            "--min-sub-likes", help="Min likes for sub-replies (0 = keep all)."
        ),
    ] = settings.filter.min_sub_likes,
    screenshot: Annotated[
        bool,
        typer.Option(
            "--screenshot/--no-screenshot",
            "-s",
            help="Screenshot main post + filtered replies.",
        ),
    ] = settings.screenshot.enabled,
    tts: Annotated[
        bool,
        typer.Option(
            "--tts/--no-tts", "-t", help="Generate audio (implies --screenshot)."
        ),
    ] = settings.tts.enabled,
    video: Annotated[
        bool,
        typer.Option(
            "--video/--no-video",
            "-v",
            help="Generate vertical video (implies --tts and --screenshot).",
        ),
    ] = settings.video.enabled,
    provider: Annotated[
        str,
        typer.Option(
            "--provider", help="TTS provider: 'edge-tts', 'vieneu', or 'omnivoice'."
        ),
    ] = settings.tts.active_provider,
    voice: Annotated[
        Optional[str],
        typer.Option(
            "--voice",
            help="TTS voice (edge-tts: preset, vieneu: preset ID, omnivoice: ignored).",
        ),
    ] = None,
    ref_audio: Annotated[
        Optional[str],
        typer.Option(
            "--ref-audio",
            help="OmniVoice reference audio path for voice cloning (overrides config).",
        ),
    ] = None,
    ref_text: Annotated[
        Optional[str],
        typer.Option(
            "--ref-text",
            help="OmniVoice reference text (optional, omit for Whisper auto-transcribe).",
        ),
    ] = None,
    verbose: Annotated[
        bool, typer.Option("--verbose", help="Print full post and all replies.")
    ] = False,
    crop_debug: Annotated[
        bool,
        typer.Option(
            "--crop-debug/--no-crop-debug",
            help="Save debug images showing OpenCV crop lines.",
        ),
    ] = settings.screenshot.crop_debug,
    headless: Annotated[
        bool, typer.Option("--headless", help="Run browser headless.")
    ] = False,
) -> None:
    cookies = (
        str(settings.credentials_file) if settings.credentials_file.exists() else None
    )
    if not cookies:
        ConsoleFormatter.print_colored(
            "No credentials found — run `python -m platforms.noron login` first "
            "for authenticated access. Continuing anonymously.",
            "YELLOW",
        )
    scraper = NoronScraper(
        headless=headless,
        timeout_ms=settings.scraper.timeout_ms,
        max_scrolls=settings.scraper.max_scrolls,
        fetch_media=settings.scraper.fetch_media,
        cookies_file=cookies,
        slow_mo=settings.scraper.slow_mo,
        scroll_step=settings.scraper.scroll_step,
        user_agent=settings.scraper.user_agent,
        viewport=settings.scraper.viewport,
        locale=settings.scraper.locale,
        min_upvotes=min_upvotes,
        min_sub_likes=min_sub_likes,
    )
    # Build OmniVoice overrides for pipeline
    tts_extra: Dict[str, Any] = {"provider": provider}
    if ref_audio is not None:
        tts_extra["ref_audio"] = ref_audio
    if ref_text is not None:
        tts_extra["ref_text"] = ref_text

    run_pipeline(
        scraper_fn=scraper.scrape_post,
        url=url,
        cfg=PipelineConfig(
            settings=settings,
            author_key="author",
            screenshot_fn=screenshot_thread,
            tts_fn=generate_audio,
            video_fn=generate_video,
            crop_fn=crop_screenshots,
            artifact_dir_fn=lambda base, author, url: _artifact_dir(
                base, author, url, settings.output
            ),
            save_post_fn=lambda data, out_dir: _save_post(
                data, out_dir, settings.output
            ),
            project_root=str(PROJECT_ROOT),
            tts_extra=tts_extra,
        ),
        screenshot=screenshot,
        tts=tts,
        video=video,
        voice=voice,
        verbose=verbose,
        crop_debug=crop_debug,
        headless=headless,
        cookies=cookies,
        platform_name="noron",
    )


@app.command()
def login() -> None:
    interactive_login(
        login_url="https://www.noron.vn/posts/home",
        credentials_file=settings.credentials_file,
        viewport=settings.scraper.viewport,
        locale=settings.scraper.locale,
        user_agent=settings.scraper.user_agent,
    )


if __name__ == "__main__":
    app()
