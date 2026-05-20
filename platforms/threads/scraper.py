import os
import re
from typing import Dict, Any, List, Optional
from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import load_cookies, full_url
from utils.scrape_helpers import clean_text, intercept_route, parse_metrics
from utils.browser_stealth import (
    launch_browser,
    new_stealth_context,
    inject_stealth_scripts,
    random_delay,
)


class ThreadsScraper:
    def __init__(
        self,
        headless: bool = False,
        timeout_ms: int = 15000,
        max_scrolls: int = 15,
        sub_reply_max_scrolls: int = 3,
        fetch_media: bool = False,
        cookies_file: Optional[str] = None,
        group_author_posts: bool = False,
        slow_mo: int = 50,
        scroll_step: int = 3000,
        sleep_time: float = 2.0,
        sub_scroll_step: int = 2000,
        sub_sleep_time: float = 1.5,
        initial_sleep: float = 3.0,
        user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        viewport: Dict[str, int] = {"width": 1280, "height": 800},
        locale: str = "vi-VN",
        min_likes: int = 100,
        min_sub_likes: int = 0,
        browser_channel: Optional[str] = "chrome",
    ):
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.max_scrolls = max_scrolls
        self.browser_channel = browser_channel
        self.sub_reply_max_scrolls = sub_reply_max_scrolls
        self.fetch_media = fetch_media
        self.cookies_file = cookies_file
        self.group_author_posts = group_author_posts
        self.slow_mo = slow_mo
        self.scroll_step = scroll_step
        self.sleep_time = sleep_time
        self.sub_scroll_step = sub_scroll_step
        self.sub_sleep_time = sub_sleep_time
        self.initial_sleep = initial_sleep
        self.user_agent = user_agent
        self.viewport = viewport
        self.locale = locale
        self.min_likes = min_likes
        self.min_sub_likes = min_sub_likes
        self._visited_urls: set = set()
        self._collected_posts: set = set()

    def _extract_block_js(self):
        fetch_media_js = "true" if self.fetch_media else "false"
        return f"""(block) => {{
            const accountLinks = block.querySelectorAll('a[href^="/@"]');
            let account = "";
            for (const link of accountLinks) {{
                const txt = link.innerText.trim();
                if (txt) {{ account = txt; break; }}
            }}
            if (!account) return null;
            const timeNode = block.querySelector('time');
            const time_text = timeNode ? timeNode.innerText.trim() : '';
            const timestamp = timeNode ? timeNode.getAttribute('datetime') : null;
            const SKIP = ['\u00b7', 'T\u00e1c gi\u1ea3', 'H\u00e0ng \u0111\u1ea7u', 'Xem ho\u1ea1t \u0111\u1ed9ng', 'Tr\u1ea3 l\u1eddi'];
            if (time_text) SKIP.push(time_text);
            const allSpans = Array.from(block.querySelectorAll('span[dir="auto"]'));
            let contentParts = [];
            let metrics = [];
            let replying_to = null;
            const metricRe = /^\\d[\\d,.]*[KkMmBb]?$/;
            allSpans.forEach(span => {{
                const text = span.innerText.trim();
                if (!text) return;
                const inLink = span.closest('a') !== null;
                const inBtn = span.closest('[role="button"]') !== null;
                const inTime = span.closest('time') !== null;
                if (!inLink && !inBtn && !inTime) {{
                    if (text.indexOf('\u0110ang tr\u1ea3 l\u1eddi') === 0) {{
                        replying_to = text.replace(/^\u0110ang tr\u1ea3 l\u1eddi\\s*@?/, '').trim();
                        return;
                    }}
                    if (text.indexOf('Replying to') === 0) {{
                        replying_to = text.replace(/^Replying to\\s*@?/, '').trim();
                        return;
                    }}
                }}
                if (inBtn) {{
                    if (metricRe.test(text)) metrics.push(text);
                }} else if (!inLink && !inTime && !SKIP.includes(text)) {{
                    let isCar = text.length <= 3;
                    for (let i = 0; i < text.length && isCar; i++)
                        if ('0123456789/'.indexOf(text[i]) === -1) isCar = false;
                    if (isCar) return;
                    if (!contentParts.includes(text)) contentParts.push(text);
                }}
            }});
            const media = [];
            if ({fetch_media_js}) {{
                block.querySelectorAll('img').forEach(img => {{
                    if ((img.width || img.getBoundingClientRect().width || 0) > 50)
                        media.push({{ type: 'image', url: img.src || '', alt: img.alt || '' }});
                }});
                block.querySelectorAll('video').forEach(v => {{
                    const src = v.src || '';
                    const sources = Array.from(v.querySelectorAll('source')).map(s => s.src);
                    media.push({{ type: 'video', url: src || sources[0] || '', poster: v.poster || '' }});
                }});
            }}
            const postLink = block.querySelector('a[href*="/post/"]');
            const buttons = Array.from(block.querySelectorAll('[role="button"]'));
            const btnNums = buttons.map(btn => {{
                const spans = Array.from(btn.querySelectorAll('span'));
                for (const s of spans) {{
                    const t = s.innerText.trim();
                    if (metricRe.test(t)) return t;
                }}
                return '0';
            }});
            const likesBtnIdx  = buttons.findIndex(b => b.querySelector('svg[aria-label*="hích"], svg[aria-label*="ike"]'));
            const replyBtnIdx  = buttons.findIndex(b => b.querySelector('svg[aria-label*="ả lời"], svg[aria-label*="eply"]'));
            const repostBtnIdx = buttons.findIndex(b => b.querySelector('svg[aria-label*="ăng lại"], svg[aria-label*="epost"]'));
            const shareBtnIdx  = buttons.findIndex(b => b.querySelector('svg[aria-label*="hia sẻ"], svg[aria-label*="hare"]'));
            const getMetric = (idx) => (idx !== -1 && btnNums[idx] !== '0') ? btnNums[idx] : (
                metrics.shift() || '0'
            );
            const likesVal   = likesBtnIdx  !== -1 ? (btnNums[likesBtnIdx]  || '0') : (metrics[0] || '0');
            const replyVal   = replyBtnIdx  !== -1 ? (btnNums[replyBtnIdx]  || '0') : '0';
            const repostVal  = repostBtnIdx !== -1 ? (btnNums[repostBtnIdx] || '0') : '0';
            const shareVal   = shareBtnIdx  !== -1 ? (btnNums[shareBtnIdx]  || '0') : '0';
            return {{
                account,
                time: time_text,
                text: contentParts.join('\\n'),
                timestamp,
                replying_to,
                likes: likesVal,
                reply_count: replyVal,
                reposts: repostVal,
                shares: shareVal,
                media,
                post_url: postLink ? postLink.getAttribute('href') : null,
                replies: []
            }};
        }}"""

    def _inject_and_scroll(
        self, page, max_scrolls: int, scroll_step: int = 3000, sleep_time: float = 2.0
    ) -> List[Dict]:
        extract_fn = self._extract_block_js()
        page.evaluate(f"""() => {{
            window._ext = {extract_fn};
            window._acc = new Map();
            window.harvest = () => {{
                document.querySelectorAll('div[data-pressable-container="true"]')
                    .forEach(block => {{
                        try {{
                            const d = window._ext(block);
                            if (!d) return;
                            const k = d.account + "__" + d.text.substring(0, 40);
                            if (!window._acc.has(k)) window._acc.set(k, d);
                        }} catch(e) {{}}
                    }});
                return window._acc.size;
            }};
        }}""")
        last_count = page.evaluate("window.harvest()")
        stale = 0
        for _ in range(max_scrolls):
            page.evaluate(f"window.scrollBy(0, {scroll_step})")
            random_delay(base=sleep_time, sigma=sleep_time * 0.25)
            new_count = page.evaluate("window.harvest()")
            if new_count == last_count:
                stale += 1
                if stale >= 3:
                    break
            else:
                stale = 0
                last_count = new_count
        return page.evaluate("Array.from(window._acc.values())")

    def scrape_post(self, url: str) -> Optional[Dict[str, Any]]:
        self._visited_urls = set()
        self._collected_posts = set()
        with sync_playwright() as p:
            browser = launch_browser(
                p, headless=self.headless, slow_mo=self.slow_mo, channel=self.browser_channel
            )
            context = new_stealth_context(
                browser,
                viewport=self.viewport,
                locale=self.locale,
                user_agent=self.user_agent,
            )
            page = context.new_page()
            inject_stealth_scripts(page, viewport=self.viewport, locale=self.locale)
            context.route(
                "**/*", lambda route: intercept_route(route, self.fetch_media)
            )
            if self.cookies_file and os.path.exists(self.cookies_file):
                load_cookies(self.cookies_file, context)
            ConsoleFormatter.print_colored(f"Accessing: {url}", "YELLOW")
            page.goto(url, wait_until="domcontentloaded")
            selector = 'div[data-pressable-container="true"]'
            ConsoleFormatter.print_colored("Waiting for content to load...", "YELLOW")
            try:
                page.wait_for_selector(selector, timeout=self.timeout_ms)
            except Exception:
                ConsoleFormatter.print_colored("Could not load page.", "RED")
                browser.close()
                return None
            random_delay(base=self.initial_sleep, sigma=self.initial_sleep * 0.3)
            ConsoleFormatter.print_colored(
                f"Scrolling (max {self.max_scrolls})...", "YELLOW"
            )
            all_blocks = self._inject_and_scroll(
                page,
                max_scrolls=self.max_scrolls,
                scroll_step=self.scroll_step,
                sleep_time=self.sleep_time,
            )
            ConsoleFormatter.print_colored(
                f"Collected {len(all_blocks)} blocks.", "CYAN"
            )
            if not all_blocks:
                browser.close()
                return None
            for block in all_blocks:
                block["text"] = clean_text(block.get("text", ""))
                block["likes"] = parse_metrics(str(block.get("likes", "0")))
                block["reply_count"] = parse_metrics(str(block.get("reply_count", "0")))
                block["reposts"] = parse_metrics(str(block.get("reposts", "0")))
                block["shares"] = parse_metrics(str(block.get("shares", "0")))
            author_match = re.search(r"/@([^/]+)/", url)
            url_author = author_match.group(1) if author_match else None
            thread_parts, reply_blocks = [], []
            for block in all_blocks:
                if not block.get("text"):
                    continue
                if (
                    self.group_author_posts
                    and not reply_blocks
                    and block.get("account") == url_author
                ):
                    thread_parts.append(block)
                elif not self.group_author_posts and not thread_parts:
                    thread_parts.append(block)
                else:
                    if block.get("account") and block.get("text"):
                        reply_blocks.append(block)
            if not thread_parts:
                thread_parts = [all_blocks[0]]
                reply_blocks = [
                    b for b in all_blocks[1:] if b.get("account") and b.get("text")
                ]
            thread_post = dict(thread_parts[0])
            if len(thread_parts) > 1:
                thread_post["text"] = "\\n".join(
                    p["text"] for p in thread_parts if p["text"]
                )
                thread_post["media"] = sum(
                    (p.get("media", []) for p in thread_parts), []
                )
            thread_post["replying_to"] = None
            if thread_post.get("post_url"):
                self._visited_urls.add(
                    full_url(thread_post["post_url"], "https://www.threads.net")
                )
            seen, deduped = set(), []
            for r in reply_blocks:
                pu = r.get("post_url")
                if pu and pu in seen:
                    continue
                if pu:
                    seen.add(pu)
                if not r.get("replying_to"):
                    r["replying_to"] = url_author
                deduped.append(r)
            direct_replies: List[Dict] = []
            for r in deduped:
                rt = r.get("replying_to", url_author)
                if rt == url_author or rt is None:
                    if r.get("likes", 0) >= self.min_likes:
                        direct_replies.append(r)
            for r in direct_replies:
                if r.get("post_url"):
                    self._collected_posts.add(r["post_url"])
            claimed_by_sub: set = set()
            ConsoleFormatter.print_colored(
                f"Filtered to {len(direct_replies)} root replies passing >= {self.min_likes} likes. Scraping sub-replies...",
                "YELLOW",
            )
            for r in direct_replies:
                pu = r.get("post_url")
                rc = r.get("reply_count", 0)
                if not pu or rc == 0:
                    continue
                full = full_url(pu, "https://www.threads.net")
                sub = self._scrape_replies(
                    page, full, parent_account=r.get("account", "")
                )
                filtered_sub = []
                for s in sub:
                    if s.get("likes", 0) >= self.min_sub_likes:
                        filtered_sub.append(s)
                if filtered_sub:
                    r["replies"] = filtered_sub
                    for s in filtered_sub:
                        if s.get("post_url"):
                            claimed_by_sub.add(s["post_url"])
            thread_post["replies"] = [
                r for r in direct_replies if r.get("post_url") not in claimed_by_sub
            ]
            browser.close()
            return {"url": url, "thread_post": thread_post}

    def _scrape_replies(self, page, url: str, parent_account: str = "") -> List[Dict]:
        if url in self._visited_urls:
            return []
        self._visited_urls.add(url)
        try:
            page.goto(url, wait_until="domcontentloaded")
            page.wait_for_selector(
                'div[data-pressable-container="true"]', timeout=self.timeout_ms
            )
            random_delay(base=2.0, sigma=0.4)
            replies = self._inject_and_scroll(
                page,
                max_scrolls=self.sub_reply_max_scrolls,
                scroll_step=self.sub_scroll_step,
                sleep_time=self.sub_sleep_time,
            )
            cleaned = []
            seen_in_sub = set()
            for r in replies:
                r["text"] = clean_text(r.get("text", ""))
                r["likes"] = parse_metrics(str(r.get("likes", "0")))
                r["reply_count"] = parse_metrics(str(r.get("reply_count", "0")))
                r["reposts"] = parse_metrics(str(r.get("reposts", "0")))
                r["shares"] = parse_metrics(str(r.get("shares", "0")))
                if not r.get("text"):
                    continue
                pu = r.get("post_url")
                if pu and (
                    pu in seen_in_sub
                    or full_url(pu, "https://www.threads.net") in self._visited_urls
                ):
                    continue
                rt = r.get("replying_to")
                if rt and rt != parent_account:
                    continue
                if not rt and parent_account:
                    r["replying_to"] = parent_account
                if pu:
                    seen_in_sub.add(pu)
                    self._collected_posts.add(pu)
                cleaned.append(r)
            return cleaned
        except Exception as e:
            ConsoleFormatter.print_colored(f"Failed replies {url}: {e}", "RED")
            return []
