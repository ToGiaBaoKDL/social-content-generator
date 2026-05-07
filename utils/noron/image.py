"""
utils/noron/image.py — Screenshot cropping for Noron.vn posts.

Crops the top navigation/header bar from Noron screenshots using
saturation-based detection.
"""

import os
import concurrent.futures
from typing import Dict, List, Tuple

import cv2
import numpy as np

from utils.console import ConsoleFormatter


HEADER_SCAN_ROWS: int = 120
HEADER_MIN_SAT: int = 80
HEADER_ROW_FRAC: float = 0.40
WHITE_THRESH: int = 240


# ── Internal helpers ──────────────────────────────────────────────────────────


def _detect_header_bottom(img: np.ndarray) -> int:
    scan = img[:HEADER_SCAN_ROWS]
    n_rows = scan.shape[0]
    hsv = cv2.cvtColor(scan, cv2.COLOR_BGR2HSV)
    sat = hsv[:, :, 1]

    last_header_row = -1
    for y in range(n_rows):
        frac = np.mean(sat[y] >= HEADER_MIN_SAT)
        if frac >= HEADER_ROW_FRAC:
            last_header_row = y

    if last_header_row < 0:
        return 0

    # Extend past the last detected header row to include any thin border/shadow
    bottom = last_header_row + 1
    # Keep walking while rows are mostly white (shadow/margin below header)
    while bottom < n_rows:
        frac_white = np.mean(np.all(img[bottom] >= WHITE_THRESH, axis=1))
        if frac_white < 0.85:
            break
        bottom += 1

    return bottom


def _process_single(img_path: str, crop_debug: bool) -> List[str]:
    """Crop header and return the processed image path."""
    img = cv2.imread(img_path)
    if img is None:
        return []

    # ── 1. Crop Noron header ────────────────────────────────────────────────
    header_bottom = _detect_header_bottom(img)
    if header_bottom > 0:
        img = img[header_bottom:]

    if crop_debug:
        debug_path = img_path.replace(".png", "_hdr_debug.png")
        dbg = img.copy()
        cv2.line(dbg, (0, 0), (dbg.shape[1], 0), (0, 255, 0), 4)
        cv2.imwrite(debug_path, dbg)

    cv2.imwrite(img_path, img)
    return [img_path]


# ── Public API ────────────────────────────────────────────────────────────────


def crop_screenshots(
    paths: Dict[str, str],
    out_dir: str,
    settings_screenshot,
    *,
    crop_debug: bool = False,
) -> Dict[str, str]:

    if not settings_screenshot.crop_images:
        return paths

    ConsoleFormatter.print_colored(
        f"\n[image] Processing {len(paths)} screenshots (Noron)…", "YELLOW", bold=True
    )
    use_debug = crop_debug or getattr(settings_screenshot, "crop_debug", False)

    result: Dict[str, str] = {}

    def _process(key: str, img_path: str) -> Tuple[str, List[str]]:
        if not os.path.exists(img_path):
            return key, []
        return key, _process_single(img_path, use_debug)

    max_workers = min(len(paths), min((os.cpu_count() or 4) * 2, 8))
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_process, k, p): k for k, p in paths.items()}
        for fut in concurrent.futures.as_completed(futures):
            key, out_paths = fut.result()
            if not out_paths:
                continue
            result[key] = out_paths[0]

    total_out = len(result)
    ConsoleFormatter.print_colored(
        f"Image processing complete → {total_out} file(s).", "GREEN"
    )
    return result
