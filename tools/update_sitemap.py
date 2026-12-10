#!/usr/bin/env python3
"""Rebuilds sitemap.xml and the blogPost list in blog.html from the files in blog/.

Run it from the project folder before you commit:

    python3 tools/update_sitemap.py

It needs only Python (no installs). For each post it reads the title from og:title,
the date from article:published_time, and the last change from dateModified (or from git).
Home and blog pages use their last git commit date, or today's date if they have unsaved changes.
"""
import datetime
import html
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://goodnessitodo.vercel.app"
TODAY = datetime.date.today().isoformat()


def git(*args):
    try:
        out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                             text=True, check=True)
        return out.stdout.strip()
    except Exception:
        return None


def file_date(path):
    rel = path.relative_to(ROOT).as_posix()
    if git("status", "--porcelain", "--", rel):  # changed or new, not committed yet
        return TODAY
    committed = git("log", "-1", "--format=%cs", "--", rel)
    if committed:
        return committed
    return datetime.date.fromtimestamp(path.stat().st_mtime).isoformat()


def meta(text, prop):
    m = re.search(r'<meta\s+property="%s"\s+content="([^"]*)"' % re.escape(prop), text)
    return html.unescape(m.group(1)) if m else None


def read_post(path):
    text = path.read_text(encoding="utf-8")
    title = meta(text, "og:title")
    if not title:
        t = re.search(r"<title>(.*?)</title>", text, re.S)
        title = html.unescape(t.group(1).split("|")[0].strip()) if t else path.stem
    published = meta(text, "article:published_time") or file_date(path)
    mod = re.search(r'"dateModified":\s*"([^"]+)"', text)
    return {
        "title": title,
        "url": f"{BASE}/blog/{path.name}",
        "published": published,
        "modified": mod.group(1) if mod else file_date(path),
    }


def main():
    posts = sorted((read_post(p) for p in (ROOT / "blog").glob("*.html")),
                   key=lambda p: p["published"], reverse=True)

    newest = max([p["modified"] for p in posts], default="")
    blog_date = max(file_date(ROOT / "blog.html"), newest)
    urls = [(f"{BASE}/", file_date(ROOT / "index.html")),
            (f"{BASE}/blog.html", blog_date)]
    urls += [(p["url"], p["modified"]) for p in posts]

    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines += [f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>" for u, d in urls]
    lines.append("</urlset>")
    (ROOT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # keep the blog's structured data in step with the posts
    blog = ROOT / "blog.html"
    text = blog.read_text(encoding="utf-8")
    m = re.search(r'(<script type="application/ld\+json">\s*)(.*?)(\s*</script>)', text, re.S)
    if m:
        data = json.loads(m.group(2))
        data["blogPost"] = [{"@type": "BlogPosting", "headline": p["title"],
                             "url": p["url"], "datePublished": p["published"]}
                            for p in posts]
        new = json.dumps(data, indent=2, ensure_ascii=False)
        text = text[:m.start(2)] + new + text[m.end(2):]
        blog.write_text(text, encoding="utf-8")

    print(f"sitemap.xml: {len(urls)} pages")
    print(f"blog.html structured data: {len(posts)} post(s)")


if __name__ == "__main__":
    main()
