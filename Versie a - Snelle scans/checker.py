"""PS5-Checker v1.5 A: watches PS5 stock on playstation.com (nl-nl) with an invisible Edge browser.

Three checks run side by side:
  * FAST: products marked "fast": true in watchlist.json (refurbished PS5 Pro, digital edition slim, PS5 Console 1 TB) keep their own
    page open, which is reloaded every --fast-interval seconds (default 30).
  * NORMAL: the other products in watchlist.json are checked every --interval seconds (default 60),
    3 pages at a time. With --all the whole shop-all page is scanned instead.
  * SHOP: every --shop-interval seconds (default 900 = 15 min) the whole shop-all page is scanned and
    every console NOT in watchlist.json is checked too (the watched ones are already covered above).
    --shop-interval 0 turns this off.
A product page's buy block says "Niet beschikbaar voor aankoop" = out of stock, anything else = can be
bought. The moment a product is seen in stock its page opens in your default browser (once per in-stock
period) and the console beeps. In-stock periods go to data/history.json; data/status.js (status +
history) is rewritten after every check and read by index.html.

Usage:  python checker.py [--fast-interval 30] [--interval 60] [--shop-interval 900] [--once] [--show] [--parallel 3] [--no-open] [--all]
  --show      uses a visible Edge window, in case the site blocks the invisible one.
  --no-open   don't open product pages automatically.
  --all       check every PS5 product in the shop in the normal round (slower).
"""
import argparse
import asyncio
import json
import os
import sys
import time
import webbrowser
from datetime import datetime

from playwright.async_api import async_playwright

SHOP_URL = "https://www.playstation.com/nl-nl/consoles/ps5/shop-all/"
UNAVAILABLE_TEXT = "Niet beschikbaar voor aankoop"
ROOT = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ROOT, "data")
STATUS_JS = os.path.join(DATA_DIR, "status.js")
LOG_FILE = os.path.join(DATA_DIR, "checker.log")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
WATCHLIST_FILE = os.path.join(ROOT, "watchlist.json")
MAX_OPEN_PER_ROUND = 5  # browser tabs opened at most per round, if many products restock at once
HISTORY_ON_PAGE = 200  # newest events shown on the page; history.json keeps everything

COLLECT_TILES_JS = """() => {
  const seen = new Map();
  for (const a of document.querySelectorAll('a[href*="pdp-redirect"]')) {
    const id = new URL(a.href).searchParams.get('id');
    if (!id) continue;
    const t = seen.get(id) || { id, url: a.href, name: '', image: '', price: '' };
    if (a.textContent.trim()) t.name = a.textContent.replace(/\\s+/g, ' ').trim();
    const img = a.querySelector('img');
    if (img && !t.image) t.image = img.currentSrc || img.src || '';
    const card = a.closest('div.rounded-3') || a.parentElement;
    const pr = card && card.querySelector('[data-qa$="display-price"]');
    if (pr && !t.price) t.price = pr.textContent.trim();
    seen.set(id, t);
  }
  return [...seen.values()];
}"""

READ_CTA_JS = """() => {
  const main = document.querySelector('[data-qa="mfeCtaMain"]');
  return {
    cta: main ? main.innerText.replace(/\\s+/g, ' ').trim() : '',
    title: document.title.trim()
  };
}"""


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def beep():
    try:
        import winsound
        for _ in range(3):
            winsound.Beep(988, 250)
            winsound.Beep(1319, 350)
    except Exception:
        pass


def load_history():
    try:
        with open(HISTORY_FILE, encoding="utf-8") as f:
            h = json.load(f)
        if isinstance(h, dict) and isinstance(h.get("events"), list):
            return h
    except FileNotFoundError:
        pass
    except Exception as e:
        log(f"WARNING history.json unreadable ({e}); starting a new history")
    return {"since": datetime.now().astimezone().isoformat(), "events": []}


def save_history(history):
    tmp = HISTORY_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=1)
    os.replace(tmp, HISTORY_FILE)


def update_history(history, products, now_iso):
    """Opens an event when a product is seen in stock, closes it when it's seen out of stock again.
    'unknown' (page didn't load) leaves an open event open. Returns a list of ("opened"|"closed", event)."""
    open_events = {e["id"]: e for e in history["events"] if not e.get("end")}
    changes = []
    for p in products:
        ev = open_events.get(p["id"])
        if p["status"] == "in" and ev is None:
            ev = {"id": p["id"], "name": p["name"], "price": p["price"], "url": p["url"], "image": p.get("image", ""),
                  "start": now_iso, "lastSeenIn": now_iso, "end": None, "detail": p.get("detail", "")}
            history["events"].append(ev)
            changes.append(("opened", ev))
        elif p["status"] == "in":
            ev["lastSeenIn"] = now_iso
        elif p["status"] == "out" and ev is not None:
            ev["end"] = now_iso
            changes.append(("closed", ev))
    return changes


def history_for_page(history):
    events = sorted(history["events"], key=lambda e: e["start"], reverse=True)[:HISTORY_ON_PAGE]
    return {"since": history["since"], "total": len(history["events"]), "events": events}


def write_status(result):
    tmp = STATUS_JS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("window.PS5_STATUS = " + json.dumps(result, ensure_ascii=False, indent=1) + ";\n")
    os.replace(tmp, STATUS_JS)


async def get_shop_products(context):
    page = await context.new_page()
    try:
        await page.goto(SHOP_URL, wait_until="load", timeout=60000)
        await page.wait_for_selector('a[href*="pdp-redirect"]', timeout=30000)
        for _ in range(10):  # "Meer weergeven" loads more tiles each click
            more = page.get_by_role("button", name="Meer weergeven")
            if not await more.count() or not await more.first.is_visible():
                break
            n = await page.locator('a[href*="pdp-redirect"]').count()
            await more.first.click()
            try:
                await page.wait_for_function(
                    f"() => document.querySelectorAll('a[href*=\"pdp-redirect\"]').length > {n}", timeout=15000)
            except Exception:
                break
        return await page.evaluate(COLLECT_TILES_JS)
    finally:
        await page.close()


def load_watchlist():
    """Fresh product dicts from watchlist.json (re-read every round, so edits apply without a restart)."""
    with open(WATCHLIST_FILE, encoding="utf-8-sig") as f:
        items = json.load(f)
    products = []
    for it in items:
        if not it.get("id"):
            continue
        products.append({
            "id": it["id"], "name": it.get("name") or it["id"], "price": it.get("price", ""),
            "image": it.get("image", ""),
            "url": it.get("url") or f"https://www.playstation.com/api/pdp-redirect/?locale=nl-nl&id={it['id']}",
            "fast": bool(it.get("fast")),
        })
    return products


async def block_heavy(route):
    if route.request.resource_type in ("image", "media", "font"):
        await route.abort()
    else:
        await route.continue_()


async def read_open_page(page, url, reload=False):
    """Loads (or reloads) url in an existing page; returns (cta_text, page_title, final_url).
    Raises if the buy block never appears (page blocked or slow)."""
    if reload:
        await page.reload(wait_until="domcontentloaded", timeout=45000)
    else:
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
    await page.wait_for_selector('[data-qa^="mfeCtaMain#offer"]', timeout=30000)
    await page.wait_for_timeout(1500)  # let the price/button finish rendering
    info = await page.evaluate(READ_CTA_JS)
    return info["cta"], info["title"], page.url


async def read_product_page(context, url):
    """Returns (cta_text, page_title, final_url) using a fresh page that is closed afterwards."""
    page = await context.new_page()
    await page.route("**/*", block_heavy)
    try:
        return await read_open_page(page, url)
    finally:
        await page.close()


def apply_cta(product, cta, title, final_url):
    """Sets status/detail from the buy-block text. Returns True if the product can be bought."""
    product["pageTitle"] = title
    product["pageUrl"] = final_url
    if UNAVAILABLE_TEXT.lower() in cta.lower():
        product["status"], product["detail"] = "out", UNAVAILABLE_TEXT
    elif cta:
        product["status"], product["detail"] = "in", cta[:200]
        return True
    else:
        product["status"], product["detail"] = "unknown", "Buy block is empty"
    return False


async def check_product(context, product, sem, on_in_stock=None):
    async with sem:
        for attempt in (1, 2):
            try:
                cta, title, final_url = await read_product_page(context, product["url"])
                if apply_cta(product, cta, title, final_url) and on_in_stock:
                    on_in_stock(product)  # act right away, don't wait for the rest of the round
                return
            except Exception as e:
                product["status"] = "unknown"
                product["detail"] = "Product page did not load (blocked or slow): " + str(e).splitlines()[0][:120]
                if attempt == 1:
                    await asyncio.sleep(5)


def now_iso():
    return datetime.now().astimezone().isoformat()


class Checker:
    """Shared state for the fast and the normal check: current status per product, history, alerts."""

    def __init__(self, args):
        self.args = args
        self.history = load_history()
        self.current = {}       # id -> latest product dict (with status)
        self.order = []         # ids in watch-list order, for the page
        self.previous = {}      # id -> last status, to log changes
        self.alerted = set()    # ids already alerted/opened in their current in-stock period
        self.errors = {}        # "fast" / "normal" -> last error text (None = fine)
        self.opened_this_round = 0
        self.has_fast = False
        self.fast_ids = set()
        self.browser = None
        self.pw = None
        self.browser_lock = asyncio.Lock()
        self.page_sem = asyncio.Semaphore(args.parallel)  # shared by the normal and shop checks

    async def get_browser(self):
        async with self.browser_lock:
            if self.browser is None or not self.browser.is_connected():
                self.browser = await self.pw.chromium.launch(channel="msedge", headless=not self.args.show)
            return self.browser

    # ---- alerts ----
    def on_in_stock(self, p, limit=True):
        if p["id"] in self.alerted:
            return
        self.alerted.add(p["id"])
        log(f"IN STOCK!  {p['name']}  {p['price']}  {p.get('pageUrl') or p['url']}")
        if not self.args.no_open:
            if not limit or self.opened_this_round < MAX_OPEN_PER_ROUND:
                if limit:
                    self.opened_this_round += 1
                try:
                    webbrowser.open(p.get("pageUrl") or p["url"], new=2)
                    log("Opened in your browser: " + p["name"])
                except Exception as e:
                    log("ERROR opening browser: " + str(e))
            else:
                log(f"Not opened (already opened {MAX_OPEN_PER_ROUND} this round): {p['name']}")
        asyncio.get_running_loop().run_in_executor(None, beep)  # beep without pausing the checks

    # ---- after every check: merge, log changes, history, status.js ----
    def publish(self, products, every):
        checked_at = now_iso()
        for p in products:
            p["checkEvery"] = every
            p["checkedAt"] = checked_at
            was = self.previous.get(p["id"])
            if was and was != p["status"]:
                log(f"CHANGE  {p['name']}: {was} -> {p['status']} ({p['detail']})")
            if p["status"] == "out":
                self.alerted.discard(p["id"])  # sold out again: the next restock alerts again
            self.previous[p["id"]] = p["status"]
            self.current[p["id"]] = p
        for kind, ev in update_history(self.history, products, checked_at):
            if kind == "opened":
                ev["checkEvery"] = every
            else:
                secs = (datetime.fromisoformat(ev["end"]) - datetime.fromisoformat(ev["start"])).total_seconds()
                log(f"SOLD OUT again after ~{secs:.0f} s  {ev['name']}")
        try:
            save_history(self.history)
        except Exception as e:
            log("ERROR writing history.json: " + str(e))
        self.write()

    def write(self):
        errs = [f"{k} check: {v}" for k, v in self.errors.items() if v]
        known = [self.current[i] for i in self.order if i in self.current]
        known += [p for i, p in self.current.items() if i not in self.order]
        result = {"checkedAt": now_iso(), "ok": not errs, "error": " / ".join(errs) or None,
                  "intervalSeconds": self.args.fast_interval if self.has_fast else self.args.interval,
                  "fastIntervalSeconds": self.args.fast_interval, "normalIntervalSeconds": self.args.interval,
                  "shopUrl": SHOP_URL, "products": known, "history": history_for_page(self.history)}
        try:
            write_status(result)
        except Exception as e:
            log("ERROR writing status.js: " + str(e))

    # ---- FAST: keep the page open and reload it ----
    async def fast_loop(self, products):
        if products:
            # spread the fast products over the interval, so their pages don't all load at the same moment
            step = 0 if self.args.once else self.args.fast_interval / len(products)
            await asyncio.gather(*(self.fast_one(p, i * step) for i, p in enumerate(products)))

    async def fast_one(self, product, delay=0):
        args = self.args
        if delay:
            await asyncio.sleep(delay)
        context = page = None
        loaded = False
        fails = 0
        checks = 0
        while True:
            started = time.time()
            p = dict(product)
            try:
                if page is None or checks >= 100:  # fresh page now and then (~50 min at 30 s)
                    if context is not None:
                        try:
                            await context.close()
                        except Exception:
                            pass
                    browser = await self.get_browser()
                    context = await browser.new_context(locale="nl-NL", viewport={"width": 1400, "height": 1000})
                    page = await context.new_page()
                    await page.route("**/*", block_heavy)
                    loaded, checks = False, 0
                cta, title, final_url = await read_open_page(page, product["url"], reload=loaded)
                loaded = True
                checks += 1
                if apply_cta(p, cta, title, final_url):
                    self.on_in_stock(p, limit=False)
                if fails:
                    log(f"Fast check working again: {product['name']}")
                fails = 0
                self.errors["fast"] = None
            except Exception as e:
                fails += 1
                p["status"] = "unknown"
                p["detail"] = "Product page did not load (blocked or slow): " + str(e).splitlines()[0][:120]
                self.errors["fast"] = p["detail"] if fails >= 3 else None
                if fails in (1, 3) or fails % 10 == 0:
                    log(f"Fast check failed ({fails}x): {product['name']}: {p['detail']}")
                page = None  # start with a fresh page next time
            self.publish([p], args.fast_interval)
            if p["status"] == "out" and checks % 30 == 1:
                log(f"Fast check: {product['name']} still unavailable (checked every {args.fast_interval} s)")
            if args.once:
                return
            # back off when the site keeps refusing, so we don't hammer it
            wait = args.fast_interval if fails == 0 else min(30 * fails, 120)
            await asyncio.sleep(max(1, wait - (time.time() - started)))

    # ---- NORMAL: the rest, every --interval seconds ----
    async def normal_loop(self):
        args = self.args
        while True:
            started = time.time()
            try:
                browser = await self.get_browser()
                context = await browser.new_context(locale="nl-NL", viewport={"width": 1400, "height": 1000})
                try:
                    watch = load_watchlist()
                    if args.all:
                        products = await get_shop_products(context)
                        if not products:
                            raise RuntimeError("No products found on the shop page (the layout may have changed).")
                        products = [p for p in products if p["id"] not in self.fast_ids]
                    else:
                        self.order = [p["id"] for p in watch]
                        products = [p for p in watch if not p["fast"]]
                    self.opened_this_round = 0
                    await asyncio.gather(*(check_product(context, p, self.page_sem, self.on_in_stock) for p in products))
                finally:
                    await context.close()
                self.errors["normal"] = None
                self.publish(products, args.interval)
                counts = {s: sum(1 for p in products if p["status"] == s) for s in ("in", "out", "unknown")}
                log(f"Checked {len(products)} {'shop' if args.all else 'other'} products in {time.time() - started:.0f}s: {counts['in']} in stock, "
                    f"{counts['out']} unavailable, {counts['unknown']} unknown")
            except Exception as e:
                self.errors["normal"] = str(e).splitlines()[0][:300]
                log("ERROR  " + self.errors["normal"])
                self.write()
            if args.once:
                return
            await asyncio.sleep(max(5, args.interval - (time.time() - started)))

    # ---- SHOP: every console not on the watch list, every --shop-interval seconds ----
    async def shop_loop(self):
        args = self.args
        if args.shop_interval <= 0 or args.all:  # off, or --all already covers the whole shop
            return
        if not args.once:
            await asyncio.sleep(60)  # let the first normal round finish first, so we don't load too many pages at once
        while True:
            started = time.time()
            try:
                browser = await self.get_browser()
                context = await browser.new_context(locale="nl-NL", viewport={"width": 1400, "height": 1000})
                try:
                    watched = {p["id"] for p in load_watchlist()}
                    products = await get_shop_products(context)
                    if not products:
                        raise RuntimeError("No products found on the shop page (the layout may have changed).")
                    products = [p for p in products if p["id"] not in watched]
                    for p in products:
                        p["group"] = "shop"
                    await asyncio.gather(*(check_product(context, p, self.page_sem, self.on_in_stock) for p in products))
                finally:
                    await context.close()
                self.errors["shop"] = None
                # consoles that are on the watch list now (or left the shop) disappear from this group
                for pid in [i for i, p in self.current.items() if p.get("group") == "shop"]:
                    if pid in watched or pid not in {p["id"] for p in products}:
                        del self.current[pid]
                self.publish(products, args.shop_interval)
                counts = {s: sum(1 for p in products if p["status"] == s) for s in ("in", "out", "unknown")}
                log(f"Shop check: {len(products)} consoles not on the watch list in {time.time() - started:.0f}s: "
                    f"{counts['in']} in stock, {counts['out']} unavailable, {counts['unknown']} unknown")
            except Exception as e:
                self.errors["shop"] = str(e).splitlines()[0][:300]
                log("ERROR shop check  " + self.errors["shop"])
                self.write()
            if args.once:
                return
            await asyncio.sleep(max(60, args.shop_interval - (time.time() - started)))


async def run(args):
    os.makedirs(DATA_DIR, exist_ok=True)
    c = Checker(args)
    watch = load_watchlist()
    c.order = [p["id"] for p in watch]
    fast = [p for p in watch if p["fast"]] if args.fast_interval > 0 else []
    c.has_fast = bool(fast)
    c.fast_ids = {p["id"] for p in fast}
    rest = "all consoles in the shop" if args.all else f"{len(watch) - len(fast)} other products"
    first = f"{', '.join(p['name'] for p in fast)} every {args.fast_interval} s; " if fast else ""
    shop = f"; all other shop consoles every {args.shop_interval // 60} min" if args.shop_interval > 0 and not args.all else ""
    log(f"PS5-Checker v1.5 A started: {first}{rest} every {args.interval} s{shop}. "
        f"{'Visible' if args.show else 'Invisible'} Edge, auto-open {'off' if args.no_open else 'on'}. "
        "Open index.html to see the results. Ctrl+C to stop.")
    async with async_playwright() as pw:
        c.pw = pw
        try:
            await asyncio.gather(c.fast_loop(fast), c.normal_loop(), c.shop_loop())
        finally:
            if c.browser is not None:
                await c.browser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fast-interval", type=int, default=30, help='seconds between checks of the "fast" product(s) (0 = off)')
    ap.add_argument("--interval", type=int, default=60, help="seconds between rounds of the other products")
    ap.add_argument("--shop-interval", type=int, default=900,
                    help="seconds between checks of all shop consoles not on the watch list (0 = off)")
    ap.add_argument("--all", action="store_true", help="check every PS5 product in the shop, not just watchlist.json")
    ap.add_argument("--parallel", type=int, default=3, help="product pages checked at the same time")
    ap.add_argument("--no-open", action="store_true", help="don't open in-stock product pages in your browser")
    ap.add_argument("--once", action="store_true", help="do a single check of everything and exit")
    ap.add_argument("--show", action="store_true", help="use a visible Edge window")
    args = ap.parse_args()
    if args.fast_interval > 0:
        args.fast_interval = max(5, args.fast_interval)
    try:
        asyncio.run(run(args))
    except KeyboardInterrupt:
        log("Stopped.")


if __name__ == "__main__":
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
    main()
