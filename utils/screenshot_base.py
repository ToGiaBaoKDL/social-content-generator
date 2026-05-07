import json
import os
import re
from typing import Dict, List, Optional, Tuple

_VALID_SAME_SITE = {"Strict", "Lax", "None"}
_SAME_SITE_MAP = {
    "no_restriction": "None",
    "unspecified": "Lax",
    "lax": "Lax",
    "strict": "Strict",
    "none": "None",
}


def normalize_cookies(cookies: list) -> list:
    result = []
    for raw in cookies:
        c = dict(raw)
        ss = c.get("sameSite") or ""
        if ss not in _VALID_SAME_SITE:
            c["sameSite"] = _SAME_SITE_MAP.get(ss.lower(), "Lax")
        result.append(c)
    return result


def load_cookies(cookies_file: Optional[str], ctx) -> None:
    if cookies_file and os.path.exists(cookies_file):
        with open(cookies_file, "r", encoding="utf-8") as f:
            try:
                # Add raw directly first (Playwright handles types mostly fine now)
                ctx.add_cookies(json.load(f))
            except Exception:
                # Fallback to normalized if there are old type errors
                f.seek(0)
                ctx.add_cookies(normalize_cookies(json.load(f)))


def sanitize(s: str, max_len: int = 40) -> str:
    return re.sub(r"[^\w\-]", "_", s)[:max_len]


def full_url(url: str, base_url: str) -> str:
    return url if url.startswith("http") else base_url + url


def build_jobs(
    thread_url: str,
    filtered_replies: List[Dict],
    out_dir: str,
    base_url: str,
    account_key: str = "account",
) -> List[Tuple[str, str, str]]:
    jobs: List[Tuple[str, str, str]] = [
        (thread_url, os.path.join(out_dir, "00_main.png"), "main"),
    ]
    for idx, reply in enumerate(filtered_replies, start=1):
        post_url = reply.get("post_url") or ""
        if not post_url:
            continue
        account = sanitize(reply.get(account_key, "unknown"))
        reply_key = f"reply_{idx - 1}"
        jobs.append(
            (
                full_url(post_url, base_url),
                os.path.join(out_dir, f"{idx:02d}_{account}.png"),
                reply_key,
            )
        )
        for jdx, sub in enumerate(reply.get("replies", [])):
            sub_url = sub.get("post_url") or ""
            if not sub_url:
                continue
            sub_acc = sanitize(sub.get(account_key, "unknown"))
            jobs.append(
                (
                    full_url(sub_url, base_url),
                    os.path.join(
                        out_dir, f"{idx:02d}_{account}_sub_{jdx:02d}_{sub_acc}.png"
                    ),
                    f"{reply_key}_sub_{jdx}",
                )
            )
    return jobs
