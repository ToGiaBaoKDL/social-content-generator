import json
import typer
from typing import Annotated, Optional
from playwright.sync_api import sync_playwright

from .scraper import TumblrScraper
from utils.console import ConsoleFormatter
from .pipeline import screenshot_thread, generate_audio, generate_video, crop_screenshots
from utils.storage import artifact_dir as _artifact_dir, save_post as _save_post
from .config import settings, PROJECT_ROOT
from utils.pipeline_runner import run_pipeline, PipelineConfig

app = typer.Typer(add_completion=False, help="Tumblr scraper & content pipeline.")


@app.command()
def scrape(
    url: Annotated[str, typer.Argument(help="Full Tumblr post permalink URL")],
    min_likes:      Annotated[int, typer.Option("-n", "--min-likes",
        help="Min note count for direct replies (0 = keep all).")] = settings.filter.min_likes,
    min_sub_likes:  Annotated[int, typer.Option("-sn", "--min-sub-likes",
        help="Min note count for sub-replies (0 = keep all).")] = settings.filter.min_sub_likes,
    screenshot:     Annotated[bool, typer.Option("--screenshot/--no-screenshot", "-s",
        help="Screenshot main post.")] = settings.screenshot.enabled,
    tts:            Annotated[bool, typer.Option("--tts/--no-tts", "-t",
        help="Generate audio (implies --screenshot).")] = settings.tts.enabled,
    video:          Annotated[bool, typer.Option("--video/--no-video", "-v",
        help="Generate vertical background video (implies --tts and --screenshot).")] = settings.video.enabled,
    backend:        Annotated[str, typer.Option("--backend",
        help="Video rendering backend ('ffmpeg').")] = settings.video.backend,
    crop_debug:     Annotated[bool, typer.Option("--crop-debug/--no-crop-debug",
        help="Save debug images showing OpenCV crop lines.")] = settings.screenshot.crop_debug,
    voice:          Annotated[Optional[str], typer.Option("--voice",
        help="Pocket-TTS voice: alba, marius, javert, jean, fantine, cosette, eponine, azelma "
             "or a .wav/.safetensors path.")] = None,
    verbose:        Annotated[bool, typer.Option("--verbose",
        help="Print full post and all replies.")] = False,
    headless:       Annotated[bool, typer.Option("--headless",
        help="Run browser headless.")] = False,
) -> None:
    cookies = str(settings.credentials_file) if settings.credentials_file.exists() else None
    if not cookies:
        ConsoleFormatter.print_colored(
            "No credentials found — run `python -m platforms.tumblr login` first "
            "for authenticated access. Continuing anonymously.", "YELLOW",
        )
    scraper = TumblrScraper(
        headless=headless,
        timeout_ms=settings.scraper.timeout_ms,
        max_scrolls=settings.scraper.max_scrolls,
        sub_reply_max_scrolls=settings.scraper.sub_reply_max_scrolls,
        fetch_media=settings.scraper.fetch_media,
        cookies_file=cookies,
        slow_mo=settings.scraper.slow_mo,
        scroll_step=settings.scraper.scroll_step,
        sleep_time=settings.scraper.sleep_time,
        sub_scroll_step=settings.scraper.sub_scroll_step,
        sub_sleep_time=settings.scraper.sub_sleep_time,
        initial_sleep=settings.scraper.initial_sleep,
        user_agent=settings.scraper.user_agent,
        viewport=settings.scraper.viewport,
        locale=settings.scraper.locale,
        min_likes=min_likes,
        min_sub_likes=min_sub_likes,
    )
    run_pipeline(
        scraper_fn=scraper.scrape_post,
        url=url,
        cfg=PipelineConfig(
            settings=settings,
            author_key="account",
            screenshot_fn=screenshot_thread,
            tts_fn=generate_audio,
            video_fn=generate_video,
            crop_fn=crop_screenshots,
            artifact_dir_fn=lambda base, author, url: _artifact_dir(base, author, url, settings.output),
            save_post_fn=lambda data, out_dir: _save_post(data, out_dir, settings.output),
            project_root=str(PROJECT_ROOT),
        ),
        screenshot=screenshot,
        tts=tts,
        video=video,
        voice=voice,
        verbose=verbose,
        crop_debug=crop_debug,
        headless=headless,
        cookies=cookies,
        platform_name="tumblr",
    )


@app.command()
def login() -> None:
    """Open a browser, log in to Tumblr, then save the session cookies."""
    settings.credentials_file.parent.mkdir(parents=True, exist_ok=True)
    ConsoleFormatter.print_colored(
        "Opening browser — log in to Tumblr, then press Enter here.", "YELLOW", bold=True,
    )
    with sync_playwright() as pw:
        # Fallback: try real Chrome first, then default Chromium
        try:
            browser = pw.chromium.launch(
                headless=False,
                channel="chrome",
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception:
            try:
                browser = pw.chromium.launch(
                    headless=False,
                    args=["--disable-blink-features=AutomationControlled"],
                )
            except Exception:
                browser = pw.firefox.launch(headless=False)

        ctx = browser.new_context(
            viewport=settings.scraper.viewport,
            locale=settings.scraper.locale,
            user_agent=settings.scraper.user_agent,
        )
        page = ctx.new_page()
        page.goto("https://www.tumblr.com/login")
        input("  → After logging in successfully, press Enter here to save cookies and exit…")
        cookies = ctx.cookies()
        browser.close()

    with open(settings.credentials_file, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)
    ConsoleFormatter.print_colored(
        f"Saved {len(cookies)} cookies → {settings.credentials_file}", "GREEN", bold=True,
    )


if __name__ == "__main__":
    app()
