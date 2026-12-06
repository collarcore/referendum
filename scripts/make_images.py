#!/usr/bin/env python3
"""Render the site icons and the link-preview image from docs/favicon.svg.

  python3 scripts/make_images.py

Writes docs/favicon-32.png, docs/apple-touch-icon.png (180 px) and docs/og.png
(1200 x 630, used by og:image / twitter:image). Needs Playwright with Chromium.
"""
import os
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
ICON = open(os.path.join(DOCS, "favicon.svg"), encoding="utf-8").read()

OG = """<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Archivo:wght@500;600;800&family=IBM+Plex+Mono:wght@500&display=block">
<style>
  :root{--bg:#0f161b;--fg:#e7edf1;--muted:#93a2ad;--line:#2a3842;--za:#5fb1cf;--proti:#e07a6c}
  *{box-sizing:border-box;margin:0}
  body{width:1200px;height:630px;background:var(--bg);color:var(--fg);font-family:Archivo,system-ui,sans-serif;
       padding:72px 80px;display:flex;flex-direction:column;justify-content:space-between}
  .top{display:flex;align-items:center;gap:20px}
  .top svg{width:64px;height:64px}
  .eyebrow{font-size:22px;font-weight:600;letter-spacing:.12em;text-transform:uppercase;color:var(--muted)}
  h1{font-size:84px;font-weight:800;line-height:1;letter-spacing:-.015em;margin-top:44px}
  p{font-size:30px;color:var(--muted);margin-top:22px;max-width:900px;line-height:1.3}
  .bar{position:relative;height:28px;display:flex;border-radius:4px;overflow:hidden}
  .bar i{display:block;height:100%}
  .mid{position:absolute;left:50%;top:-10px;bottom:-10px;width:4px;margin-left:-2px;background:var(--fg)}
  .wrap{position:relative}
  .labels{display:flex;justify-content:space-between;margin-top:16px;font:500 24px "IBM Plex Mono",monospace}
  .labels b{font-weight:500}
</style></head><body>
  <div>
    <div class="top">%ICON%<span class="eyebrow">Začasni izidi · DVK</span></div>
    <h1>Referendumi v Sloveniji</h1>
    <p>Sprotni izidi štetja, trend med štetjem in napoved končnega izida.</p>
  </div>
  <div>
    <div class="wrap"><div class="bar"><i style="width:56%;background:var(--za)"></i><i style="width:44%;background:var(--proti)"></i></div><div class="mid"></div></div>
    <div class="labels"><b style="color:var(--za)">ZA</b><span style="color:var(--muted)">collarcore.github.io/referendum</span><b style="color:var(--proti)">PROTI</b></div>
  </div>
</body></html>""".replace("%ICON%", ICON)


def main():
    with sync_playwright() as p:
        b = p.chromium.launch()
        for size, name in ((32, "favicon-32.png"), (180, "apple-touch-icon.png")):
            pg = b.new_page(viewport={"width": size, "height": size})
            pg.set_content(f'<style>*{{margin:0}}svg{{width:{size}px;height:{size}px;display:block}}</style>{ICON}')
            pg.screenshot(path=os.path.join(DOCS, name), omit_background=True)
            pg.close()
        pg = b.new_page(viewport={"width": 1200, "height": 630})
        pg.set_content(OG, wait_until="networkidle")
        pg.evaluate("document.fonts.ready")
        pg.screenshot(path=os.path.join(DOCS, "og.png"))
        b.close()
    print("wrote favicon-32.png, apple-touch-icon.png, og.png")


if __name__ == "__main__":
    main()
