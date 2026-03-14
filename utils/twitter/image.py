"""
utils/twitter/image.py — Screenshot cropping for Twitter/X posts.

Uses row-wise standard deviation to locate the faint light-gray separator
line above the action-button row (Like / Reply / Repost / Share).
This approach is more reliable than HoughLines for Twitter's 1px
~242-gray separator.
"""
import os
import cv2
import numpy as np
import concurrent.futures
from typing import Dict

from utils.console import ConsoleFormatter

# ── Constants ─────────────────────────────────────────────────────────────────

# Search for separator only in the lower portion of the image
_ACTION_REGION_FRAC = 0.95   # stop searching above this fraction from top
_CONTENT_TOP_FRAC   = 0.20   # don't search in the very top whitespace


# ── Core algorithm ────────────────────────────────────────────────────────────

def _detect_crop_y(img: np.ndarray, debug: bool) -> tuple[int, np.ndarray | None]:
    """Locate the separator row and return (crop_y, optional debug image).

    Scans row-wise std/mean over the middle 60% of the image width to
    avoid side margins / scrollbars / avatars.

    The separator on Twitter Light Mode is a solid ~242-gray line:
        std  < 3.0   (uniform colour, no texture)
        mean ∈ [230, 248]
    """
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    mid_x0, mid_x1 = int(w * 0.2), int(w * 0.8)
    middle = gray[:, mid_x0:mid_x1]

    stds  = np.std(middle,  axis=1)
    means = np.mean(middle, axis=1)

    debug_img = img.copy() if debug else None
    crop_y    = 0

    bottom = int(h * _ACTION_REGION_FRAC)
    top    = int(h * _CONTENT_TOP_FRAC)

    for y in range(bottom, top, -1):
        if stds[y] < 3.0 and 230 <= means[y] <= 248:
            crop_y = y
            break

    if crop_y == 0:
        crop_y = h   # fallback: keep whole image

    if debug and debug_img is not None:
        cv2.line(debug_img, (0, crop_y), (w, crop_y), (0, 255, 0), 3)

    return crop_y, debug_img


# ── Public API ────────────────────────────────────────────────────────────────

def crop_screenshots(
    paths: Dict[str, str],
    out_dir: str,
    settings_screenshot,
    *,
    crop_debug: bool = False,
) -> None:
    """Crop each screenshot at the separator above the action-button row.

    Reads ``settings_screenshot.crop_images``.
    The ``crop_debug`` flag overrides ``settings_screenshot.crop_debug``
    so callers can enable it without mutating the singleton.
    Modifies images in-place. Runs in parallel.
    """
    if not settings_screenshot.crop_images:
        return

    ConsoleFormatter.print_colored(
        f"\n[image] Cropping {len(paths)} screenshots (Twitter)…", "YELLOW", bold=True
    )
    use_debug = crop_debug or getattr(settings_screenshot, "crop_debug", False)

    def _process(key: str, img_path: str) -> None:
        if not os.path.exists(img_path):
            return
        img = cv2.imread(img_path)
        if img is None:
            return

        crop_y, debug_img = _detect_crop_y(img, use_debug)
        cv2.imwrite(img_path, img[:crop_y, :])

        if use_debug and debug_img is not None:
            debug_path = img_path.replace(".png", "_debug.png")
            cv2.imwrite(debug_path, debug_img)

    max_workers = min(len(paths), min((os.cpu_count() or 4) * 2, 8))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_process, k, p) for k, p in paths.items()]
        concurrent.futures.wait(futures)

    ConsoleFormatter.print_colored("Image cropping complete.", "GREEN")
