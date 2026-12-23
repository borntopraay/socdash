"""VK: официальное API с сервисным ключом (секрет VK_SERVICE_KEY). Только открытые стены.
Видео и клипы VK сохраняются как ссылки (скачивание — отдельный этап через yt-dlp)."""
import os
from .base import Blocked, Unavailable, check_response
from . import vkid, vk_mirrors

FALLBACK_ON_BLOCK = True

NAME = "vk"
API = "https://api.vk.com/method/"
V = "5.199"


def _call(http, method, **params):
    key = os.environ.get("VK_SERVICE_KEY", "").strip()
    if not key:
        raise Blocked("auth", "Не задан секрет VK_SERVICE_KEY (сервисный ключ приложения VK)")
    params.update({"access_token": key, "v": V})
    r = http.get(API + method, params=params)
    check_response(r, API + method)
    try:
        j = r.json()
    except ValueError:
        raise Unavailable("VK вернул не JSON")
    if "error" in j:
        e = j["error"]
        code = e.get("error_code")
        if code in (6, 9, 29):
            raise Blocked("rate_limit", "VK: лимит запросов (код %s)" % code)
        if code in (5, 27, 28):
            raise Blocked("auth", "VK: ключ не принят (код %s)" % code)
        if code in (15, 18, 30):
            raise Unavailable("VK: профиль закрыт/удалён (код %s)" % code)
        raise Unavailable("VK API: %s" % e.get("error_msg"))
    return j["response"]


def _best(sizes):
    if not sizes:
        return None
    return max(sizes, key=lambda s: (s.get("width") or 0) * (s.get("height") or 0)).get("url")


def parse_wall(items, owner_id):
    from datetime import datetime, timezone
    out = []
    for it in items:
        media, text = [], it.get("text", "")
        src = it
        if it.get("copy_history"):
            src = it["copy_history"][0]
            text = (text + "\n\n[Репост] " + src.get("text", "")).strip()
        for a in src.get("attachments", []):
            t = a.get("type")
            if t == "photo":
                u = _best(a["photo"].get("sizes"))
                if u:
                    media.append({"kind": "photo", "url": u})
            elif t in ("video", "clip"):
                v = a.get(t) or {}
                vid = "%s_%s" % (v.get("owner_id"), v.get("id"))
                thumb = _best(v.get("image") or v.get("first_frame"))
                if thumb:
                    media.append({"kind": "thumb", "url": thumb})
                media.append({"kind": "video_link", "url": None, "link": "https://vk.com/video" + vid,
                              "name": v.get("title", ""), "reason_hint": "Видео VK сохранено как ссылка"})
            elif t == "doc":
                d = a["doc"]
                media.append({"kind": "gif" if d.get("ext") == "gif" else "document", "url": d.get("url"),
                              "name": d.get("title", ""), "size_hint": d.get("size")})
            elif t == "link":
                l = a["link"]
                text += "\n[Ссылка] %s %s" % (l.get("title", ""), l.get("url", ""))
        stats = {}
        for k, name in (("likes", "likes"), ("reposts", "reposts"), ("comments", "comments"), ("views", "views")):
            if isinstance(it.get(k), dict) and "count" in it[k]:
                stats[name] = it[k]["count"]
        date = datetime.fromtimestamp(it["date"], timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        out.append({"id": str(it["id"]), "url": "https://vk.com/wall%s_%s" % (owner_id, it["id"]),
                    "text": text, "date": date, "edited": bool(it.get("edited")),
                    "stats": stats, "media": media, "pinned": bool(it.get("is_pinned"))})
    return out


def fetch(target, cfg, http, known_ids=None):
    if not os.environ.get("VK_SERVICE_KEY", "").strip():
        raise Blocked("auth", "Не задан секрет VK_SERVICE_KEY (сервисный ключ приложения VK)")
    ids = vkid.resolve(target, http, api=lambda m, **p: _call(http, m, **p))
    kind, oid = ids["type"], ids["id"]
    if kind == "group":
        g = _call(http, "groups.getById", group_ids=oid, fields="description,screen_name")
        g = (g.get("groups") if isinstance(g, dict) else g)[0]
        account = {"name": g.get("name"), "username": g.get("screen_name"), "bio": g.get("description", ""),
                   "avatar_url": g.get("photo_200") or g.get("photo_100"), "url": "https://vk.com/" + (g.get("screen_name") or "club%s" % oid)}
        owner = -oid
    else:
        u = _call(http, "users.get", user_ids=oid, fields="photo_200,screen_name,status,about")[0]
        account = {"name": ("%s %s" % (u.get("first_name", ""), u.get("last_name", ""))).strip(),
                   "username": u.get("screen_name"), "bio": (u.get("status") or "") + (("\n" + u["about"]) if u.get("about") else ""),
                   "avatar_url": u.get("photo_200"), "url": "https://vk.com/" + (u.get("screen_name") or "id%s" % oid)}
        owner = oid
        if u.get("is_closed") and not u.get("can_access_closed"):
            return {"account": account, "posts": [], "listing_complete": False}
    posts, complete = [], True
    for page in range(int(cfg.get("max_pages", 2))):
        w = _call(http, "wall.get", owner_id=owner, count=100, offset=page * 100)
        items = w.get("items", [])
        posts += parse_wall(items, owner)
        if len(items) < 100 or (known_ids and all(str(i["id"]) in known_ids for i in items)):
            break
    return {"account": account, "posts": posts, "listing_complete": complete and bool(posts)}


def fetch_mirrors(target, cfg, http, known_ids=None):
    """Запасной источник: зеркала. Только для СЕЙЧАС ОТКРЫТЫХ профилей; закрытые/удалённые не запрашиваются."""
    return vk_mirrors.fetch(target, cfg, http)


SOURCES = [("VK API (сервисный ключ)", fetch), ("Зеркала VK (запасной источник)", fetch_mirrors)]


def sources_for(cfg):
    return SOURCES
