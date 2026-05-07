from typing import List, Dict, Any

from .console import ConsoleFormatter

_SEP = "─" * 64


def print_media(media_list: List[Dict], prefix: str = "") -> None:
    imgs = [m for m in media_list if m["type"] == "image"]
    vids = [m for m in media_list if m["type"] == "video"]
    parts = []
    if imgs:
        parts.append(f"{len(imgs)} image{'s' if len(imgs) > 1 else ''}")
    if vids:
        parts.append(f"{len(vids)} video{'s' if len(vids) > 1 else ''}")
    ConsoleFormatter.print_colored(f"{prefix}  Media: {', '.join(parts)}", "BLUE")
    for m in media_list:
        if m["type"] == "image":
            alt = (" — " + m["alt"]) if m.get("alt") else ""
            ConsoleFormatter.print_colored(f"{prefix}    [img]{alt}", "CYAN")
        elif m["type"] == "video":
            ConsoleFormatter.print_colored(f"{prefix}    [vid] {m['url'][:80]}", "CYAN")


def print_replies(replies: List[Dict], indent: int = 0) -> None:
    prefix = "  " * indent
    for idx, r in enumerate(replies, 1):
        time_str = f"{r.get('time')} ({r.get('timestamp')})"
        print(f"{prefix}--- [#{idx}] ---")
        print(
            f"{prefix}{ConsoleFormatter.format_field('Account', r.get('account', r.get('author')), 'GREEN')}"
        )
        if r.get("replying_to"):
            print(
                f"{prefix}{ConsoleFormatter.format_field('Replying to', '@' + r['replying_to'], 'BLUE')}"
            )
        print(f"{prefix}{ConsoleFormatter.format_field('Time', time_str, 'YELLOW')}")
        print(
            f"{prefix}{ConsoleFormatter.format_field('Content', r.get('text'), 'RESET')}"
        )
        likes_val = r.get("likes", r.get("upvotes", "0"))
        print(
            f"{prefix}"
            f"{ConsoleFormatter.format_field('Likes/Upvotes', likes_val, 'CYAN')} | "
            f"{ConsoleFormatter.format_field('Replies', r.get('reply_count', '0'), 'CYAN')} | "
            f"{ConsoleFormatter.format_field('Reposts', r.get('reposts', '0'), 'CYAN')} | "
            f"{ConsoleFormatter.format_field('Shares', r.get('shares', '0'), 'CYAN')}"
        )
        if r.get("media"):
            print_media(r["media"], prefix)
        if r.get("replies"):
            ConsoleFormatter.print_colored(
                f"{prefix}  ↪ {len(r['replies'])} Replies:", "BLUE"
            )
            print_replies(r["replies"], indent + 2)
        print(f"{prefix}" + "─" * 30)


def print_post(tp: Dict[str, Any]) -> None:
    print("\n" + _SEP)
    ConsoleFormatter.print_colored("THREAD POST", "HEADER", bold=True)
    print(
        ConsoleFormatter.format_field(
            "Account", tp.get("account", tp.get("author")), "GREEN"
        )
    )
    time_str = f"{tp.get('time')} ({tp.get('timestamp')})"
    print(ConsoleFormatter.format_field("Time", time_str, "YELLOW"))
    print(ConsoleFormatter.format_field("Content", tp.get("text"), "RESET"))
    likes_val = tp.get("likes", tp.get("upvotes", "0"))
    print(
        ConsoleFormatter.format_field("Likes/Upvotes", likes_val, "CYAN")
        + "  |  "
        + ConsoleFormatter.format_field("Replies", tp.get("reply_count", "0"), "CYAN")
        + "  |  "
        + ConsoleFormatter.format_field("Views", tp.get("views", "0"), "CYAN")
        + "  |  "
        + ConsoleFormatter.format_field("Follows", tp.get("follows", "0"), "CYAN")
        + "  |  "
        + ConsoleFormatter.format_field("Reposts", tp.get("reposts", "0"), "CYAN")
    )
    if tp.get("media"):
        print_media(tp["media"])
    print(_SEP)
