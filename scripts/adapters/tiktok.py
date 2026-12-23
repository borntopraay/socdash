"""TikTok: адаптер ещё НЕ реализован (запланирован на следующий этап). Заглушка честно сообщает об этом."""
from .base import NotImplementedAdapter

NAME = "tiktok"


def fetch(target, cfg, http, known_ids=None):
    raise NotImplementedAdapter("Адаптер TikTok ещё не реализован")


SOURCES = [("заглушка", fetch)]


def sources_for(cfg):
    return SOURCES
