"""
utils/browser_stealth.py — Playwright anti-detection helpers (Phase 1).

Provides:
  • launch_browser()          — Chromium launch with stealth args + channel="chrome"
  • new_stealth_context()     — BrowserContext with timezone, geo, locale, headers
  • inject_stealth_scripts()  — JS patches (viewport / screen spoofing)
  • random_delay()            — Gaussian sleep for human-like timing

Usage:
    from utils.browser_stealth import launch_browser, new_stealth_context, inject_stealth_scripts

    browser = launch_browser(pw, headless=headless, slow_mo=slow_mo)
    context = new_stealth_context(
        browser,
        viewport={"width": 1280, "height": 800},
        locale="vi-VN",
        user_agent="...",
    )
    page = context.new_page()
    inject_stealth_scripts(page, viewport={"width": 1280, "height": 800})
"""

import random
import time
from typing import Dict, Any, Optional

from playwright.sync_api import Browser, BrowserContext, Page
from utils.console import ConsoleFormatter

# ── Launch args to reduce automation fingerprint ────────────────────────────────

STEALTH_LAUNCH_ARGS = [
    "--disable-blink-features=AutomationControlled",
    "--disable-features=IsolateOrigins,site-per-process,BlockInsecurePrivateNetworkRequests",
    "--disable-site-isolation-trials",
    "--disable-dev-shm-usage",
    "--disable-gpu",
    "--no-first-run",
    "--no-default-browser-check",
    "--password-store=basic",
    "--use-mock-keychain",
    "--force-webrtc-ip-handling-policy=default_public_and_private_interfaces",
    "--disable-background-networking",
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-breakpad",
    "--disable-component-update",
    "--disable-default-apps",
    "--disable-features=TranslateUI",
    "--disable-hang-monitor",
    "--disable-ipc-flooding-protection",
    "--disable-popup-blocking",
    "--disable-prompt-on-repost",
    "--disable-renderer-backgrounding",
    "--force-color-profile=srgb",
    "--metrics-recording-only",
    "--mute-audio",
]

# When running as root (e.g. Docker) Chromium refuses to start without --no-sandbox.
# This is added automatically by launch_browser() if os.getuid() == 0.

# ── Locale → timezone / geo mapping ───────────────────────────────────────────

TIMEZONE_MAP = {
    "vi-VN": ("Asia/Ho_Chi_Minh", {"latitude": 10.8231, "longitude": 106.6297}),
    "en-US": ("America/New_York", {"latitude": 40.7128, "longitude": -74.0060}),
    "en-GB": ("Europe/London", {"latitude": 51.5074, "longitude": -0.1278}),
}

# Fallback any locale starting with "vi-" or "en-"


def _resolve_locale(locale: str) -> tuple:
    if locale in TIMEZONE_MAP:
        return TIMEZONE_MAP[locale]
    if locale.lower().startswith("vi"):
        return TIMEZONE_MAP["vi-VN"]
    return TIMEZONE_MAP["en-US"]


# ── Browser launch helper ─────────────────────────────────────────────────────


def launch_browser(
    pw,
    *,
    headless: bool = False,
    slow_mo: Optional[int] = None,
    channel: Optional[str] = "chrome",
) -> Browser:
    """Launch Chromium with stealth args, preferring real Chrome when available."""
    import os

    args = list(STEALTH_LAUNCH_ARGS)
    if os.geteuid() == 0 if hasattr(os, "geteuid") else False:
        args.append("--no-sandbox")

    launch_kwargs: Dict[str, Any] = {
        "headless": headless,
        "args": args,
    }
    if channel:
        launch_kwargs["channel"] = channel
    if slow_mo is not None:
        launch_kwargs["slow_mo"] = slow_mo

    try:
        browser = pw.chromium.launch(**launch_kwargs)
        ConsoleFormatter.print_colored(
            f"Browser launched (channel={channel or 'chromium'}, headless={headless})",
            "GREEN",
        )
        return browser
    except Exception as exc:
        ConsoleFormatter.print_colored(
            f"Chrome channel failed ({exc}), falling back to pure Chromium…",
            "YELLOW",
        )
        launch_kwargs.pop("channel", None)
        return pw.chromium.launch(**launch_kwargs)


# ── Stealth context helper ────────────────────────────────────────────────────


def new_stealth_context(
    browser: Browser,
    *,
    viewport: Dict[str, int],
    locale: str,
    user_agent: str,
    color_scheme: str = "light",
    permissions: Optional[list] = None,
) -> BrowserContext:
    """Create a BrowserContext with anti-detection settings."""
    timezone_id, geo = _resolve_locale(locale)

    # Accept-Language header must match locale
    accept_lang = locale.replace("-", "_")
    extra_headers = {
        "Accept-Language": f"{accept_lang},en-US;q=0.9",
    }

    ctx = browser.new_context(
        viewport=viewport,
        locale=locale,
        user_agent=user_agent,
        timezone_id=timezone_id,
        geolocation=geo,
        permissions=permissions or ["notifications"],
        color_scheme=color_scheme,
        extra_http_headers=extra_headers,
    )
    return ctx


# ── JS stealth injection (viewport / screen spoofing) ─────────────────────────

_VIEWPORT_SPOOF_JS = """
(() => {
    const vw = {{VIEWPORT_WIDTH}};
    const vh = {{VIEWPORT_HEIGHT}};
    const dpr = {{DPR}};

    // Spoof screen dimensions to match viewport + realistic toolbar
    const toolbarH = 80;
    const chromeW = 20;
    Object.defineProperty(window.screen, 'width', { get: () => vw });
    Object.defineProperty(window.screen, 'height', { get: () => vh });
    Object.defineProperty(window.screen, 'availWidth', { get: () => vw });
    Object.defineProperty(window.screen, 'availHeight', { get: () => vh - toolbarH });
    Object.defineProperty(window.screen, 'colorDepth', { get: () => 24 });
    Object.defineProperty(window.screen, 'pixelDepth', { get: () => 24 });

    // window.outer must be slightly larger than inner (viewport)
    Object.defineProperty(window, 'outerWidth', { get: () => vw + chromeW });
    Object.defineProperty(window, 'outerHeight', { get: () => vh + toolbarH });
    Object.defineProperty(window, 'devicePixelRatio', { get: () => dpr });
})();
"""


_LANGUAGES_SPOOF_JS = """
(() => {
    const locale = "{{LOCALE}}";
    const primary = locale.replace(/_/g, '-');
    Object.defineProperty(navigator, 'languages', {
        get: () => [primary, "en-US", "en"],
    });
})();
"""


def inject_stealth_scripts(
    page: Page,
    *,
    viewport: Dict[str, int],
    locale: str,
    device_scale_factor: int = 1,
) -> None:
    """Inject JS init scripts to patch automation leaks before any page load."""
    dpr = device_scale_factor or 1

    vp_script = (
        _VIEWPORT_SPOOF_JS.replace("{{VIEWPORT_WIDTH}}", str(viewport["width"]))
        .replace("{{VIEWPORT_HEIGHT}}", str(viewport["height"]))
        .replace("{{DPR}}", str(dpr))
    )
    page.add_init_script(vp_script)

    lang_script = _LANGUAGES_SPOOF_JS.replace("{{LOCALE}}", locale)
    page.add_init_script(lang_script)


# ── Human-like timing helper ──────────────────────────────────────────────────


def random_delay(base: float = 2.0, sigma: float = 0.5, min_val: float = 0.3) -> None:
    """Sleep for a gaussian-distributed duration (clamped at min_val)."""
    duration = max(min_val, random.gauss(base, sigma))
    time.sleep(duration)
