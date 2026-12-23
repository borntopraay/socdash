"""Instagram: открытые профили, без входа.
Источник 1: библиотека instaloader (MIT). Источник 2: публичный предпросмотр страницы (только профиль).
Известные ограничения: частые ответы 429/401, особенно с IP дата-центров GitHub; Stories, Highlights,
комментарии и списки подписчиков требуют входа — НЕ реализованы. Закрытые профили не читаются."""
import re, time
from .base import Blocked, Unavailable, check_response, og_meta

NAME = "instagram"


def _name(target):
    t = (target or "").strip()
    t = re.sub(r"^https?://(www\.)?instagram\.com/", "", t, flags=re.I)
    return t.split("?")[0].strip("/").lstrip("@").split("/")[0]


def _iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _map_conn(ex, e):
    m = str(e).lower()
    if any(x in m for x in ("429", "too many", "please wait", "rate")):
        return Blocked("rate_limit", "Instagram ограничил частоту запросов (429)")
    if any(x in m for x in ("401", "login", "403", "forbidden", "checkpoint")):
        return Blocked("auth", "Instagram требует вход для этого запроса")
    return Unavailable("Instagram: " + str(e)[:120])


def fetch_instaloader(target, cfg, http, known_ids=None):
    try:
        import instaloader
    except ImportError:
        raise Unavailable("Библиотека instaloader не установлена")
    ex = instaloader.exceptions
    name = _name(target)
    L = instaloader.Instaloader(quiet=True, download_pictures=False, download_videos=False,
                                download_video_thumbnails=False, download_geotags=False, download_comments=False,
                                save_metadata=False, compress_json=False, max_connection_attempts=1, request_timeout=25)
    try:
        prof = instaloader.Profile.from_username(L.context, name)
    except ex.ProfileNotExistsException:
        raise Unavailable("Профиль не найден")
    except ex.LoginRequiredException:
        raise Blocked("auth", "Instagram требует вход")
    except ex.ConnectionException as e:
        raise _map_conn(ex, e)
    account = {"name": prof.full_name, "username": prof.username, "bio": prof.biography,
               "avatar_url": prof.profile_pic_url, "url": "https://www.instagram.com/%s/" % prof.username}
    if prof.is_private:
        raise Blocked("forbidden", "Профиль закрыт — данные недоступны")
    posts, warning, known_streak = [], None, 0
    limit = int(cfg.get("max_posts", 12))
    try:
        for post in prof.get_posts():
            if len(posts) >= limit:
                break
            media = []
            try:
                nodes = list(post.get_sidecar_nodes()) if post.typename == "GraphSidecar" else []
            except Exception:
                nodes = []
            if nodes:
                for n in nodes:
                    media.append({"kind": "photo", "url": n.display_url})
                    if n.is_video and n.video_url:
                        media.append({"kind": "video", "url": n.video_url})
            else:
                media.append({"kind": "photo", "url": post.url})
                if post.is_video and post.video_url:
                    media.append({"kind": "video", "url": post.video_url})
            posts.append({"id": post.shortcode, "url": "https://www.instagram.com/p/%s/" % post.shortcode,
                          "text": post.caption or "", "date": _iso(post.date_utc), "edited": False,
                          "stats": {"likes": post.likes, "comments": post.comments}, "media": media,
                          "pinned": bool(getattr(post, "is_pinned", False))})
            known_streak = known_streak + 1 if post.shortcode in (known_ids or ()) else 0
            if known_streak >= 3:
                break
            time.sleep(float(cfg.get("post_delay", 2)))
    except (ex.ConnectionException, ex.QueryReturnedNotFoundException, ex.LoginRequiredException) as e:
        if not posts:
            raise _map_conn(ex, e)
        warning = "Проверка прервана платформой после %d постов: %s" % (len(posts), str(e)[:80])
    return {"account": account, "posts": posts, "listing_complete": bool(posts) and warning is None, "warning": warning}


def fetch_preview(target, cfg, http, known_ids=None):
    name = _name(target)
    url = "https://www.instagram.com/%s/" % name
    r = http.get(url)
    check_response(r, url)
    if "accounts/login" in (getattr(r, "url", "") or ""):
        raise Blocked("auth", "Instagram перенаправил на страницу входа")
    og = og_meta(r.text)
    if not og.get("og:title"):
        raise Unavailable("Публичный предпросмотр недоступен")
    t = og["og:title"]
    nm = re.match(r"^(.*?)\s*\(@", t)
    return {"account": {"name": (nm.group(1) if nm else t).strip(), "username": name, "bio": og.get("og:description", ""),
                        "avatar_url": og.get("og:image"), "url": url}, "posts": [], "listing_complete": False}


SOURCES = [("Instaloader (без входа)", fetch_instaloader), ("Публичный предпросмотр страницы", fetch_preview)]


def sources_for(cfg):
    return SOURCES
