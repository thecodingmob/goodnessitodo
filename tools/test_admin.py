#!/usr/bin/env python3
"""Tests for api/admin.py with a mocked GitHub. Run from the project folder:

    python3 -m unittest tools.test_admin -v
    # or: python3 tools/test_admin.py
"""
import base64
import datetime
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("admin", ROOT / "api" / "admin.py")
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)

TODAY = datetime.date(2026, 12, 12)
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


def site_files():
    files = {}
    for rel in ("data/projects.json", "data/posts.json", "index.html",
                "blog.html", "sitemap.xml", "feed.xml", "vercel.json"):
        files[rel] = (ROOT / rel).read_text(encoding="utf-8")
    return files


class FakeGitHub(admin.GitHubClient):
    """In-memory GitHub: publish() applies files like one atomic commit."""

    def __init__(self, files, conflict_once=False):
        self.files = dict(files)
        self.head = "head-1"
        self.conflict_once = conflict_once
        self.published = []

    def head_sha(self):
        return self.head

    def get_file_text(self, path, ref):
        value = self.files.get(path)
        return value if isinstance(value, str) else None

    def publish(self, files, message, head_sha):
        if self.conflict_once:
            self.conflict_once = False
            self.head = "head-2"  # someone else committed first
            raise admin.GitHubError(422, "Reference update failed")
        self.files.update(files)
        self.published.append((message, dict(files)))
        self.head = "head-next"
        return {"sha": "abc123", "url": "https://github.com/x/y/commit/abc123"}


def valid_project(**overrides):
    data = {
        "title": "New Bakery Site", "category": "Bakery website",
        "description": "A warm website for a bakery taking orders on WhatsApp.",
        "details": "First paragraph.\n\nSecond paragraph.",
        "url": "https://bakery.example.com",
        "tools": "HTML, CSS, WhatsApp forms",
        "highlights": "Designed the menu pages\nConnected the order form",
        "imageData": base64.b64encode(PNG).decode(),
        "accent": "yellow", "order": "", "featured": False,
    }
    data.update(overrides)
    return data


def valid_post(**overrides):
    data = {
        "title": "What I Learned This Week", "slug": "", "date": "2026-12-12",
        "topic": "Learning",
        "excerpt": "A short, honest summary of the week and what it taught me.",
        "body": ("Opening paragraph with **bold** and a "
                 "[link](https://example.com).\n\n## A heading\n\n"
                 "- first point\n- second point\n\n" + "More words here. " * 20),
    }
    data.update(overrides)
    return data


class ConfigAndSessionTests(unittest.TestCase):
    def test_missing_env_fails_closed(self):
        config = admin.env_config({})
        self.assertFalse(config["configured"])
        self.assertEqual(len(config["missing"]), 3)

    def test_short_password_and_secret_rejected(self):
        config = admin.env_config({
            "ADMIN_PASSWORD": "short", "ADMIN_SESSION_SECRET": "short",
            "GITHUB_TOKEN": "token"})
        self.assertFalse(config["configured"])

    def test_session_round_trip_expiry_and_tamper(self):
        token, csrf = admin.make_session("s" * 40, now=1000)
        payload = admin.verify_session(token, "s" * 40, now=1001)
        self.assertEqual(payload["csrf"], csrf)
        self.assertIsNone(admin.verify_session(
            token, "s" * 40, now=1000 + admin.SESSION_SECONDS + 1))
        self.assertIsNone(admin.verify_session(token + "x", "s" * 40, now=1001))
        self.assertIsNone(admin.verify_session(token, "t" * 40, now=1001))

    def test_origin_allowlist(self):
        self.assertTrue(admin.origin_allowed("https://goodness.cv", {}))
        self.assertTrue(admin.origin_allowed("https://www.goodness.cv", {}))
        self.assertTrue(admin.origin_allowed("https://goodnessitodo.vercel.app", {}))
        self.assertTrue(admin.origin_allowed(
            "https://goodnessitodo-git-admin-team.vercel.app", {}))
        self.assertTrue(admin.origin_allowed("http://localhost:8000", {}))
        self.assertFalse(admin.origin_allowed("https://evil.example.com", {}))
        self.assertFalse(admin.origin_allowed("", {}))
        self.assertFalse(admin.origin_allowed(
            "https://goodnessitodo.evil.example.com", {}))


class ValidationTests(unittest.TestCase):
    def test_project_validation_and_image_sniffing(self):
        project, raw, ext = admin.validate_project(valid_project())
        self.assertEqual(project["id"], "new-bakery-site")
        self.assertEqual(ext, "png")
        self.assertEqual(raw, PNG)
        self.assertEqual(admin.sniff_image(JPEG)[0], "jpg")
        self.assertIsNone(admin.sniff_image(b"not an image"))

    def test_project_rejects_bad_url_and_fake_image(self):
        with self.assertRaises(admin.AdminError):
            admin.validate_project(valid_project(url="http://insecure.example.com"))
        with self.assertRaises(admin.AdminError):
            admin.validate_project(valid_project(
                imageData=base64.b64encode(b"<script>alert(1)</script>").decode()))

    def test_project_rejects_oversized_image(self):
        big = PNG + b"0" * admin.MAX_IMAGE_BYTES
        with self.assertRaises(admin.AdminError):
            admin.validate_project(valid_project(
                imageData=base64.b64encode(big).decode()))

    def test_post_validation_slug_and_future_date(self):
        post, _ = admin.validate_post(valid_post(), today=TODAY)
        self.assertEqual(post["slug"], "what-i-learned-this-week")
        self.assertGreaterEqual(post["readingMinutes"], 1)
        with self.assertRaises(admin.AdminError):
            admin.validate_post(valid_post(date="2027-01-01"), today=TODAY)
        with self.assertRaises(admin.AdminError):
            admin.validate_post(valid_post(body="too short"), today=TODAY)

    def test_markdown_escapes_html_and_unsafe_links(self):
        out = admin.render_markdown(
            "Hello <script>alert(1)</script> **bold** "
            "[ok](https://example.com) [bad](javascript:alert(1))\n\n"
            "## Head <b>x</b>\n\n- item <i>y</i>")
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("<strong>bold</strong>", out)
        self.assertIn('href="https://example.com"', out)
        self.assertNotIn('href="javascript:', out)
        self.assertIn("<h2>Head &lt;b&gt;x&lt;/b&gt;</h2>", out)
        self.assertIn("<li>item &lt;i&gt;y&lt;/i&gt;</li>", out)


class PublishTests(unittest.TestCase):
    def test_add_project_publishes_atomically(self):
        client = FakeGitHub(site_files())
        project, raw, ext = admin.validate_project(valid_project())
        result = admin.add_project(client, project, raw, ext)
        self.assertEqual(result["sha"], "abc123")
        self.assertEqual(len(client.published), 1)  # one commit for everything
        files = client.published[0][1]
        self.assertIn("img/projects/new-bakery-site.png", files)
        self.assertIn("data/projects.json", files)
        self.assertIn("index.html", files)
        self.assertIn("vercel.json", files)
        self.assertIn("New Bakery Site", client.files["index.html"])
        data = json.loads(client.files["data/projects.json"])
        self.assertEqual(len(data["projects"]), 3)
        self.assertEqual(data["projects"][-1]["image"],
                         "img/projects/new-bakery-site.png")

    def test_add_project_duplicate_rejected(self):
        client = FakeGitHub(site_files())
        project, raw, ext = admin.validate_project(valid_project(title="BrandME"))
        with self.assertRaises(admin.AdminError):
            admin.add_project(client, project, raw, ext)
        self.assertEqual(client.published, [])

    def test_add_post_generates_article_sitemap_feed_and_csp(self):
        client = FakeGitHub(site_files())
        post, body = admin.validate_post(valid_post(
            title='A <script>alert("x")</script> Title'), today=TODAY)
        admin.add_post(client, post, body, today=TODAY)
        article = client.files[post["url"]]
        self.assertNotIn('<script>alert("x")</script> Title', article)
        self.assertIn("&lt;script&gt;", article)
        self.assertIn(post["slug"], client.files["sitemap.xml"])
        self.assertIn(post["slug"], client.files["feed.xml"])
        self.assertIn("A &lt;script&gt;", client.files["blog.html"])
        # the new article's JSON-LD hash must be in the CSP
        block = admin._jsonld_blocks(article)[0]
        self.assertIn(admin._csp_hash(block), client.files["vercel.json"])
        posts = json.loads(client.files["data/posts.json"])["posts"]
        self.assertEqual(len(posts), 2)

    def test_add_post_duplicate_slug_rejected(self):
        client = FakeGitHub(site_files())
        post, body = admin.validate_post(
            valid_post(slug="deploying-from-my-phone"), today=TODAY)
        with self.assertRaises(admin.AdminError):
            admin.add_post(client, post, body, today=TODAY)

    def test_conflict_retries_once_with_fresh_read(self):
        client = FakeGitHub(site_files(), conflict_once=True)
        project, raw, ext = admin.validate_project(valid_project())
        result = admin.add_project(client, project, raw, ext)
        self.assertEqual(result["sha"], "abc123")
        self.assertEqual(len(client.published), 1)

    def test_github_publish_builds_one_tree_and_commit(self):
        calls = []

        class Recording(admin.GitHubClient):
            def __init__(self):
                self.owner, self.repo = "o", "r"
                self.branch, self.token = "main", "secret-token"

            def request(self, method, path, payload=None):
                calls.append((method, path, payload))
                if path.endswith("/git/blobs"):
                    return {"sha": "blob-" + str(len(calls))}
                if path.endswith("/git/trees"):
                    return {"sha": "tree-1"}
                if path.endswith("/git/commits") and method == "POST":
                    return {"sha": "commit-1"}
                if "/git/commits/" in path:
                    return {"tree": {"sha": "base-tree"}}
                return {}

        client = Recording()
        result = client.publish({"a.txt": "hello", "img/x.png": PNG},
                                "msg", "head-1")
        self.assertEqual(result["sha"], "commit-1")
        tree_call = [c for c in calls if c[1].endswith("/git/trees")][0]
        self.assertEqual(tree_call[2]["base_tree"], "base-tree")
        self.assertEqual(len(tree_call[2]["tree"]), 2)
        commit_call = [c for c in calls
                       if c[1].endswith("/git/commits") and c[0] == "POST"][0]
        self.assertEqual(commit_call[2]["parents"], ["head-1"])
        patch = [c for c in calls if c[0] == "PATCH"][0]
        self.assertFalse(patch[2]["force"])




class HandlerTests(unittest.TestCase):
    """Exercise the HTTP handler with stubbed request/response plumbing."""

    def setUp(self):
        self.env = {
            "ADMIN_PASSWORD": "correct horse battery",
            "ADMIN_SESSION_SECRET": "s" * 40,
            "GITHUB_TOKEN": "test-token",
        }
        self._old = {k: admin.os.environ.get(k) for k in self.env}
        admin.os.environ.update(self.env)
        admin._login_attempts.clear()

    def tearDown(self):
        for key, value in self._old.items():
            if value is None:
                admin.os.environ.pop(key, None)
            else:
                admin.os.environ[key] = value

    def call(self, payload, headers=None, cookie=None):
        import io
        body = json.dumps(payload).encode()
        h = admin.handler.__new__(admin.handler)
        h.headers = {"Content-Type": "application/json", "X-Admin-Request": "1",
                     "Origin": "https://goodnessitodo.vercel.app",
                     "Content-Length": str(len(body))}
        if cookie:
            h.headers["Cookie"] = cookie
        if headers:
            h.headers.update(headers)
        h.rfile = io.BytesIO(body)
        h.wfile = io.BytesIO()
        h.client_address = ("203.0.113.9", 1234)
        sent = {"headers": {}}
        h.send_response = lambda status: sent.update(status=status)
        h.send_header = lambda k, v: sent["headers"].update({k: v})
        h.end_headers = lambda: None
        h.do_POST()
        return sent["status"], json.loads(h.wfile.getvalue()), sent.get("headers", {})

    def test_status_reports_setup_and_login_flow(self):
        status, data, _ = self.call({"action": "status"})
        self.assertEqual(status, 200)
        self.assertTrue(data["configured"])
        self.assertFalse(data["authenticated"])

        status, data, _ = self.call({"action": "login", "password": "wrong password"})
        self.assertEqual(status, 401)

        status, data, headers = self.call(
            {"action": "login", "password": "correct horse battery"})
        self.assertEqual(status, 200)
        cookie = headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("Secure", cookie)
        self.assertIn("SameSite=Strict", cookie)
        session_cookie = cookie.split(";")[0]

        status, data, _ = self.call({"action": "status"}, cookie=session_cookie)
        self.assertTrue(data["authenticated"])
        csrf = data["csrf"]

        # mutation without CSRF token is rejected before any GitHub call
        status, data, _ = self.call(
            {"action": "add_project", **valid_project()}, cookie=session_cookie)
        self.assertEqual(status, 403)
        # and with a wrong token too
        status, data, _ = self.call(
            {"action": "logout"}, cookie=session_cookie,
            headers={"X-CSRF-Token": "nope"})
        self.assertEqual(status, 403)
        # correct token logs out
        status, data, headers = self.call(
            {"action": "logout"}, cookie=session_cookie,
            headers={"X-CSRF-Token": csrf})
        self.assertEqual(status, 200)
        self.assertIn("Max-Age=0", headers["Set-Cookie"])

    def test_cross_origin_and_missing_custom_header_rejected(self):
        status, _, _ = self.call({"action": "status"},
                                 headers={"Origin": "https://evil.example.com"})
        self.assertEqual(status, 403)
        status, _, _ = self.call({"action": "status"},
                                 headers={"X-Admin-Request": ""})
        self.assertEqual(status, 403)

    def test_unconfigured_admin_fails_closed(self):
        for key in self.env:
            admin.os.environ.pop(key, None)
        status, data, _ = self.call({"action": "status"})
        self.assertEqual(status, 200)
        self.assertFalse(data["configured"])
        self.assertTrue(data["missing"])
        status, data, _ = self.call({"action": "login", "password": "whatever12345"})
        self.assertEqual(status, 503)


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]], verbosity=2)
