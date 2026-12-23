"""Определение числового ID VK по ссылке или нику."""
import os, re
from .base import Unavailable, check_response

CLOSED_MARKERS = ("закрытый профиль", "private profile", "страница удалена", "страница заблокирована",
                  "page deleted", "page blocked", "profile is private")


def clean(target):
    t = (target or "").strip().lstrip("@")
    t = re.sub(r"^https?://", "", t, flags=re.I)
    t = re.sub(r"^(m\.)?(vk\.com|vk\.ru)/", "", t, flags=re.I)
    return t.split("?")[0].split("#")[0].strip("/").lstrip("@")


def direct(name):
    m = re.fullmatch(r"id(\d+)", name)
    if m:
        return {"type": "user", "id": int(m.group(1)), "via": "из ссылки"}
    m = re.fullmatch(r"(?:club|public|event)(\d+)", name)
    if m:
        return {"type": "group", "id": int(m.group(1)), "via": "из ссылки"}
    return None


def page(http, name):
    """Публичная страница профиля: (текст, закрыт_ли). Эвристика, структура VK может меняться."""
    r = http.get("https://vk.com/" + name)
    check_response(r, "https://vk.com/" + name)
    text = r.text or ""
    closed = any(m in text.lower() for m in CLOSED_MARKERS)
    return text, closed


def from_page(text):
    for rx in (r'"(?:ownerId|owner_id|oid)"\s*:\s*"?(-?\d+)', r"/wall(-?\d+)_\d+", r"vk\.(?:com|ru)/id(\d+)"):
        m = re.search(rx, text)
        if m:
            n = int(m.group(1))
            return {"type": "group" if n < 0 else "user", "id": abs(n), "via": "публичная страница (эвристика)"}
    return None


def resolve(target, http, api=None):
    """api — функция(метод, **параметры) для официального API (если есть ключ)."""
    name = clean(target)
    if not name:
        raise Unavailable("Пустой адрес VK")
    d = direct(name)
    if d:
        return d
    if api and os.environ.get("VK_SERVICE_KEY", "").strip():
        res = api("utils.resolveScreenName", screen_name=name)
        if res and res.get("object_id"):
            return {"type": "group" if res["type"] in ("group", "page", "event") else "user", "id": res["object_id"], "via": "API VK"}
        raise Unavailable("VK: адрес не найден")
    text, closed = page(http, name)
    found = from_page(text)
    if not found:
        raise Unavailable("Не удалось определить числовой ID (нужен ключ VK_SERVICE_KEY)")
    return found
