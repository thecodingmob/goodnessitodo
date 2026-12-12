#!/usr/bin/env python3
"""Lightweight site checks. Run from the project folder:

    python3 tools/check_site.py

Checks internal links and anchors resolve, JSON-LD parses and its CSP
hashes are present in vercel.json, sitemap/feed XML parses, vercel.json is
valid, pages use lang="en-NG", there are no inline styles or inline event
handlers (the CSP forbids them), the fonts use font-display:swap, and the
honeypot field name matches between index.html, js/main.js and
api/contact.py. Exits non-zero and prints every problem it finds.
"""
import base64
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
PAGES = ["index.html", "blog.html", "404.html"] + sorted(
    str(p.relative_to(ROOT)) for p in (ROOT / "blog").glob("*.html"))
problems = []


def check(condition, message):
    if not condition:
        problems.append(message)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.refs = []          # (attr, value)
        self.lang = None
        self.inline = []        # inline style / on* attributes
        self.jsonld = []
        self._in_jsonld = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang")
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        for attr in ("href", "src", "action"):
            if attrs.get(attr):
                self.refs.append((attr, attrs[attr]))
        for name in attrs:
            if name == "style" or name.startswith("on"):
                self.inline.append(f"{tag}[{name}]")
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self._in_jsonld = True
            self.jsonld.append("")

    def handle_endtag(self, tag):
        if tag == "script":
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_jsonld:
            self.jsonld[-1] += data


pages = {}
for rel in PAGES:
    path = ROOT / rel
    check(path.exists(), f"{rel}: missing")
    if not path.exists():
        continue
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    pages[rel] = page
    check(page.lang == "en-NG", f'{rel}: lang is {page.lang!r}, expected "en-NG"')
    check(not page.inline, f"{rel}: inline style/handler attributes {page.inline} break the CSP")
    for block in page.jsonld:
        try:
            json.loads(block)
        except ValueError as exc:
            problems.append(f"{rel}: JSON-LD does not parse: {exc}")

# internal links, assets and anchors
for rel, page in pages.items():
    base = (ROOT / rel).parent
    for attr, value in page.refs:
        if value.startswith(("mailto:", "tel:", "data:", "javascript:")):
            continue
        parsed = urlparse(value)
        if parsed.scheme in ("http", "https"):
            if parsed.netloc != "goodnessitodo.vercel.app":
                continue  # external link, not checked here
            target = parsed.path.lstrip("/") or "index.html"
        elif value.startswith("/"):
            if value.startswith("/api/"):
                continue  # serverless function, not a file
            target = parsed.path.lstrip("/") or "index.html"
        else:
            target = str((base / unquote(parsed.path)).resolve().relative_to(ROOT.resolve())) \
                if parsed.path else rel
        if parsed.path or value.startswith("/"):
            check((ROOT / target).exists(), f"{rel}: {attr}={value!r} -> missing file {target}")
        if parsed.fragment:
            target_page = pages.get(target)
            if target_page is not None:
                check(parsed.fragment in target_page.ids,
                      f"{rel}: {attr}={value!r} -> no id #{parsed.fragment} in {target}")

# XML files parse
for rel in ("sitemap.xml", "feed.xml"):
    try:
        ET.parse(ROOT / rel)
    except Exception as exc:
        problems.append(f"{rel}: XML does not parse: {exc}")

# vercel.json parses and carries the JSON-LD CSP hashes
try:
    vercel = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    csp = ""
    for rule in vercel.get("headers", []):
        for header in rule.get("headers", []):
            if header.get("key") == "Content-Security-Policy":
                csp = header.get("value", "")
    check("default-src 'self'" in csp, "vercel.json: CSP missing default-src 'self'")
    check("'unsafe-inline'" not in csp, "vercel.json: CSP must not allow unsafe-inline")
    for rel, page in pages.items():
        for block in page.jsonld:
            digest = base64.b64encode(hashlib.sha256(block.encode()).digest()).decode()
            check(f"'sha256-{digest}'" in csp,
                  f"{rel}: JSON-LD hash sha256-{digest} missing from CSP in vercel.json "
                  "(recompute it after editing structured data)")
except Exception as exc:
    problems.append(f"vercel.json: does not parse: {exc}")

# fonts must not hide text while loading
css = (ROOT / "css/style.css").read_text(encoding="utf-8")
check(css.count("font-display: swap") >= 2, "css/style.css: both @font-face rules need font-display: swap")

# honeypot name must agree everywhere
for rel in ("index.html", "js/main.js", "api/contact.py"):
    text = (ROOT / rel).read_text(encoding="utf-8")
    check("hp_check_7f3" in text, f"{rel}: honeypot field hp_check_7f3 not found")
    check('name="website"' not in text and 'data.get("website")' not in text,
          f"{rel}: old honeypot name 'website' still present")

if problems:
    print("Site checks FAILED:")
    for problem in problems:
        print(" -", problem)
    sys.exit(1)
print(f"Site checks passed ({len(pages)} pages).")
