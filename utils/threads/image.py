"""
utils/threads/image.py — Screenshot cropping for Threads posts.

Uses HoughLinesP to detect the horizontal separator line above the
action-button row (Like / Reply / Repost / Share / …).
Runs in parallel via ThreadPoolExecutor for speed.
"""

import os
import cv2
import numpy as np
import concurrent.futures
from typing import Dict

from utils.console import ConsoleFormatter


# ── Core algorithm ────────────────────────────────────────────────────────────


def _detect_crop_y(img: np.ndarray, debug: bool) -> tuple[int, np.ndarray | None]:
    """Locate the lowest significant horizontal line and return (crop_y, debug_img)."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(
        edges,
        1,
        np.pi / 180,
        threshold=100,
        minLineLength=img.shape[1] * 0.5,
        maxLineGap=10,
    )

    crop_y = 0
    debug_img = img.copy() if debug else None

    if lines is not None:
        for line in lines:
            x1, y1, x2, y2 = line[0]
            if abs(y1 - y2) <= 2:  # nearly perfectly horizontal
                if debug and debug_img is not None:
                    cv2.line(debug_img, (x1, y1), (x2, y2), (0, 0, 255), 2)
                # Pick the *lowest* line that isn't at the very bottom margin
                if crop_y < y1 < img.shape[0] - 10:
                    crop_y = y1

    if crop_y == 0:
        crop_y = img.shape[0]  # fallback: keep whole image

    if debug and debug_img is not None:
        cv2.line(debug_img, (0, crop_y), (img.shape[1], crop_y), (0, 255, 0), 2)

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
    Runs in parallel. Modifies images in-place.
    """
    if not settings_screenshot.crop_images:
        return

    ConsoleFormatter.print_colored(
        f"\n[image] Cropping {len(paths)} screenshots (Threads)…", "YELLOW", bold=True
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
            cv2.imwrite(img_path.replace(".png", "_debug.png"), debug_img)

    max_workers = min(len(paths), min((os.cpu_count() or 4) * 2, 8))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_process, k, p) for k, p in paths.items()]
        concurrent.futures.wait(futures)

    ConsoleFormatter.print_colored("Image cropping complete.", "GREEN")
