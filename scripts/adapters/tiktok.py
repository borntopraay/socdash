"""TikTok: список публичных видео профиля через yt-dlp (Unlicense), без входа.
Известно: TikTok часто отвечает 403/пустым списком без cookies и блокирует частые запросы.
Запасной источник: oEmbed для видео, ссылки на которые вы перечислили в настройках (video_urls).
Не реализовано: Stories, лайки/репосты аккаунта, скачивание самих видео (сохраняется ссылка и обложка)."""
import re
from datetime import datetime, timezone
from .base import Blocked, Unavailable, check_response

NAME = "tiktok"


def _name(target):
    t = (target or "").strip()
    t = re.sub(r"^https?://(www\.)?tiktok\.com/", "", t, flags=re.I)
    return t.split("?")[0].strip("/").lstrip("@").split("/")[0]


def _map(msg):
    m = msg.lower()
    if any(x in m for x in ("429", "too many")):
        return Blocked("rate_limit", "TikTok ограничил частоту запросов")
    if "captcha" in m or "verify" in m:
        return Blocked("captcha", "TikTok показал проверку (CAPTCHA)")
    if any(x in m for x in ("403", "forbidden", "private", "blocked")):
        return Blocked("forbidden", "TikTok отказал в доступе (403/закрытый профиль)")
    return Unavailable("TikTok/yt-dlp: " + msg[:150])


def parse_entries(entries, username):
    posts = []
    for e in entries or []:
        if not e or not e.get("id"):
            continue
        ts = e.get("timestamp")
        thumbs = e.get("thumbnails") or []
        media = []
        if thumbs and thumbs[-1].get("url"):
            media.append({"kind": "thumb", "url": thumbs[-1]["url"]})
        link = e.get("webpage_url") or e.get("url") or "https://www.tiktok.com/@%s/video/%s" % (username, e["id"])
        media.append({"kind": "video_link", "url": None, "link": link, "name": "Видео TikTok",
                      "reason_hint": "Видео TikTok сохранено как ссылка"})
        stats = {k: e[k] for k in ("view_count", "like_count", "comment_count", "repost_count") if e.get(k) is not None}
        posts.append({"id": str(e["id"]), "url": link, "text": e.get("description") or e.get("title") or "",
                      "date": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if ts else None,
                      "edited": False, "stats": stats, "media": media})
    return posts


def fetch_ytdlp(target, cfg, http, known_ids=None):
    try:
        import yt_dlp
    except ImportError:
        raise Unavailable("Библиотека yt-dlp не установлена")
    name = _name(target)
    opts = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True,
            "playlistend": int(cfg.get("max_posts", 15)), "socket_timeout": 25, "retries": 0, "extractor_retries": 0}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info("https://www.tiktok.com/@" + name, download=False)
    except Exception as e:
        raise _map(str(e))
    posts = parse_entries((info or {}).get("entries"), name)
    if not posts:
        raise Unavailable("TikTok вернул пустой список (часто нужны cookies или профиль пуст)")
    account = {"name": info.get("title") or info.get("uploader") or name, "username": name,
               "url": "https://www.tiktok.com/@" + name, "bio": info.get("description") or ""}
    return {"account": account, "posts": posts, "listing_complete": True}


def fetch_oembed(target, cfg, http, known_ids=None):
    urls = cfg.get("video_urls") or []
    if not urls:
        raise Unavailable("oEmbed: не указаны ссылки на видео (video_urls)")
    posts = []
    for u in urls[:20]:
        r = http.get("https://www.tiktok.com/oembed", params={"url": u})
        check_response(r, u)
        j = r.json()
        vid = u.rstrip("/").split("/")[-1]
        posts.append({"id": vid, "url": u, "text": j.get("title", ""), "date": None, "edited": False, "stats": {},
                      "media": [{"kind": "thumb", "url": j.get("thumbnail_url")}] if j.get("thumbnail_url") else []})
    return {"account": {"name": posts and j.get("author_name"), "username": _name(target), "url": "https://www.tiktok.com/@" + _name(target)},
            "posts": posts, "listing_complete": False}


SOURCES = [("yt-dlp (профиль)", fetch_ytdlp), ("oEmbed (по вашим ссылкам)", fetch_oembed)]


def sources_for(cfg):
    return SOURCES
