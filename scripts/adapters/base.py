class Blocked(Exception):
    """Платформа просит человека или отказала. Повторять запросы нельзя.
    kind: captcha | rate_limit | auth | forbidden"""

    def __init__(self, kind, message="", action_url=""):
        super().__init__(message or kind)
        self.kind = kind
        self.message = message or kind
        self.action_url = action_url


class Unavailable(Exception):
    """Источник не сработал (структура изменилась, нет данных). Можно пробовать запасной."""


class NotImplementedAdapter(Exception):
    pass


def check_response(r, url=""):
    if r.status_code == 429:
        raise Blocked("rate_limit", "Платформа ограничила частоту запросов (429)", url)
    if r.status_code in (401,):
        raise Blocked("auth", "Нужна авторизация (401)", url)
    if r.status_code == 403:
        raise Blocked("forbidden", "Доступ запрещён платформой (403)", url)
    head = (r.text or "")[:6000].lower()
    if r.status_code in (200, 202, 302, 503) and ("captcha" in head or "are you a robot" in head or "verify you are human" in head):
        raise Blocked("captcha", "Платформа показала проверку (CAPTCHA)", url)
    if r.status_code >= 500:
        raise Unavailable("Ошибка сервера %s" % r.status_code)
    if r.status_code == 404:
        raise Unavailable("Страница не найдена (404)")
    return r


def og_meta(html):
    """Открытые метатеги страницы (og:title, og:image, og:description) — то, что платформа сама отдаёт для превью."""
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html or "", "html.parser")
    out = {}
    for m in soup.find_all("meta"):
        k = m.get("property") or m.get("name")
        if k and m.get("content") and k.startswith(("og:", "twitter:")):
            out.setdefault(k, m["content"].strip())
    if soup.title and soup.title.string:
        out.setdefault("title", soup.title.string.strip())
    return out
