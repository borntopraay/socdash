"""Telegram: публичный веб-просмотр t.me/s/<канал> (без аккаунта).
Даёт: текст, дату, просмотры, реакции, число ответов, фото, видео-ссылки, документы.
НЕ даёт: полные комментарии (нужна группа обсуждений + ваш вход — этап 2)."""
import re
from urllib.parse import urljoin
from bs4 import BeautifulSoup
from .base import check_response, Unavailable

NAME = "telegram"


def _num(s):
    if not s:
        return None
    s = s.strip().replace(" ", "").replace("\u202f", "").upper()
    m = re.match(r"^([\d.,]+)([KMКМ]?)$", s)
    if not m:
        return None
    v = float(m.group(1).replace(",", "."))
    mult = {"K": 1e3, "К": 1e3, "M": 1e6, "М": 1e6}.get(m.group(2), 1)
    return int(round(v * mult))


def _bg(style):
    m = re.search(r"url\(['\"]?(.*?)['\"]?\)", style or "")
    return m.group(1) if m else None


def parse_page(html, base="https://t.me/"):
    soup = BeautifulSoup(html, "html.parser")
    acc = {}
    t = soup.select_one(".tgme_channel_info_header_title")
    if t:
        acc["name"] = t.get_text(" ", strip=True)
    u = soup.select_one(".tgme_channel_info_header_username")
    if u:
        acc["username"] = u.get_text(strip=True).lstrip("@")
    d = soup.select_one(".tgme_channel_info_description")
    if d:
        acc["bio"] = d.get_text("\n", strip=True)
    img = soup.select_one(".tgme_page_photo_image img, .tgme_channel_info_header img")
    if img and img.get("src"):
        acc["avatar_url"] = img["src"]
    posts = []
    for m in soup.select(".tgme_widget_message[data-post]"):
        ch, _, pid = m["data-post"].partition("/")
        text_el = m.select_one(".tgme_widget_message_text")
        text = text_el.get_text("\n", strip=True) if text_el else ""
        date_a = m.select_one("a.tgme_widget_message_date")
        time_el = m.select_one("a.tgme_widget_message_date time")
        date = time_el.get("datetime") if time_el else None
        url = urljoin(base, date_a["href"]) if date_a and date_a.get("href") else "https://t.me/" + m["data-post"]
        meta = m.select_one(".tgme_widget_message_meta")
        edited = bool(meta and "edited" in meta.get_text(" ").lower())
        stats = {}
        v = _num(m.select_one(".tgme_widget_message_views").get_text()) if m.select_one(".tgme_widget_message_views") else None
        if v is not None:
            stats["views"] = v
        reactions = {}
        for r in m.select(".tgme_widget_message_reactions .tgme_reaction"):
            raw = r.get_text(" ", strip=True)
            mm = re.match(r"^(.*?)\s*([\d.,KMКМ]+)$", raw)
            if mm:
                reactions[mm.group(1).strip() or "custom"] = _num(mm.group(2)) or 0
        if reactions:
            stats["reactions"] = reactions
        rep = m.select_one(".tgme_widget_message_replies, a.tgme_widget_message_replies")
        if rep:
            n = _num(re.sub(r"[^\d.,KMКМ]", "", rep.get_text(" ")))
            if n is not None:
                stats["replies"] = n
        media = []
        for a in m.select("a.tgme_widget_message_photo_wrap"):
            src = _bg(a.get("style"))
            if src:
                media.append({"kind": "photo", "url": src})
        for vd in m.select("video"):
            if vd.get("src"):
                media.append({"kind": "video", "url": vd["src"]})
        for th in m.select(".tgme_widget_message_video_thumb"):
            src = _bg(th.get("style"))
            if src:
                media.append({"kind": "thumb", "url": src})
        for dc in m.select(".tgme_widget_message_document_wrap"):
            title = dc.select_one(".tgme_widget_message_document_title")
            media.append({"kind": "document", "url": None, "name": title.get_text(strip=True) if title else "document",
                          "reason_hint": "Документы в веб-просмотре Telegram не имеют прямой ссылки"})
        for rv in m.select(".tgme_widget_message_roundvideo_player video"):
            if rv.get("src"):
                media.append({"kind": "video", "url": rv["src"]})
        posts.append({"id": pid, "url": url, "text": text, "date": date, "edited": edited,
                      "stats": stats, "media": media, "_n": int(pid) if pid.isdigit() else 0, "channel": ch})
    return acc, posts


def fetch(target, cfg, http, known_ids=None):
    known_ids = known_ids or set()
    target = target.strip().lstrip("@").replace("https://t.me/s/", "").replace("https://t.me/", "").strip("/")
    max_pages = int(cfg.get("max_pages", 3))
    url = "https://t.me/s/" + target
    account, all_posts, complete = {}, [], True
    before = None
    for page in range(max_pages):
        r = http.get(url, params={"before": before} if before else None)
        check_response(r, url)
        if "tgme_channel_info" not in r.text and "tgme_widget_message" not in r.text:
            if page == 0:
                raise Unavailable("Нет публичного веб-просмотра (канал закрыт, не существует или это не канал)")
            complete = False
            break
        acc, posts = parse_page(r.text)
        if page == 0:
            account = acc
            account["url"] = "https://t.me/" + target
            if not account.get("username"):
                account["username"] = target
        if not posts:
            break
        all_posts.extend(posts)
        ids = [p["_n"] for p in posts if p["_n"]]
        if not ids:
            break
        before = min(ids)
        if all(p["id"] in known_ids for p in posts) or before <= 1:
            break
    seen, uniq = set(), []
    for p in all_posts:
        if p["id"] not in seen:
            seen.add(p["id"])
            p.pop("_n", None)
            uniq.append(p)
    return {"account": account, "posts": uniq, "listing_complete": complete and bool(uniq)}


def fetch_user(target, cfg, http, known_ids=None):
    target = target.strip().lstrip("@")
    url = "https://t.me/" + target
    r = http.get(url)
    check_response(r, url)
    soup = BeautifulSoup(r.text, "html.parser")
    title = soup.select_one(".tgme_page_title")
    if not title:
        raise Unavailable("Профиль не найден")
    desc = soup.select_one(".tgme_page_description")
    img = soup.select_one(".tgme_page_photo_image")
    acc = {"name": title.get_text(" ", strip=True), "username": target, "url": url,
           "bio": desc.get_text("\n", strip=True) if desc else ""}
    if img and img.get("src"):
        acc["avatar_url"] = img["src"]
    return {"account": acc, "posts": [], "listing_complete": False}


SOURCES = [("t.me/s (веб-просмотр канала)", fetch)]
USER_SOURCES = [("t.me/<username> (страница профиля)", fetch_user)]


def sources_for(cfg):
    return USER_SOURCES if cfg.get("kind") == "user" else SOURCES
