"""Автотесты ядра на подставных данных (без интернета). Запуск: python tests/test_core.py"""
import os, sys, tempfile, shutil, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import common
tmp = Path(tempfile.mkdtemp())
common.DATA, common.MEDIA = tmp / "data", tmp / "media"
import archive, history, main as M
import adapters
from adapters import telegram, vk
from adapters.base import Blocked

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


def tg_html(posts):
    items = ""
    for pid, text, extra in posts:
        items += ('<div class="tgme_widget_message" data-post="chan/%s"><a class="tgme_widget_message_photo_wrap" style="background-image:url(\'https://cdn/p%s.jpg\')"></a>'
                  '<div class="tgme_widget_message_text">%s</div><span class="tgme_widget_message_views">1.2K</span>'
                  '<div class="tgme_widget_message_reactions"><span class="tgme_reaction">\U0001F44D 15</span></div>'
                  '<span class="tgme_widget_message_meta"><a class="tgme_widget_message_date" href="https://t.me/chan/%s"><time datetime="2026-12-%02dT10:00:00+00:00"></time></a>%s</span></div>') % (pid, pid, text, pid, int(pid) % 28 + 1, extra)
    return ('<div class="tgme_channel_info_header_title">Канал</div><div class="tgme_channel_info_header_username">@chan</div>'
            '<div class="tgme_channel_info_description">Описание</div>') + items


class R:
    def __init__(self, text="", status=200, content=b"", headers=None):
        self.text, self.status_code, self.content, self.headers = text, status, content, headers or {}
    def iter_content(self, n):
        yield self.content
    def close(self): pass
    def json(self): return json.loads(self.text)


class FakeHttp:
    def __init__(self): self.pages, self.calls = [], []
    def get(self, url, **kw):
        self.calls.append(url)
        if url.startswith("https://cdn/"):
            return R(content=PNG + url.encode(), headers={"Content-Type": "image/png"})
        return self.pages.pop(0) if self.pages else R(status=404)


def run(posts, pid="p1", complete=True, http=None):
    settings = dict(M.DEFAULT_SETTINGS)
    http = http or FakeHttp()
    http.pages = [R(tg_html(posts))]
    store = archive.MediaStore(settings, http, common.MEDIA, common.DATA / "media_index.json")
    state = {"tasks": {}}
    out = {"activity": [], "history": []}
    st = M.run_one(pid, "Тест", "telegram", {"target": "chan", "max_pages": 1}, settings, http, state, store, out)
    store.flush()
    return st, state["tasks"][pid + "/telegram"], out, store


def posts_file(): return common.load(common.DATA / "profiles/p1/telegram.json", {})


# 1. первичный импорт + дедупликация
st, e, out, store = run([("1", "первый", ""), ("2", "второй", "")])
assert st == "done", e
d = posts_file()
assert len(d["posts"]) == 2 and all(p["status"] == "active" for p in d["posts"].values())
assert d["posts"]["1"]["stats"]["views"] == 1200 and d["posts"]["1"]["stats"]["reactions"]
assert d["posts"]["1"]["media"][0]["sha256"] and Path(tmp, d["posts"]["1"]["media"][0]["path"]).exists()
assert d["account"]["name"] == "Канал" and d["account"]["username"] == "chan"
print("1 импорт ок, файлов:", len(store.files))

# 2. повтор без изменений: нет дублей, нет скачивания
h = FakeHttp()
st, e, out, store = run([("1", "первый", ""), ("2", "второй", "")], http=h)
assert not [c for c in h.calls if c.startswith("https://cdn/")], "повторное скачивание!"
assert e["last_counts"]["new"] == 0 and e["last_counts"]["changed"] == 0
print("2 дедупликация ок")

# 3. новая и изменённая публикации
st, e, out, store = run([("3", "третий", ""), ("1", "первый ИЗМЕНЁН", " edited"), ("2", "второй", "")])
d = posts_file()
assert d["posts"]["3"]["status"] == "new" and d["posts"]["1"]["status"] == "modified"
assert len(d["posts"]["1"]["versions"]) == 2 and e["last_counts"]["changed"] == 1
assert any(x["type"] == "post_text" and x["old"] == "первый" for x in out["history"])
print("3 новые/изменённые ок")

# 4. удаление: пост 2 пропал — подтверждается только после 3 проверок
for i in (1, 2):
    run([("3", "третий", ""), ("1", "первый ИЗМЕНЁН", "")])
    assert posts_file()["posts"]["2"]["status"] == "unconfirmed", i
st, e, out, store = run([("3", "третий", ""), ("1", "первый ИЗМЕНЁН", "")])
p2 = posts_file()["posts"]["2"]
assert p2["status"] == "deleted" and p2["deleted_at"] and p2["text"] == "второй" and p2["media"][0]["path"]
assert e["last_counts"]["deleted"] == 1
print("4 удаление ок")

# 5. сбой сети/CAPTCHA не ломает данные и не удаляет посты
h = FakeHttp(); h.pages = [R("<html>captcha</html>", 200)]
store = archive.MediaStore(M.DEFAULT_SETTINGS, h, common.MEDIA, common.DATA / "media_index.json")
state = {"tasks": {}}; out = {"activity": [], "history": []}
st = M.run_one("p1", "Тест", "telegram", {"target": "chan"}, M.DEFAULT_SETTINGS, h, state, store, out)
assert st == "captcha" and state["tasks"]["p1/telegram"]["cooldown_until"] and len(posts_file()["posts"]) == 3
ok, why = M.is_due(state["tasks"]["p1/telegram"], {"network": "telegram"}, M.DEFAULT_SETTINGS, True)
assert not ok and "пауза" in why
state["tasks"]["p1/telegram"]["resume"] = True
assert M.is_due(state["tasks"]["p1/telegram"], {"network": "telegram"}, M.DEFAULT_SETTINGS, False)[0]
print("5 CAPTCHA/пауза/возобновление ок")

# 6. заглушка Instagram и 429
st = M.run_one("p1", "Тест", "instagram", {"target": "x"}, M.DEFAULT_SETTINGS, FakeHttp(), state, store, out)
assert st == "error" and state["tasks"]["p1/instagram"]["last_error"]
h = FakeHttp(); h.pages = [R("", 429)]
store = archive.MediaStore(M.DEFAULT_SETTINGS, h, common.MEDIA, common.DATA / "media_index.json")
assert M.run_one("p1", "Тест", "telegram", {"target": "chan"}, M.DEFAULT_SETTINGS, h, state, store, out) == "platform_limited"
print("6 заглушка/429 ок")

# 7. лимит размера файла
big = archive.MediaStore({"max_file_mb": 0.00001, "repo_limit_mb": 900}, FakeHttp(), common.MEDIA, tmp / "idx2.json")
m = big.fetch({"kind": "photo", "url": "https://cdn/big.jpg"}, "x")
assert m["archive"] == "skipped", m
print("7 лимит размера ок")

# 8. VK разбор стены
items = [{"id": 5, "date": 1766000000, "text": "vk пост", "likes": {"count": 3}, "views": {"count": 9},
          "attachments": [{"type": "photo", "photo": {"sizes": [{"url": "u1", "width": 10, "height": 10}, {"url": "u2", "width": 100, "height": 100}]}},
                          {"type": "video", "video": {"owner_id": -1, "id": 7, "title": "v", "image": [{"url": "t", "width": 1, "height": 1}]}}]}]
vp = vk.parse_wall(items, -1)[0]
assert vp["id"] == "5" and vp["media"][0]["url"] == "u2" and vp["stats"]["likes"] == 3 and vp["media"][2]["link"].endswith("-1_7")
os.environ.pop("VK_SERVICE_KEY", None)
try:
    vk.fetch("durov", {}, FakeHttp()); assert False
except Blocked as b:
    assert b.kind == "auth"
print("8 VK ок")

# 9. хранение и статистика
s = M.storage_stats(M.DEFAULT_SETTINGS, {})
assert s["total_bytes"] > 0 and s["level"] == "ok"
shutil.rmtree(tmp)
print("ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
