"""
pipeline/text_processor.py — Normalize social-media text for English TTS.

Handles:
  • Expanding common abbreviations ("w/" -> "with", "rn" -> "right now")
  • Removing URLs
  • Handling Hashtags (removes the '#' symbol so it reads the word naturally)
  • Emoticons (:), =), ;(, :3, ^^, :P, xD, …) — removed
  • Emoji (🔥, ❤️, 😂, …) — removed
  • Extra whitespace — collapsed
"""
import re
from typing import Optional

# ── English Abbreviations → natural form ───────────────────────────────────────
# Sorted longest-first at apply time to avoid partial matches.
_ABBREVIATIONS: dict[str, str] = {
    "wdyt": "what do you think",
    "fwiw": "for what it's worth",
    "icymi": "in case you missed it",
    "tbh": "to be honest",
    "imo": "in my opinion",
    "imho": "in my humble opinion",
    "afaik": "as far as i know",
    "smh": "shaking my head",
    "ngl": "not gonna lie",
    "idk": "i don't know",
    "idc": "i don't care",
    "nvm": "nevermind",
    "fr": "for real",
    "rn": "right now",
    "w/": "with",
    "w/out": "without",
    "b/c": "because",
    "btw": "by the way",
    "omg": "oh my god",
    "wtf": "what the f***",
    "stfu": "shut the f*** up",
    "lmao": "laughing my ass off",
    "lmfao": "laughing my f***ing ass off",
    "lol": "laughing out loud",
    "brb": "be right back",
    "gtg": "got to go",
    "ikr": "i know right",
    "ofc": "of course",
}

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

# URL matching regex
_RE_URL = re.compile(r"http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\(\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+")

# ── Private helpers ───────────────────────────────────────────────────────────

def _remove_urls(text: str) -> str:
    """Strip URLs since TTS reading them out is annoying."""
    return _RE_URL.sub("", text)

def _remove_emoji(text: str) -> str:
    """Strip all Unicode emoji."""
    return _RE_EMOJI.sub("", text)

def _remove_emoticons(text: str) -> str:
    """Strip text-based emoticons like :) ;( =)) :3 ^^ T_T."""
    return _RE_EMOTICONS.sub("", text)

def _clean_hashtags_and_mentions(text: str) -> str:
    """
    Remove the # symbol from hashtags so it reads naturally.
    Leave @mentions as is, or strip the @ depending on preference.
    Here we remove the # so '#Twitter' -> 'Twitter'.
    """
    text = re.sub(r'#(\w+)', r'\1', text)
    return text

def _expand_abbreviations(text: str) -> str:
    """Replace known abbreviations, longest match first, word-boundary aware."""
    # We want to do a case-insensitive replacement but preserve original casing ideally.
    # For simplicity, lowercase the whole text if abbreviations are aggressive.
    # We will just do a standard regex substitution.
    for abbr, full in sorted(_ABBREVIATIONS.items(), key=lambda x: -len(x[0])):
        pattern = r"(?<!\w)" + re.escape(abbr) + r"(?!\w)"
        text = re.sub(pattern, full, text, flags=re.IGNORECASE)
    return text

def _clean(text: str) -> str:
    """Collapse multiple spaces and strip."""
    return re.sub(r"\s{2,}", " ", text).strip()

# ── Public API ────────────────────────────────────────────────────────────────

def normalize_for_tts(text: Optional[str]) -> str:
    """
    Normalize English social-media text for TTS synthesis.

    Pipeline (order matters):
        1. Remove URLs
        2. Remove emoji (🔥❤️😂…)
        3. Remove text emoticons (:) =)) ;( :3 ^^ T_T…)
        4. Clean hashtags (#Crypto -> Crypto)
        5. Expand abbreviations (tbh -> to be honest)
        6. Collapse whitespace

    Returns "" if input is None or empty.
    """
    if not text:
        return ""

    text = _remove_urls(text)
    text = _remove_emoji(text)
    text = _remove_emoticons(text)
    text = _clean_hashtags_and_mentions(text)
    text = _expand_abbreviations(text)

    return _clean(text)
