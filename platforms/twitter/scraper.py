import os
import time
import re
from typing import Dict, Any, List, Optional
from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import load_cookies, full_url
from utils.scrape_helpers import clean_text, intercept_route, parse_metrics


class TwitterScraper:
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
        locale: str = "en-US",
        min_likes: int = 100,
        min_sub_likes: int = 0,
    ):
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.max_scrolls = max_scrolls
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
            const userNode = block.querySelector('[data-testid="User-Name"]');
            let account = "";
            let replying_to = null;
            if (userNode && userNode.textContent) {{
                const parts = userNode.textContent.split('@');
                if (parts.length > 1) account = parts[1].split('·')[0].trim();
            }}
            if (!account) return null;
            const timeNode = block.querySelector('time');
            const time_text = timeNode ? timeNode.innerText.trim() : '';
            const timestamp = timeNode ? timeNode.getAttribute('datetime') : null;
            // Extract Text
            const textNode = block.querySelector('[data-testid="tweetText"]');
            const rawText = textNode ? textNode.innerText : '';
            // Extract Replying To
            const replyNodes = Array.from(block.querySelectorAll('div[dir="ltr"]'));
            for (let n of replyNodes) {{
                if (n.textContent.includes("Replying to")) {{
                    const match = n.textContent.match(/@([\w_]+)/);
                    if (match) {{ replying_to = match[1]; break; }}
                }}
            }}
            if (!replying_to) {{
                const textMatch = block.innerText.match(/Replying to\s*@([\w_]+)/);
                if (textMatch) replying_to = textMatch[1];
            }}
            // Extract Links
            const linkNodes = Array.from(block.querySelectorAll('a[href*="/status/"]'));
            const validLink = linkNodes.find(a => /^\/[\w_]+\/status\/\d+/.test(a.getAttribute('href')));
            let post_url = validLink ? validLink.getAttribute('href') : null;
            if (post_url) {{
                post_url = post_url.split('/photo/')[0].split('/video/')[0];
            }}
            // Extract Metrics
            const parseMetric = (str) => {{
                if (!str) return '0';
                const m = str.match(/([\d,\.]+[KkMmBb]?)/);
                return m ? m[1] : '0';
            }};
            const likeBtn = block.querySelector('[data-testid="like"]');
            const replyBtn = block.querySelector('[data-testid="reply"]');
            const retweetBtn = block.querySelector('[data-testid="retweet"]');
            const likesVal = likeBtn ? parseMetric(likeBtn.getAttribute('aria-label')) : '0';
            const replyVal = replyBtn ? parseMetric(replyBtn.getAttribute('aria-label')) : '0';
            const repostVal = retweetBtn ? parseMetric(retweetBtn.getAttribute('aria-label')) : '0';
            // Extract Media
            const media = [];
            if ({fetch_media_js}) {{
                block.querySelectorAll('[data-testid="tweetPhoto"] img').forEach(img => {{
                    media.push({{ type: 'image', url: img.src || '' }});
                }});
                block.querySelectorAll('video').forEach(v => {{
                    const src = v.src || '';
                    if (src) media.push({{ type: 'video', url: src, poster: v.getAttribute('poster') || '' }});
                }});
            }}
            return {{
                account,
                time: time_text,
                text: rawText,
                timestamp,
                replying_to,
                likes: likesVal,
                reply_count: replyVal,
                reposts: repostVal,
                media,
                post_url,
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
                document.querySelectorAll('article[data-testid="tweet"]')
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
            time.sleep(sleep_time)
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
            try:
                browser = p.chromium.launch(
                    headless=self.headless,
                    slow_mo=self.slow_mo,
                    channel="chrome",
                    args=["--disable-blink-features=AutomationControlled"],
                )
            except Exception:
                browser = p.chromium.launch(
                    headless=self.headless,
                    slow_mo=self.slow_mo,
                    args=["--disable-blink-features=AutomationControlled"],
                )
            context = browser.new_context(
                user_agent=self.user_agent, viewport=self.viewport, locale=self.locale
            )
            context.route(
                "**/*", lambda route: intercept_route(route, self.fetch_media)
            )
            if self.cookies_file and os.path.exists(self.cookies_file):
                load_cookies(self.cookies_file, context)
            page = context.new_page()
            ConsoleFormatter.print_colored(f"Accessing: {url}", "YELLOW")
            page.goto(url, wait_until="domcontentloaded")
            ConsoleFormatter.print_colored("Waiting for content to load...", "YELLOW")
            try:
                page.wait_for_selector(
                    'article[data-testid="tweet"]', timeout=self.timeout_ms
                )
            except Exception:
                ConsoleFormatter.print_colored("Could not load page.", "RED")
                browser.close()
                return None
            time.sleep(self.initial_sleep)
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
            author_match = re.search(r"x\.com/([^/]+)/status/", url)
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
                    full_url(thread_post["post_url"], "https://x.com")
                )
            seen_urls, seen_hashes, deduped = set(), set(), []
            for r in reply_blocks:
                pu = r.get("post_url")
                text_hash = f"{r.get('account')}_{r.get('text', '')[:30]}"
                if (pu and pu in seen_urls) or (text_hash in seen_hashes):
                    continue
                if pu:
                    seen_urls.add(pu)
                seen_hashes.add(text_hash)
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
                full = full_url(pu, "https://x.com")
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
                'article[data-testid="tweet"]', timeout=self.timeout_ms
            )
            time.sleep(2)
            replies = self._inject_and_scroll(
                page,
                max_scrolls=self.sub_reply_max_scrolls,
                scroll_step=self.sub_scroll_step,
                sleep_time=self.sub_sleep_time,
            )
            cleaned = []
            seen_urls = set()
            seen_hashes = set()
            for r in replies:
                r["text"] = clean_text(r.get("text", ""))
                r["likes"] = parse_metrics(str(r.get("likes", "0")))
                r["reply_count"] = parse_metrics(str(r.get("reply_count", "0")))
                r["reposts"] = parse_metrics(str(r.get("reposts", "0")))
                if not r.get("text"):
                    continue
                pu = r.get("post_url")
                text_hash = f"{r.get('account')}_{r.get('text', '')[:30]}"
                if (pu and pu in seen_urls) or (
                    pu and full_url(pu, "https://x.com") in self._visited_urls
                ):
                    continue
                if text_hash in seen_hashes:
                    continue
                rt = r.get("replying_to")
                if rt and rt != parent_account:
                    continue
                if not rt and parent_account:
                    r["replying_to"] = parent_account
                if pu:
                    seen_urls.add(pu)
                    self._collected_posts.add(pu)
                seen_hashes.add(text_hash)
                cleaned.append(r)
            return cleaned
        except Exception as e:
            ConsoleFormatter.print_colored(f"Failed replies {url}: {e}", "RED")
            return []
