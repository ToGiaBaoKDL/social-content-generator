import copy
import time
import typer
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from utils.console import ConsoleFormatter
from utils.display import print_post, print_replies
from utils.manifest import build_manifest


@dataclass
class PipelineConfig:
    settings: Any
    author_key: str = "account"
    screenshot_fn: Optional[Callable] = None
    tts_fn: Optional[Callable] = None
    video_fn: Optional[Callable] = None
    crop_fn: Optional[Callable] = None
    artifact_dir_fn: Optional[Callable] = None
    save_post_fn: Optional[Callable] = None
    project_root: str = ""
    tts_extra: Dict[str, Any] = field(default_factory=dict)


def run_pipeline(
    *,
    scraper_fn: Callable,
    url: str,
    cfg: PipelineConfig,
    screenshot: bool = True,
    tts: bool = False,
    video: bool = False,
    voice: Optional[str] = None,
    verbose: bool = False,
    crop_debug: bool = False,
    cookies: Optional[str] = None,
    headless: bool = False,
    platform_name: str = "",
) -> None:
    if video:
        tts = True
        screenshot = True
    if tts:
        screenshot = True
    settings = cfg.settings
    start_time = time.time()
    ConsoleFormatter.print_colored(f"Scraping: {url}", "YELLOW", bold=True)
    data = scraper_fn(url)
    if not data:
        ConsoleFormatter.print_colored("Could not extract data!", "RED", bold=True)
        raise typer.Exit(code=1)
    tp = data["thread_post"]
    # Work on a deep copy so we don't mutate the raw scrape data
    filtered: List[Dict] = copy.deepcopy(tp.get("replies", []))
    max_subs = settings.video.max_sub_replies
    for r in filtered:
        if "replies" in r and len(r["replies"]) > max_subs:
            r["replies"] = r["replies"][:max_subs]
    if verbose:
        print_post(tp)
        ConsoleFormatter.print_colored(
            f"\nALL REPLIES ({len(filtered)} top-level):", "HEADER", bold=True
        )
        print_replies(filtered)
    scrape_time = time.time() - start_time
    ConsoleFormatter.print_colored(f"-> Scrape finished in {scrape_time:.2f}s", "CYAN")
    author = tp.get(cfg.author_key, "unknown")
    out_dir = cfg.artifact_dir_fn(cfg.project_root, author, url)
    json_path = cfg.save_post_fn(data, out_dir)
    ConsoleFormatter.print_colored(f"\nSaved JSON → {json_path}", "GREEN", bold=True)
    if not screenshot:
        return
    if not filtered:
        ConsoleFormatter.print_colored(
            "No replies passed threshold — screenshotting main post only.", "YELLOW"
        )
    else:
        ConsoleFormatter.print_colored(
            f"\nScreenshotting {len(filtered)} replies → {out_dir}/",
            "YELLOW",
            bold=True,
        )
    ss_start = time.time()
    paths = cfg.screenshot_fn(
        thread_url=url,
        filtered_replies=filtered,
        thread_post=tp,
        out_dir=out_dir,
        cookies_file=cookies,
        headless=headless,
        timeout_ms=settings.screenshot.timeout_ms,
        slow_mo=settings.screenshot.slow_mo,
    )
    ss_time = time.time() - ss_start
    ConsoleFormatter.print_colored(
        f"Saved {len(paths)} screenshots → {out_dir}/", "GREEN", bold=True
    )
    ConsoleFormatter.print_colored(f"-> Screenshots finished in {ss_time:.2f}s", "CYAN")
    if cfg.crop_fn and settings.screenshot.crop_images:
        cfg.crop_fn(paths, out_dir, crop_debug=crop_debug)
    manifest = build_manifest(tp, filtered, paths, out_dir)
    ConsoleFormatter.print_colored(f"Saved manifest.json → {out_dir}/", "GREEN")
    if tts and cfg.tts_fn:
        ConsoleFormatter.print_colored(
            f"\nGenerating audio ({len(manifest)} entries, normalize=True)…",
            "YELLOW",
            bold=True,
        )
        tts_start = time.time()
        cfg.tts_fn(manifest, out_dir, voice=voice, normalize=True, **cfg.tts_extra)
        tts_time = time.time() - tts_start
        ConsoleFormatter.print_colored("Audio generation complete.", "GREEN", bold=True)
        ConsoleFormatter.print_colored(f"-> TTS finished in {tts_time:.2f}s", "CYAN")
    if video and cfg.video_fn:
        vid_start = time.time()
        cfg.video_fn(manifest, out_dir)
        vid_time = time.time() - vid_start
        ConsoleFormatter.print_colored(
            f"-> Video rendering finished in {vid_time:.2f}s", "CYAN"
        )
    total_time = time.time() - start_time
    ConsoleFormatter.print_colored(
        f"\n== Pipeline complete in {total_time:.2f}s ==", "HEADER", bold=True
    )
