"""Locket: только публичная страница locket.cam/<username> (если она отдаёт данные без входа).
Locket по описанию разработчика показывает фото только друзьям, публичной ленты нет — фото, сообщения
и чужие данные НЕ запрашиваются. Неофициальные API (вход в аккаунт) намеренно не используются."""
import re
from .base import Unavailable, check_response, og_meta

NAME = "locket"


def _id(target):
    t = (target or "").strip()
    t = re.sub(r"^https?://(www\.)?locket\.(cam|camera)/", "", t, flags=re.I)
    return t.split("?")[0].strip("/").lstrip("@")


def fetch_public_page(target, cfg, http, known_ids=None):
    ident = _id(target)
    if not ident:
        raise Unavailable("Не указан адрес locket.cam/…")
    url = "https://locket.cam/" + ident
    r = http.get(url)
    check_response(r, url)
    og = og_meta(r.text)
    if not og.get("og:title") and not og.get("og:image"):
        raise Unavailable("На публичной странице нет данных для чтения (возможно, она строится скриптом)")
    return {"account": {"name": og.get("og:title") or og.get("title"), "username": ident, "bio": og.get("og:description", ""),
                        "avatar_url": og.get("og:image"), "url": url}, "posts": [], "listing_complete": False}


SOURCES = [("Публичная страница locket.cam", fetch_public_page)]


def sources_for(cfg):
    return SOURCES
