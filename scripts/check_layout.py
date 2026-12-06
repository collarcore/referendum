#!/usr/bin/env python3
"""Layout check for docs/index.html.

Serves docs/ locally and opens every view (today plus each archive tab) at
phone, tablet and desktop widths with every breakdown expanded. It reports:

  - the page scrolling sideways
  - elements sticking out of their card or the page column
  - text wider than its box, or clipped by overflow:hidden
  - overlapping neighbours in label/value rows
  - blocks inside a card that don't share the card's left and right edges
  - content shifting sideways when the scrollbar appears

Screenshots go to check-output/. Exit code 1 if anything fails.

  pip install playwright && python -m playwright install chromium
  python3 scripts/check_layout.py
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
OUT = os.path.join(ROOT, "check-output")
WIDTHS = [360, 390, 768, 1024, 1280]

PROBE = r"""
() => {
  const issues = [];
  const de = document.documentElement, vw = de.clientWidth;
  const name = el => el.id ? "#" + el.id
    : el.tagName.toLowerCase() + (typeof el.className === "string" && el.className.trim() ? "." + el.className.trim().split(/\s+/).join(".") : "");
  const path = el => { const p = []; for (let e = el, i = 0; e && e !== document.body && i < 3; e = e.parentElement, i++) p.unshift(name(e)); return p.join(" > "); };
  const visible = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden" && !el.closest("[hidden]"); };
  const say = (kind, msg) => issues.push(kind + ": " + msg);

  if (de.scrollWidth > vw + 1) say("page", `scrolls sideways (${de.scrollWidth}px > ${vw}px)`);

  // Elements outside their card or the page column (tables scroll on purpose, SVG internals are drawn).
  document.querySelectorAll(".wrap *").forEach(el => {
    if (!visible(el) || el.closest(".tbl") || (el.closest("svg") && el.tagName.toLowerCase() !== "svg")) return;
    const box = el.closest(".card") || el.closest(".wrap");
    if (box === el) return;
    const b = box.getBoundingClientRect(), r = el.getBoundingClientRect();
    if (r.left < b.left - 1 || r.right > b.right + 1)
      say("sticks out", `${path(el)} spans ${Math.round(r.left)}–${Math.round(r.right)}, ${name(box)} is ${Math.round(b.left)}–${Math.round(b.right)}`);
  });

  // Text wider than its box.
  document.querySelectorAll(".wrap *").forEach(el => {
    if (!visible(el) || el.closest("svg")) return;
    const cs = getComputedStyle(el);
    if (cs.display === "inline" || !el.textContent.trim()) return;
    if (el.matches(".bar,.mini,.tbar,.qbar,.tbl,table,tbody,thead,tr")) return;
    if (el.scrollWidth > el.clientWidth + 1) {
      const why = ["hidden", "clip"].includes(cs.overflowX) ? "clipped" : "overflows";
      say("text " + why, `${path(el)} "${el.textContent.trim().replace(/\s+/g, " ").slice(0, 50)}" (${el.scrollWidth}px in ${el.clientWidth}px)`);
    }
  });

  // Numbers must stay on one line.
  document.querySelectorAll(".wrap .big,.wrap .fc-n,.wrap b.num,.wrap td.num,.wrap .votes.num > span").forEach(el => {
    if (!visible(el)) return;
    const range = document.createRange(); range.selectNodeContents(el);
    const lines = new Set([...range.getClientRects()].filter(r => r.width > 0).map(r => Math.round(r.top))).size;
    if (lines > 1) say("wraps", `${path(el)} "${el.textContent.trim()}" breaks onto two lines`);
  });

  // Values in a stats row (header status, card facts) sit on one baseline.
  document.querySelectorAll(".status,.facts").forEach(row => {
    const lines = {};
    [...row.querySelectorAll(":scope > div > b")].filter(visible).forEach(b =>
      (lines[Math.round(b.parentElement.getBoundingClientRect().top)] ||= []).push(Math.round(b.getBoundingClientRect().bottom)));
    Object.values(lines).forEach(bs => { if (Math.max(...bs) - Math.min(...bs) > 1) say("baseline", `${path(row)}: values end at y = ${bs.join(", ")}`); });
  });

  // Breakdown tables fit without sideways scrolling.
  document.querySelectorAll(".tbl").forEach(t => {
    if (visible(t) && t.scrollWidth > t.clientWidth + 1) say("table", `${path(t)} scrolls sideways (${t.scrollWidth}px in ${t.clientWidth}px)`);
  });

  // Side-by-side cards: matching blocks start at the same height (up to the breakdown table).
  const byRow = {};
  document.querySelectorAll(".card").forEach(c => (byRow[Math.round(c.getBoundingClientRect().top)] ||= []).push(c));
  Object.values(byRow).filter(r => r.length > 1).forEach(row => {
    const n = Math.min(...row.map(c => c.children.length));
    for (let i = 0; i < n; i++) {
      const ks = row.map(c => c.children[i]);
      if (ks.some(k => k.tagName === "DETAILS")) break;
      const tops = ks.map(k => Math.round(k.getBoundingClientRect().top));
      if (Math.max(...tops) - Math.min(...tops) > 1) { say("rows", `side-by-side cards: block ${i + 1} (${name(ks[0])}) starts at y = ${tops.join(", ")}`); break; }
    }
  });

  // Neighbours that overlap in label/value rows.
  document.querySelectorAll(".split,.facts,.status,.trow,.legend,.views,.top,.live,.hd-main,header").forEach(row => {
    if (!visible(row)) return;
    const kids = [...row.children].filter(visible).map(k => [k, k.getBoundingClientRect()]);
    for (let i = 0; i < kids.length; i++) for (let j = i + 1; j < kids.length; j++) {
      const [a, ra] = kids[i], [b, rb] = kids[j];
      const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
      const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
      if (ox > 1 && oy > 1) say("overlap", `${path(row)}: ${name(a)} and ${name(b)}`);
    }
  });

  // Blocks inside a card share its content edges.
  document.querySelectorAll(".card").forEach((card, ci) => {
    const kids = [...card.children].filter(visible);
    const L = [...new Set(kids.map(k => Math.round(k.getBoundingClientRect().left)))];
    const R = [...new Set(kids.map(k => Math.round(k.getBoundingClientRect().right)))];
    if (L.length > 1) say("edges", `card ${ci + 1}: blocks start at x = ${L.join(", ")}`);
    if (R.length > 1) say("edges", `card ${ci + 1}: blocks end at x = ${R.join(", ")}`);
  });

  // Cards side by side start at the same height.
  const rows = {};
  document.querySelectorAll(".card").forEach(c => { const r = c.getBoundingClientRect(); (rows[Math.round(r.left)] ||= []).push(r); });
  const cols = Object.values(rows);
  if (cols.length > 1) cols[0].forEach((r, i) => cols.slice(1).forEach(col => {
    if (col[i] && Math.abs(col[i].top - r.top) > 1) say("edges", `cards in row ${i + 1} start at different heights`);
  }));

  return issues;
}
"""

# Content must not move sideways when the page becomes tall enough to scroll.
SHIFT = r"""
() => {
  const wrap = document.querySelector(".wrap");
  const before = wrap.getBoundingClientRect().left;
  const grid = document.getElementById("grid"), shown = grid.style.display;
  grid.style.display = "none";
  const after = wrap.getBoundingClientRect().left;
  grid.style.display = shown;
  return {gutter: getComputedStyle(document.documentElement).scrollbarGutter, shift: Math.abs(before - after)};
}
"""


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass
    handler = functools.partial(Quiet, directory=DOCS)
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    os.makedirs(OUT, exist_ok=True)
    httpd = serve()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/"
    views = ["danes"] + [a["id"] for a in json.load(open(os.path.join(DOCS, "arhiv", "index.json"), encoding="utf-8"))] \
        if os.path.exists(os.path.join(DOCS, "arhiv", "index.json")) else ["danes"]
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for view in views:
            for width in WIDTHS:
                for scheme in (["light", "dark"] if width in (390, 1280) else ["light"]):
                    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
                    errors = []
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                    page.goto(f"{base}#{view}")
                    page.wait_for_selector(".card", timeout=10000)
                    page.evaluate("""() => { document.querySelectorAll('details').forEach(d => d.open = true);
                                            document.querySelectorAll('[data-toggle][aria-expanded=false]').forEach(b => b.click()); }""")
                    page.wait_for_timeout(300)
                    issues = page.evaluate(PROBE) + [f"console: {e}" for e in errors]
                    shift = page.evaluate(SHIFT)
                    # Headless Chromium uses overlay scrollbars, so also require the CSS that reserves the space.
                    if shift["gutter"] != "stable":
                        issues.append("scrollbar: html needs scrollbar-gutter: stable so content doesn't jump left")
                    if shift["shift"] > 0.5:
                        issues.append(f"scrollbar: content moves {shift['shift']:.0f}px when the scrollbar appears")
                    tag = f"{view} {width}px {scheme}"
                    page.screenshot(path=os.path.join(OUT, f"{view}-{width}-{scheme}.png"), full_page=True)
                    if issues:
                        failures += len(issues)
                        print(f"FAIL {tag}")
                        for i in dict.fromkeys(issues):
                            print("   ", i)
                    else:
                        print(f"ok   {tag}")
                    page.close()
        browser.close()
    httpd.shutdown()
    print(f"\n{failures} issue(s). Screenshots in {os.path.relpath(OUT, ROOT)}/")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
