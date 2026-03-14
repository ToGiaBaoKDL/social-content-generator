"""
pipeline/text_processor.py — Normalize Vietnamese social-media text for TTS.

Handles:
  • Teencode abbreviations ("k" → "không", "ib" → "inbox", "cmt" → "comment")
  • Slang spell-out ("vl" → "vờ lờ", "vcl" → "vờ cờ lờ")
  • Inline single digits ("1 chút" → "một chút")
  • Date patterns ("15/6", "ngày 28/2/2024")
  • Emoticons (:), =), ;(, :3, ^^, :P, xD, …) — removed
  • Emoji (🔥, ❤️, 😂, …) — removed
  • Extra whitespace — collapsed

English words mixed in Vietnamese are left as-is.
"""
import re
from typing import Optional

# ── Teencode → natural form ───────────────────────────────────────────────────
# Sorted longest-first at apply time to avoid partial matches.

_TEENCODE: dict[str, str] = {
    # ── Social-media terms (keep English — TTS reads fine) ────────────────────
    "ib"    : "inbox",
    "cmt"   : "comment",
    "rep"   : "reply",
    "sub"   : "subscribe",
    "fav"   : "favourite",
    "fl"    : "follow",
    "unfl"  : "unfollow",
    "acc"   : "account",
    "noti"  : "notification",
    "ot"    : "overtime",
    "btw"   : "by the way",
    "tbh"   : "to be honest",

    # ── Admin / moderation ────────────────────────────────────────────────────
    "ad"    : "admin",
    "mod"   : "mod",

    # ── Affirmation / negation ────────────────────────────────────────────────
    "k"     : "không",
    "kh"    : "không",
    "ko"    : "không",
    "khg"   : "không",
    "hok"   : "hong",
    "dc"    : "được",
    "đc"    : "được",
    "dk"    : "được",
    "r"     : "rồi",
    "rr"    : "rồi",
    "oke"   : "oke",
    "ok"    : "oke",
    "oce"   : "oke",
    "okie"  : "oke",
    "okila" : "oke",
    "uh"    : "ừ",
    "uk"    : "ừ",
    "um"    : "ừm",
    "uhm"   : "ừm",
    "z"     : "vậy",
    "zay"   : "vậy",
    "òi"    : "rồi",
    "ồi"    : "rồi",

    # ── Pronouns ──────────────────────────────────────────────────────────────
    "mn"    : "mọi người",
    "mk"    : "mình",
    "mik"   : "mình",
    "m"     : "mày",
    "e"     : "em",
    "b"     : "bạn",
    "a"     : "anh",
    "c"     : "chị",
    "t"     : "tao",
    "ng"    : "người",
    "nyc"   : "người yêu cũ",
    "ny"    : "người yêu",
    "gf"    : "bạn gái",
    "bf"    : "bạn trai",
    "ck"    : "chồng",
    "vk"    : "vợ",
    "ngta"  : "người ta",

    # ── Question / particles ──────────────────────────────────────────────────
    "ák"    : "á",
    "ah"    : "à",
    "hả"    : "hả",
    "hử"    : "hử",

    # ── Verbs / adverbs / adjectives ──────────────────────────────────────────
    "vs"    : "với",
    "ns"    : "nói",
    "lm"    : "làm",
    "bt"    : "biết",
    "bth"   : "bình thường",
    "cx"    : "cũng",
    "v"     : "vậy",
    "ntn"   : "như thế nào",
    "pk"    : "phải không",
    "trc"   : "trước",
    "tg"    : "thời gian",
    "nv"    : "nhân viên",
    "sp"    : "sản phẩm",
    "đt"    : "điện thoại",
    "ks"    : "khách sạn",
    "bh"    : "bây giờ",
    "h"     : "giờ",
    "sg"    : "Sài Gòn",
    "hn"    : "Hà Nội",
    "đn"    : "Đà Nẵng",
    "nt"    : "nhắn tin",
    "onl"   : "online",
    "off"   : "offline",
    "nc"    : "nói chuyện",
    "gđ"    : "gia đình",
    "xh"    : "xã hội",
    "mxh"   : "mạng xã hội",
    "ctv"   : "cộng tác viên",
    "cty"   : "công ty",
    "qh"    : "quan hệ",
    "qhtd"  : "quan hệ tình dục",
    "ctrai" : "con trai",
    "cgai"  : "con gái",
    "mqh"   : "mối quan hệ",
    "ce"    : "chị em",

    # ── Expressions / emotions ────────────────────────────────────────────────
    "tks"   : "cảm ơn",
    "thks"  : "cảm ơn",
    "thanks": "cảm ơn",
    "thank" : "cảm ơn",
    "xloi"  : "xin lỗi",
    "sorry" : "xin lỗi",
    "sr"    : "xin lỗi",
    "sry"   : "xin lỗi",
    "plz"   : "làm ơn",
    "pls"   : "làm ơn",
    "haha"  : "ha ha",
    "hihi"  : "hi hi",
    "hehe"  : "hê hê",
    "huhu"  : "hu hu",
    "wkwk"  : "ha ha",
    "lol"   : "ha ha",
    "lmao"  : "ha ha",
    "bruh"  : "trời ơi",

    # ── Slang spell-out (đánh vần từng chữ) ───────────────────────────────────
    "vl"    : "vờ lờ",
    "vloz"  : "vờ lờ",
    "vcl"   : "vờ cờ lờ",
    "vkl"   : "vờ cờ lờ",
    "clgt"  : "cờ lờ gờ tờ",
    "đm"    : "đờ mờ",
    "dm"    : "đờ mờ",
    "đmm"   : "đờ mờ mờ",
    "dmm"   : "đờ mờ mờ",
    "wtf"   : "đờ mờ",
    "cmn"   : "cờ mờ nờ",
    "vlon"  : "vờ lờ",

    # Miscellaneous
    "ko bh": "không bao giờ",
    "dzay": "vậy",
    "khok": "khóc",
    "đ": "đếu",
    "mọe": "mẹ",
    "nma": "nhưng mà",
    "ngok ngêk": "ngốc nghếch",
    "ngok ngek": "ngốc nghếch"
}

# Vietnamese digit words
_DIGIT_WORDS = [
    "không", "một", "hai", "ba", "bốn",
    "năm", "sáu", "bảy", "tám", "chín",
]

# Vietnamese month names for date reading
_MONTH_NAMES = [
    "", "tháng một", "tháng hai", "tháng ba", "tháng tư",
    "tháng năm", "tháng sáu", "tháng bảy", "tháng tám",
    "tháng chín", "tháng mười", "tháng mười một", "tháng mười hai",
]

# Emoticon patterns — longest matches first!
_RE_EMOTICONS = re.compile(
    r"(?::['\"]?\s*\)+)"                         # :))) :'))
    r"|(?::['\"]?\s*\(+)"                        # :(( :'(
    r"|(?:=\s*\)+)"                              # =)))
    r"|(?:;\s*\)+)"                              # ;)))
    r"|(?:;\s*\(+)"                              # ;((
    r"|(?::\s*3+)"                               # :333
    r"|(?:<\s*3+)"                               # <3 <333
    r"|(?::\s*[vV])"                             # :v :V
    r"|(?::\s*\|\|)"                             # :||
    r"|(?:[:;=xX>]\s*[')(\-DPp3OoS*|/\\@#$])"    # western :-) ;( =D xD
    r"|(?:[')(\-]\s*[:;=])"                      # reversed (: )= );
    r"|(?:\^[\^_]+\^?)"                          # ^^ ^_^ ^o^
    r"|(?:[TtQq][\._][TtQq])"                   # T_T Q_Q
    r"|(?:>[._]<)"                               # >_< >.<
    r"|(?:-[._]-)"                               # -_- -.-
    r"|(?:\){2,})"                               # standalone )))
    r"|(?:\({2,})"                               # standalone (((
    r"|(?:~+)"                                   # trailing ~~~
)

# Emoji regex — matches most Unicode emoji
_RE_EMOJI = re.compile(
    "["
    "\U0001F600-\U0001F64F"  # emoticons
    "\U0001F300-\U0001F5FF"  # symbols & pictographs
    "\U0001F680-\U0001F6FF"  # transport & map
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U00002702-\U000027B0"  # dingbats
    "\U000024C2-\U0001F251"  # enclosed chars
    "\U0001F900-\U0001F9FF"  # supplemental symbols
    "\U0001FA00-\U0001FA6F"  # chess symbols
    "\U0001FA70-\U0001FAFF"  # symbols extended-A
    "\U00002600-\U000026FF"  # misc symbols
    "\U0000FE00-\U0000FE0F"  # variation selectors
    "\U0000200D"             # zero-width joiner
    "\U0000200B-\U0000200F"  # zero-width space etc.
    "\U00000023\U0000FE0F?\U000020E3"  # keycaps
    "]+", flags=re.UNICODE,
)

# ── Private helpers ───────────────────────────────────────────────────────────

def _expand_patterns(text: str) -> str:
    """Expand specific linguistic patterns (ranges, amounts) before deletion operations."""
    text = re.sub(r'(\d+)\s*~\s*(\d+)', r'\1 tới \2', text)
    text = re.sub(r'(\d+)\s*tr\b', r'\1 triệu', text, flags=re.IGNORECASE)
    text = re.sub(r'(\d+)\s*\(\s*tr\s*\)', r'\1 triệu', text, flags=re.IGNORECASE)
    return text

def _remove_emoji(text: str) -> str:
    """Replace all Unicode emoji with a dot."""
    return _RE_EMOJI.sub(".", text)

def _remove_emoticons(text: str) -> str:
    """Replace text-based emoticons like :) ;( =)) :3 ^^ T_T with a dot."""
    return _RE_EMOTICONS.sub(".", text)

def _expand_dates(text: str) -> str:
    """
    Convert date patterns to readable Vietnamese.
      "15/6"       → "ngày mười lăm tháng sáu"
      "28/2/2024"  → "ngày hai mươi tám tháng hai năm 2024"
    """
    def _day_word(d: int) -> str:
        if d < 10:
            return _DIGIT_WORDS[d]
        if d == 10:
            return "mười"
        if d < 20:
            ones = d % 10
            return "mười " + ("lăm" if ones == 5 else _DIGIT_WORDS[ones] if ones else "")
        tens = d // 10
        ones = d % 10
        result = _DIGIT_WORDS[tens] + " mươi"
        if ones == 1:
            result += " mốt"
        elif ones == 5:
            result += " lăm"
        elif ones:
            result += " " + _DIGIT_WORDS[ones]
        return result.strip()

    def _replace_full(m: re.Match) -> str:
        prefix_ngay = m.group("pre_f") is not None
        d, mo, y = int(m.group("d_f")), int(m.group("mo_f")), m.group("y_f")
        if mo < 1 or mo > 12 or d < 1 or d > 31:
            return m.group()
        day_str = _day_word(d)
        parts = [f"ngày {day_str}" if not prefix_ngay else day_str, _MONTH_NAMES[mo]]
        if y:
            parts.append(f"năm {y}")
        return " ".join(parts)

    def _replace_short(m: re.Match) -> str:
        prefix_ngay = m.group("pre_s") is not None
        d, mo = int(m.group("d_s")), int(m.group("mo_s"))
        if mo < 1 or mo > 12 or d < 1 or d > 31:
            return m.group()
        day_str = _day_word(d)
        return f"{day_str} {_MONTH_NAMES[mo]}" if prefix_ngay else f"ngày {day_str} {_MONTH_NAMES[mo]}"

    # dd/mm/yyyy first (longer match), optionally preceded by "ngày"
    text = re.sub(
        r"(?:(?P<pre_f>ngày)\s+)?\b(?P<d_f>\d{1,2})/(?P<mo_f>\d{1,2})/(?P<y_f>\d{4})\b",
        _replace_full, text,
    )
    # dd/mm
    text = re.sub(
        r"(?:(?P<pre_s>ngày)\s+)?\b(?P<d_s>\d{1,2})/(?P<mo_s>\d{1,2})\b",
        _replace_short, text,
    )
    return text

def _expand_numbers(text: str) -> str:
    """Replace standalone single digits (0–9) with Vietnamese words."""
    def _sub(m: re.Match) -> str:
        n = int(m.group())
        return _DIGIT_WORDS[n] if n < len(_DIGIT_WORDS) else m.group()
    return re.sub(r"\b(\d)\b", _sub, text)

def _expand_teencode(text: str) -> str:
    """Replace known abbreviations, longest match first, word-boundary aware."""
    text = text.lower()

    for abbr, full in sorted(_TEENCODE.items(), key=lambda x: -len(x[0])):
        pattern = r"(?<!\w)" + re.escape(abbr) + r"(?!\w)"
        text = re.sub(pattern, full, text)
    return text

def _clean(text: str) -> str:
    """Collapse newlines and multiple spaces into a single space, and strip."""
    text = text.replace('\n', ' ').replace('\r', ' ')
    return re.sub(r"\s{2,}", " ", text).strip()

# ── Public API ────────────────────────────────────────────────────────────────

def normalize_for_tts(text: Optional[str]) -> str:
    """
    Normalize Vietnamese social-media text for TTS synthesis.

    Pipeline (order matters):
        1. Remove emoji (🔥❤️😂…)
        2. Remove text emoticons (:) =)) ;( :3 ^^ T_T…)
        3. Expand date patterns (15/6 → "ngày mười lăm tháng sáu")
        4. Expand single digits 0–9 → Vietnamese words
        5. Expand teencode abbreviations → readable form
        6. Collapse whitespace

    Mixed Vietnamese-English is left untouched.
    Returns "" if input is None or empty.
    """
    if not text:
        return ""
    text = _expand_patterns(text)
    text = _remove_emoji(text)
    text = _remove_emoticons(text)
    # Collapse multiple dots (and spaces between them) into a single dot
    text = re.sub(r'(?:\s*\.){2,}', '.', text)
    text = _expand_dates(text)
    text = _expand_teencode(text)
    text = _expand_numbers(text)
    return _clean(text)
