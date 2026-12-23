"""Запасной источник VK: сайты-зеркала/архивы (настраиваются в data/vk_mirrors.json).
Правила:
 1) запрашиваются ТОЛЬКО если профиль сейчас открыт (проверка по публичной странице; сомнение = не открыт);
 2) отсутствие данных на зеркале НИКОГДА не считается удалением;
 3) значения с нескольких зеркал объединяются: берётся самое частое, источники записываются.
Каждое зеркало описывается адресом и CSS-селекторами. По умолчанию все выключены: структуру этих сайтов
нужно проверить на реальной странице, прежде чем включать."""
from collections import Counter
from bs4 import BeautifulSoup
from common import DATA, load
from .base import Unavailable, check_response
from . import vkid


def load_mirrors():
    return [m for m in load(DATA / "vk_mirrors.json", {"mirrors": []}).get("mirrors", []) if m.get("enabled")]


def parse_mirror(html, sel):
    soup = BeautifulSoup(html, "html.parser")
    out = {}
    for field in ("name", "bio"):
        if sel.get(field):
            el = soup.select_one(sel[field])
            if el and el.get_text(strip=True):
                out[field] = el.get_text("\n", strip=True)
    if sel.get("avatar"):
        el = soup.select_one(sel["avatar"])
        if el and (el.get("src") or el.get("content")):
            out["avatar_url"] = el.get("src") or el.get("content")
    return out


def merge(found):
    """found: {имя_зеркала: {поле: значение}} -> (аккаунт, {поле: [источники]})"""
    acc, src = {}, {}
    fields = {f for v in found.values() for f in v}
    for f in fields:
        vals = [(v[f], n) for n, v in found.items() if v.get(f)]
        best = Counter(v for v, _ in vals).most_common(1)[0][0]
        acc[f] = best
        src[f] = [n for v, n in vals if v == best]
    return acc, src


def fetch(target, cfg, http):
    mirrors = load_mirrors()
    if not mirrors:
        raise Unavailable("Зеркала не настроены (data/vk_mirrors.json: нет включённых)")
    name = vkid.clean(target)
    text, closed = vkid.page(http, name)
    ids = vkid.direct(name) or vkid.from_page(text)
    if closed or not ids:
        raise Unavailable("Профиль закрыт, удалён или не определён: зеркала не используются")
    found = {}
    for m in mirrors:
        url = m["url_template"].format(id=ids["id"], nick=name)
        try:
            r = http.get(url)
            check_response(r, url)
            data = parse_mirror(r.text, m.get("selectors", {}))
            if data:
                found[m["name"]] = data
        except Unavailable:
            continue
    if not found:
        raise Unavailable("Ни одно зеркало не вернуло данных")
    acc, src = merge(found)
    acc.setdefault("url", "https://vk.com/" + name)
    acc["username"] = name
    return {"account": acc, "posts": [], "listing_complete": False,
            "source": "Зеркала VK: " + ", ".join(sorted(found)), "field_sources": src}
