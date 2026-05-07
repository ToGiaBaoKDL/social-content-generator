"""
utils/tumblr/image.py — Screenshot cropping for Tumblr posts.

Tumblr posts have a clean card layout. We crop out the bottom action bar
(reblog/like buttons) using horizontal separator detection.
"""

import os
import cv2
import numpy as np
import concurrent.futures
from typing import Dict

from utils.console import ConsoleFormatter

# ── Constants ─────────────────────────────────────────────────────────────────

_ACTION_REGION_FRAC = 0.95
_CONTENT_TOP_FRAC = 0.20


# ── Core algorithm ────────────────────────────────────────────────────────────


def _detect_crop_y(img: np.ndarray, debug: bool) -> tuple[int, np.ndarray | None]:
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    mid_x0, mid_x1 = int(w * 0.2), int(w * 0.8)
    middle = gray[:, mid_x0:mid_x1]

    stds = np.std(middle, axis=1)
    means = np.mean(middle, axis=1)

    debug_img = img.copy() if debug else None
    crop_y = 0

    bottom = int(h * _ACTION_REGION_FRAC)
    top = int(h * _CONTENT_TOP_FRAC)

    for y in range(bottom, top, -1):
        if stds[y] < 3.0 and 220 <= means[y] <= 255:
            crop_y = y
            break

    if crop_y == 0:
        crop_y = h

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
    if not settings_screenshot.crop_images:
        return

    ConsoleFormatter.print_colored(
        f"\n[image] Cropping {len(paths)} screenshots (Tumblr)…", "YELLOW", bold=True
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
