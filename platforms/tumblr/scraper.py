import os
import time
import re
from typing import Dict, Any, List, Optional
from playwright.sync_api import sync_playwright
from utils.console import ConsoleFormatter
from utils.screenshot_base import load_cookies
from utils.scrape_helpers import clean_text


# ── Helpers ───────────────────────────────────────────────────────────────────

def _strip_at(name: str) -> str:
    return name.lstrip('@').strip()


def _strip_self_mention(text: str, account: str) -> str:
    """Remove leading '@account ' self-reference Tumblr adds to trail item text."""
    clean_acc = _strip_at(account)
    pattern = re.compile(r'^@?' + re.escape(clean_acc) + r'\s+', re.IGNORECASE)
    result = pattern.sub('', text).strip()
    return result if result else text


# ── JavaScript snippets (plain strings — no f-string to avoid regex escaping issues) ──

_INJECT_NOTES_JS = """
() => {
    window._tNotes = [];
    window._tSeen  = new Set();

    // Notes live inside the card identified by data-testid="notes-root".
    // This element has its own scroll (overflow) independent from the page.
    window._notesEl = document.querySelector('[data-testid="notes-root"]');

    window.harvestNotes = function() {
        var root = window._notesEl;
        if (!root) return 0;

        // Each rendered reply note contains:
        //   - an <a> link to the author blog  (bare profile URL)
        //   - followed by the reply text       (in <p>, <span>, or <blockquote>)
        // We walk every profile link and extract the nearby text.
        var links = Array.prototype.slice.call(root.querySelectorAll('a[href]'));
        links.forEach(function(a) {
            var href = a.getAttribute('href') || '';
            // Accept only bare blog URLs  e.g. https://www.tumblr.com/blogname
            // Reject: /tagged/, /post/, query strings, hash anchors, etc.
            if (href.indexOf('/tagged/') !== -1) return;
            if (href.indexOf('/post/')   !== -1) return;
            if (href.indexOf('?')        !== -1) return;
            if (href.indexOf('#')        !== -1) return;
            // Must end in /blogname or /blogname/
            if (!/\\/[A-Za-z0-9_.-]+\\/?$/.test(href)) return;

            var account = a.textContent.trim().replace(/^@/, '');
            if (!account || account.length < 2) return;

            // Walk up to find the block that contains both the author link
            // AND the reply text as siblings / descendants.
            var block = a.parentElement;
            var depth = 0;
            while (block && block !== root && depth < 7) {
                var blockText = (block.innerText || block.textContent || '').trim();
                // Stop when the block has more content than just the account name
                if (blockText.length > account.length + 4) break;
                block = block.parentElement;
                depth++;
            }
            if (!block || block === root) return;

            // Gather text from semantic text elements inside the block
            var textEls = block.querySelectorAll('p, blockquote, li, span[dir]');
            var parts = [];
            Array.prototype.forEach.call(textEls, function(el) {
                var t = (el.innerText || el.textContent || '').trim();
                if (!t) return;
                if (t === account || t === '@' + account) return;
                // Skip self-mention at start
                var accLower = account.toLowerCase();
                var tLower   = t.toLowerCase();
                if (tLower.indexOf(accLower) === 0 && t.length < account.length + 3) return;
                if (parts[parts.length - 1] !== t) parts.push(t);
            });

            // Fallback: strip account name from full block text
            if (parts.length === 0) {
                var full = (block.innerText || block.textContent || '').trim();
                var stripped = full.replace(new RegExp('^@?' + account + '\\\\s*', 'i'), '').trim();
                if (stripped && stripped !== account) parts.push(stripped);
            }

            var text = parts.join(' ').trim();
            if (!text || text === account) return;

            var key = account + '__' + text.substring(0, 40);
            if (!window._tSeen.has(key)) {
                window._tSeen.add(key);
                window._tNotes.push({
                    account:  account,
                    text:     text,
                    note_url: href,
                    replies:  []
                });
            }
        });

        return window._tNotes.length;
    };
}
"""

_HARVEST_JS   = "() => window.harvestNotes()"
_RESULT_JS    = "() => window._tNotes"
_HAS_NOTES_JS = "() => !!window._notesEl"


# ── Scraper ───────────────────────────────────────────────────────────────────

class TumblrScraper:
    def __init__(
        self,
        headless: bool = False,
        timeout_ms: int = 15000,
        max_scrolls: int = 10,
        sub_reply_max_scrolls: int = 3,
        fetch_media: bool = False,
        cookies_file: Optional[str] = None,
        slow_mo: int = 50,
        scroll_step: int = 600,
        sleep_time: float = 2.0,
        sub_scroll_step: int = 400,
        sub_sleep_time: float = 1.5,
        initial_sleep: float = 4.0,
        user_agent: str = (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        ),
        viewport: Dict[str, int] = {"width": 1280, "height": 900},
        locale: str = "en-US",
        min_likes: int = 0,
        min_sub_likes: int = 0,
    ):
        self.headless           = headless
        self.timeout_ms         = timeout_ms
        self.max_scrolls        = max_scrolls
        self.sub_reply_max_scrolls = sub_reply_max_scrolls
        self.fetch_media        = fetch_media
        self.cookies_file       = cookies_file
        self.slow_mo            = slow_mo
        self.scroll_step        = scroll_step
        self.sleep_time         = sleep_time
        self.sub_scroll_step    = sub_scroll_step
        self.sub_sleep_time     = sub_sleep_time
        self.initial_sleep      = initial_sleep
        self.user_agent         = user_agent
        self.viewport           = viewport
        self.locale             = locale
        self.min_likes          = min_likes
        self.min_sub_likes      = min_sub_likes

    def _intercept_route(self, route):
        blocked = ["font"] if self.fetch_media else ["font", "image", "media"]
        route.abort() if route.request.resource_type in blocked else route.continue_()

    def _extract_post_js(self) -> str:
        fetch_media_js = "true" if self.fetch_media else "false"
        script = r'''() => {
            function npfToText(blocks) {
                if (!blocks || !blocks.length) return '';
                return blocks.map(b => {
                    if (b.type === 'text') return b.text || '';
                    if (b.type === 'image') return '';
                    return b.text || b.alt_text || '';
                }).filter(Boolean).join('\n');
            }

            function npfToMedia(blocks) {
                if (!__FETCH_MEDIA__) return [];
                return (blocks || []).filter(b => b.type === 'image').map(b => ({
                    type: 'image',
                    url: (b.media && b.media[0] && b.media[0].url) || '',
                    alt: b.alt_text || '',
                }));
            }

            // ── Strategy 1: __NEXT_DATA__ ─────────────────────────────────────
            const nextDataEl = document.getElementById('__NEXT_DATA__');
            if (nextDataEl) {
                try {
                    const nd = JSON.parse(nextDataEl.textContent);
                    const queries = nd?.props?.pageProps?.dehydratedState?.queries || [];
                    let post = null;
                    for (const q of queries) {
                        const d = q?.state?.data;
                        if (!d) continue;
                        if (d.blog_name !== undefined && d.trail !== undefined) { post = d; break; }
                        const posts = d?.response?.posts;
                        if (posts && posts.length) { post = posts[0]; break; }
                        if (d?.posts && d.posts.length) { post = d.posts[0]; break; }
                    }
                    if (post) {
                        const trailItems = (post.trail || []).map(t => ({
                            account: (t.blog && t.blog.name) || (t.blog_name || ''),
                            text: npfToText(t.content || []),
                            media: npfToMedia(t.content || []),
                        }));
                        const rootItem = {
                            account: post.blog_name || '',
                            text: npfToText(post.content || []),
                            media: npfToMedia(post.content || []),
                        };
                        return {
                            source: 'next_data',
                            trail: [...trailItems, rootItem],
                            notes: post.note_count || 0,
                            tags: post.tags || [],
                            post_url: post.post_url || window.location.href,
                        };
                    }
                } catch(e) {}
            }

            // ── Strategy 2: DOM fallback ──────────────────────────────────────
            const article = document.querySelector('article');
            if (!article) return null;

            let notes = 0;
            const noteBtns = Array.from(document.querySelectorAll('a, button')).filter(
                el => /\d[\d,]*\s*notes?/.test(el.textContent)
            );
            if (noteBtns.length) {
                const m = noteBtns[0].textContent.match(/([\d,]+)\s*notes?/);
                if (m) notes = parseInt(m[1].replace(/,/g, ''), 10) || 0;
            }

            const tags = Array.from(document.querySelectorAll('a[href*="/tagged/"]'))
                .map(a => a.textContent.trim().replace(/^#/, '')).filter(Boolean);

            const trail = [];
            const seenNames = new Set();

            // Extract trail items (reblogs) 
            Array.from(article.querySelectorAll('a')).forEach(anchor => {
                const href = anchor.getAttribute('href') || '';
                const rawName = anchor.textContent.trim();
                const blogName = rawName.replace(/^@/, '');
                if (!blogName) return;
                if (seenNames.has(blogName)) return;
                if (href.indexOf('/tagged/') !== -1) return;
                if (href.indexOf('/post/')   !== -1) return;
                if (!/tumblr\.com\/[^/?#]+\/?$/.test(href)) return;
                seenNames.add(blogName);

                let container = anchor.parentElement;
                let depth = 0;
                while (container && container !== article && depth < 8) {
                    const hasPara = container.querySelectorAll('p, blockquote, h1, h2, h3').length > 0;
                    if (hasPara && container.tagName !== 'SPAN') break;
                    container = container.parentElement;
                    depth++;
                }

                const textParts = [];
                // Mark these paragraphs as "seen in trail"
                if (container) {
                    Array.from(container.querySelectorAll('p, blockquote, li, h1, h2, h3')).forEach(el => {
                        const t = (el.innerText || '').trim();
                        if (!t || seenNames.has(t) || seenNames.has(t.replace(/^@/, ''))) return;
                        el.dataset.inTrail = 'true';
                        if (textParts[textParts.length - 1] !== t) textParts.push(t);
                    });
                }

                const media = [];
                if (__FETCH_MEDIA__ && container) {
                    Array.from(container.querySelectorAll('img')).forEach(img => {
                        if ((img.naturalWidth || img.width || 0) > 50)
                            media.push({ type: 'image', url: img.src || '', alt: img.alt || '' });
                    });
                }
                if (textParts.length > 0) {
                    trail.push({ account: blogName, text: textParts.join('\n'), media });
                }
            });
            
            // Extract the main body of the post (those NOT marked as inTrail)
            const mainTextParts = [];
            let mainBlogName = '';
            
            // Try to figure out the main author from the article header avatar/link
            const headerLink = article.querySelector('header a[href*="tumblr.com/"], .p72wL a[href*="tumblr.com/"]');
            if (headerLink) {
                const href = headerLink.getAttribute('href') || '';
                const m = href.match(/tumblr\.com\/([^/?#]+)/);
                if (m) mainBlogName = m[1];
            }

            Array.from(article.querySelectorAll('p, blockquote, h1, h2, h3, li')).forEach(el => {
                if (el.dataset.inTrail === 'true') return;
                // Avoid capturing the "X notes" text
                if (/\d[\d,]*\s*notes?/i.test(el.textContent) && el.children.length === 0) return;
                
                const t = (el.innerText || '').trim();
                if (!t || seenNames.has(t)) return;
                
                // Exclude tags
                if (el.tagName === 'A' && el.getAttribute('href')?.includes('/tagged/')) return;
                
                if (mainTextParts[mainTextParts.length - 1] !== t) {
                    mainTextParts.push(t);
                }
            });
            
            const mainMedia = [];
            if (__FETCH_MEDIA__) {
                Array.from(article.querySelectorAll('img')).forEach(img => {
                    const container = img.closest('[data-in-trail="true"]');
                    if (!container && (img.naturalWidth || img.width || 0) > 50) {
                        mainMedia.push({ type: 'image', url: img.src || '', alt: img.alt || '' });
                    }
                });
            }
            
            if (mainTextParts.length > 0) {
                trail.push({ account: mainBlogName, text: mainTextParts.join('\n'), media: mainMedia });
            }

            // Tumblr DOM holds newest reply at the top and OP at the bottom.
            // Reverse the trail so the OP is at index 0, matching __NEXT_DATA__ style.
            trail.reverse();

            return { source: 'dom', trail, notes, tags, post_url: window.location.href };
        }'''
        return script.replace("__FETCH_MEDIA__", fetch_media_js)

    def _inject_and_scroll_notes(
        self, page, max_scrolls: int, scroll_step: int = 600, sleep_time: float = 2.0
    ) -> List[Dict]:
        """Scroll [data-testid='notes_root'] container and collect reply notes.

        Uses a plain (non-f-string) JS string to avoid Python/JS regex escape conflicts.
        Scrolls the container via .scrollTop += step, NOT window.scrollBy.
        """
        page.evaluate(_INJECT_NOTES_JS)

        has_container = page.evaluate(_HAS_NOTES_JS)
        if not has_container:
            ConsoleFormatter.print_colored(
                "Notes container [data-testid='notes-root'] not found — skipping notes.", "YELLOW"
            )
            return []

        last_count = page.evaluate(_HARVEST_JS)
        stale = 0
        for _ in range(max_scrolls):
            # Scroll INSIDE the notes container (not window.scrollBy)
            page.evaluate(
                f"() => {{ var c = window._notesEl; if (c) c.scrollTop += {scroll_step}; }}"
            )
            time.sleep(sleep_time)
            new_count = page.evaluate(_HARVEST_JS)
            if new_count == last_count:
                stale += 1
                if stale >= 3:
                    break
            else:
                stale = 0
                last_count = new_count

        return page.evaluate(_RESULT_JS)

    def scrape_post(self, url: str) -> Optional[Dict[str, Any]]:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=self.headless,
                slow_mo=self.slow_mo,
                args=["--disable-blink-features=AutomationControlled"],
            )
            context = browser.new_context(
                user_agent=self.user_agent,
                viewport=self.viewport,
                locale=self.locale,
            )
            context.route("**/*", self._intercept_route)
            if self.cookies_file and os.path.exists(self.cookies_file):
                load_cookies(self.cookies_file, context)

            page = context.new_page()
            ConsoleFormatter.print_colored(f"Accessing: {url}", "YELLOW")
            page.goto(url, wait_until="domcontentloaded")

            ConsoleFormatter.print_colored("Waiting for content to load...", "YELLOW")
            try:
                page.wait_for_selector("article", timeout=self.timeout_ms)
            except Exception:
                ConsoleFormatter.print_colored("Could not load page (article not found).", "RED")
                browser.close()
                return None

            time.sleep(self.initial_sleep)

            # DEBUG AUTH STATE
            try:
                login_btn = page.locator('a[href*="/login"], button:has-text("Log in"), button:has-text("Connexion")').first
                if login_btn.is_visible():
                    ConsoleFormatter.print_colored("DEBUG WARNING: Page loaded but appears to NOT be logged in (login button visible).", "RED")
                else:
                    ConsoleFormatter.print_colored("DEBUG INFO: Page loaded and appears to be heavily logged in.", "GREEN")
                page.screenshot(path="/home/timo-dell-h6lmr53/social-content-generator/artifacts/tumblr_auth_debug.png")
            except Exception as e:
                print("Auth debug error:", e)

            # ── Extract post trail ────────────────────────────────────────────
            ConsoleFormatter.print_colored("Extracting post data...", "YELLOW")
            post_data = page.evaluate(self._extract_post_js())

            if not post_data or not post_data.get("trail"):
                ConsoleFormatter.print_colored("No trail data found.", "RED")
                try:
                    page.screenshot(path="/home/timo-dell-h6lmr53/social-content-generator/artifacts/tumblr_no_trail_debug.png")
                    ConsoleFormatter.print_colored("Saved tumblr_no_trail_debug.png", "CYAN")
                except: pass
                browser.close()
                return None

            source = post_data.get("source", "?")
            trail  = post_data["trail"]
            ConsoleFormatter.print_colored(
                f"Found {len(trail)} items in reblog trail (source={source}).", "CYAN"
            )

            # ── Clean trail items ─────────────────────────────────────────────
            url_author_match = re.search(r'tumblr\.com/([^/]+)/', url)
            url_author = url_author_match.group(1) if url_author_match else None

            for item in trail:
                item["account"] = _strip_at(item.get("account", ""))
                raw_text = clean_text(item.get("text", ""))
                item["text"] = _strip_self_mention(raw_text, item["account"])

            trail_with_text = [t for t in trail if t.get("text")]
            if not trail_with_text:
                ConsoleFormatter.print_colored("Trail has no text content.", "RED")
                browser.close()
                return None

            # ── Build main post (OP = first with text) ────────────────────────
            main_item = trail_with_text[0]
            main_post: Dict[str, Any] = {
                "account":     main_item.get("account", url_author or ""),
                "text":        main_item.get("text", ""),
                "media":       main_item.get("media", []),
                "notes":       post_data.get("notes", 0),
                "tags":        post_data.get("tags", []),
                "post_url":    url,
                "replying_to": None,
                "replies":     [],
            }

            # ── Reblog trail replies (lineage) ────────────────────────────────
            reblog_replies: List[Dict] = []
            prev_account = main_post["account"]
            op_idx = trail.index(main_item) + 1
            for t in trail[op_idx:]:
                acc  = t.get("account", "")
                text = t.get("text", "")
                if not text:
                    if acc:
                        prev_account = acc
                    continue
                reblog_replies.append({
                    "account":     acc,
                    "text":        text,
                    "media":       t.get("media", []),
                    "replying_to": prev_account,
                    "post_url":    None,
                    "likes":       0,
                    "replies":     [],
                })
                prev_account = acc or prev_account

            # ── Scroll notes container ────────────────────────────────────────
            # Page must be scrolled incrementally to trigger lazy loading of the notes container
            ConsoleFormatter.print_colored("Scrolling to reveal notes container...", "CYAN")
            for _ in range(4):
                page.evaluate("() => window.scrollBy(0, 1500)")
                time.sleep(1.0)

            # 2. Click the "Notes" button using Playwright to trigger React events
            try:
                # Find the notes button (e.g., "38 094 notes") and scroll it into view
                notes_btn = page.get_by_role("button").filter(
                    has_text=re.compile(r"\\d+.*notes|\\d+.*r[eé]actions|\\d+.*reacciones|\\d+.*noten", re.IGNORECASE)
                ).first
                
                if notes_btn.is_visible():
                    notes_btn.scroll_into_view_if_needed()
                    notes_btn.click()
                    ConsoleFormatter.print_colored("Clicked notes toggle button natively.", "CYAN")
                else:
                    # Fallback for old layouts that use anchors instead of buttons
                    note_href = page.locator('a[href*="/notes"], a[href*="#notes"]').first
                    if note_href.is_visible():
                        note_href.scroll_into_view_if_needed()
                        note_href.click()
                        ConsoleFormatter.print_colored("Clicked notes toggle link natively.", "CYAN")
            except Exception:
                pass
                
            time.sleep(2.0)

            # 3. Bring notes_root into viewport (in case it's below the fold now)
            try:
                page.wait_for_selector('[data-testid="notes-root"]', timeout=5000)
                page.evaluate("""
                    () => {
                        var el = document.querySelector('[data-testid="notes-root"]');
                        if (el) el.scrollIntoView({ behavior: 'instant', block: 'start' });
                    }
                """)
            except Exception:
                pass
            time.sleep(1.0)

            ConsoleFormatter.print_colored(
                f"Scrolling notes container (max {self.max_scrolls} scrolls)...", "YELLOW"
            )
            note_replies_raw = self._inject_and_scroll_notes(
                page,
                max_scrolls=self.max_scrolls,
                scroll_step=self.scroll_step,
                sleep_time=self.sleep_time,
            )
            ConsoleFormatter.print_colored(f"Collected {len(note_replies_raw)} note replies.", "CYAN")

            # ── Clean note replies ────────────────────────────────────────────
            note_replies: List[Dict] = []
            for note in note_replies_raw:
                note["account"] = _strip_at(note.get("account", ""))
                note["text"]    = clean_text(note.get("text", ""))
                note.setdefault("likes", 0)
                if note.get("text") and note.get("account"):
                    note_replies.append(note)

            # ── Assemble ──────────────────────────────────────────────────────
            main_post["replies"] = reblog_replies + note_replies
            browser.close()
            return {"url": url, "thread_post": main_post}
