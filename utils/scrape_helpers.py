import re


def intercept_route(route, fetch_media: bool) -> None:
    """Playwright route handler: block fonts (and optionally images/media)."""
    blocked = ["font"] if fetch_media else ["font", "image", "media"]
    route.abort() if route.request.resource_type in blocked else route.continue_()


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"(\s*\n\d+\s*\n/\s*\n\d+\s*)$", "", text).strip()
    text = re.sub(r"\s*\n(Dịch|Translate)$", "", text).strip()
    return text


def parse_metrics(text: str) -> int:
    if not text or text == "0":
        return 0
    text = text.strip().upper()
    if text[-1] in ("K", "M", "B"):
        val_str = text[:-1].replace(",", ".")
        multiplier = {"K": 1e3, "M": 1e6, "B": 1e9}[text[-1]]
        try:
            return int(float(val_str) * multiplier)
        except ValueError:
            return 0
    val_clean = text.replace(",", "").replace(".", "")
    try:
        return int(val_clean)
    except ValueError:
        return 0
