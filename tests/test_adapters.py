"""Тесты адаптеров Instagram/TikTok/Locket/VK-ID/зеркала на подставных данных (без интернета)."""
import sys, types, json, tempfile, os
from datetime import datetime, timezone
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import common
tmp = Path(tempfile.mkdtemp()); common.DATA = tmp
import adapters
from adapters import instagram, tiktok, locket, vkid, vk_mirrors
from adapters.base import Blocked, Unavailable


class R:
    def __init__(s, text="", status=200, url=""):
        s.text, s.status_code, s.url, s.headers = text, status, url, {}
    def json(s): return json.loads(s.text)


class H:
    def __init__(s, pages=None): s.pages = pages or {}; s.calls = []
    def get(s, url, **kw):
        s.calls.append(url)
        for k, v in s.pages.items():
            if url.startswith(k): return v if isinstance(v, R) else R(v)
        return R("", 404)


# --- Instagram (подставная библиотека instaloader)
class Ex: pass
class ProfileNotExistsException(Exception): pass
class LoginRequiredException(Exception): pass
class ConnectionException(Exception): pass
class QueryReturnedNotFoundException(Exception): pass
exc = types.SimpleNamespace(ProfileNotExistsException=ProfileNotExistsException, LoginRequiredException=LoginRequiredException,
                            ConnectionException=ConnectionException, QueryReturnedNotFoundException=QueryReturnedNotFoundException)
class FPost:
    def __init__(s, i, cap="подпись", fail=False):
        s.shortcode, s.caption, s.typename, s.is_video, s.video_url = "SC%d" % i, cap, "GraphImage", False, None
        s.date_utc, s.likes, s.comments, s.url, s.fail = datetime(2026, 12, 20 - i, tzinfo=timezone.utc), 5, 1, "https://cdn/i%d.jpg" % i, fail
    def get_sidecar_nodes(self): return []
class FProfile:
    full_name, username, biography, profile_pic_url, is_private = "Имя", "user1", "bio", "https://cdn/a.jpg", False
    mode = "ok"
    @classmethod
    def from_username(cls, ctx, name):
        if cls.mode == "missing": raise ProfileNotExistsException()
        if cls.mode == "429": raise ConnectionException("429 Too Many Requests")
        if cls.mode == "private": cls.is_private = True
        return cls()
    def get_posts(self):
        if self.mode == "partial":
            yield FPost(1); raise ConnectionException("429 please wait")
        for i in range(1, 4): yield FPost(i)
fake = types.ModuleType("instaloader"); fake.exceptions = exc; fake.Profile = FProfile
fake.Instaloader = lambda **kw: types.SimpleNamespace(context=None)
sys.modules["instaloader"] = fake
cfg = {"post_delay": 0}
r = instagram.fetch_instaloader("https://www.instagram.com/user1/", cfg, H())
assert len(r["posts"]) == 3 and r["posts"][0]["id"] == "SC1" and r["posts"][0]["media"][0]["url"].startswith("https://cdn") and r["listing_complete"]
FProfile.mode = "429"
try: instagram.fetch_instaloader("user1", cfg, H()); assert False
except Blocked as b: assert b.kind == "rate_limit"
FProfile.mode = "missing"
try: instagram.fetch_instaloader("user1", cfg, H()); assert False
except Unavailable: pass
FProfile.mode = "partial"
r = instagram.fetch_instaloader("user1", cfg, H())
assert len(r["posts"]) == 1 and not r["listing_complete"] and "прервана" in r["warning"]
FProfile.mode = "private"
try: instagram.fetch_instaloader("user1", cfg, H()); assert False
except Blocked as b: assert b.kind == "forbidden"
html = '<meta property="og:title" content="Анна К (@anna) • Instagram"><meta property="og:image" content="https://cdn/av.jpg"><meta property="og:description" content="10 Followers">'
r = instagram.fetch_preview("anna", cfg, H({"https://www.instagram.com/anna": html}))
assert r["account"]["name"] == "Анна К" and r["account"]["avatar_url"].endswith("av.jpg")
try: instagram.fetch_preview("anna", cfg, H({"https://www.instagram.com/anna": R("", 200, "https://www.instagram.com/accounts/login/")})); assert False
except Blocked as b: assert b.kind == "auth"
print("instagram ок")

# --- TikTok (подставная yt_dlp)
class DL(Exception): pass
class FakeYDL:
    mode = "ok"
    def __init__(s, o): pass
    def __enter__(s): return s
    def __exit__(s, *a): return False
    def extract_info(s, url, download=False):
        if FakeYDL.mode == "403": raise DL("HTTP Error 403: Forbidden")
        if FakeYDL.mode == "empty": return {"entries": []}
        return {"title": "Name", "entries": [{"id": "111", "title": "t", "description": "описание", "timestamp": 1766000000, "view_count": 10, "like_count": 2, "thumbnails": [{"url": "https://cdn/c.jpg"}], "url": "https://www.tiktok.com/@u/video/111"}]}
y = types.ModuleType("yt_dlp"); y.YoutubeDL = FakeYDL; sys.modules["yt_dlp"] = y
r = tiktok.fetch_ytdlp("https://www.tiktok.com/@u", {}, H())
p = r["posts"][0]
assert p["id"] == "111" and p["stats"]["view_count"] == 10 and p["media"][0]["kind"] == "thumb" and p["date"].startswith("2025")
FakeYDL.mode = "403"
try: tiktok.fetch_ytdlp("u", {}, H()); assert False
except Blocked as b: assert b.kind == "forbidden"
FakeYDL.mode = "empty"
try: tiktok.fetch_ytdlp("u", {}, H()); assert False
except Unavailable: pass
h = H({"https://www.tiktok.com/oembed": json.dumps({"title": "T", "author_name": "A", "thumbnail_url": "https://cdn/t.jpg"})})
r = tiktok.fetch_oembed("u", {"video_urls": ["https://www.tiktok.com/@u/video/5"]}, h)
assert r["posts"][0]["id"] == "5"
print("tiktok ок")

# --- Locket
r = locket.fetch_public_page("https://locket.cam/abc", {}, H({"https://locket.cam/abc": '<meta property="og:title" content="Имя"><meta property="og:image" content="https://cdn/l.jpg">'}))
assert r["account"]["name"] == "Имя" and r["account"]["avatar_url"] and r["posts"] == []
try: locket.fetch_public_page("abc", {}, H({"https://locket.cam/abc": "<html></html>"})); assert False
except Unavailable: pass
print("locket ок")

# --- VK ID + зеркала
assert vkid.clean("https://vk.com/durov?z=1") == "durov" and vkid.clean("@m.vk.com/id55") == "id55"
assert vkid.resolve("https://vk.com/id123", H())["id"] == 123 and vkid.resolve("club77", H())["type"] == "group"
os.environ.pop("VK_SERVICE_KEY", None)
page_ok = '<html><a href="/wall12345_9">x</a></html>'
assert vkid.resolve("nick", H({"https://vk.com/nick": page_ok}))["id"] == 12345
try: vkid.resolve("nick", H({"https://vk.com/nick": "<html>nothing</html>"})); assert False
except Unavailable: pass
common.save(tmp / "vk_mirrors.json", {"mirrors": [
    {"name": "A", "enabled": True, "url_template": "https://m1.test/{id}", "selectors": {"name": "h1", "bio": ".bio"}},
    {"name": "B", "enabled": True, "url_template": "https://m2.test/{id}", "selectors": {"name": "h1"}},
    {"name": "C", "enabled": False, "url_template": "https://m3.test/{id}", "selectors": {"name": "h1"}}]})
h = H({"https://vk.com/nick": page_ok, "https://m1.test/": "<h1>Иван</h1><div class=bio>био</div>", "https://m2.test/": "<h1>Иван</h1>", "https://m3.test/": "<h1>Другой</h1>"})
r = vk_mirrors.fetch("nick", {}, h)
assert r["account"]["name"] == "Иван" and r["account"]["bio"] == "био" and r["posts"] == [] and not any("m3.test" in c for c in h.calls)
assert r["field_sources"]["name"] == ["A", "B"]
closed = H({"https://vk.com/nick": "<html>Это закрытый профиль /wall1_2</html>", "https://m1.test/": "<h1>Иван</h1>"})
try: vk_mirrors.fetch("nick", {}, closed); assert False
except Unavailable as e: assert "зеркала не используются" in str(e)
assert not any("m1.test" in c for c in closed.calls), "зеркало запрошено для закрытого профиля!"
# цепочка VK: API без ключа -> зеркала
res = adapters.run("vk", "nick", {}, h)
assert res["source"].startswith("Зеркала VK")
common.save(tmp / "vk_mirrors.json", {"mirrors": []})
try: adapters.run("vk", "nick", {}, h); assert False
except Blocked as b: assert b.kind == "auth"
print("vk id/зеркала/цепочка ок")
print("ТЕСТЫ АДАПТЕРОВ ПРОЙДЕНЫ")
