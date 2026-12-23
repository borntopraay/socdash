"""Instagram: адаптер ещё НЕ реализован (запланирован на следующий этап). Заглушка честно сообщает об этом."""
from .base import NotImplementedAdapter

NAME = "instagram"


def fetch(target, cfg, http, known_ids=None):
    raise NotImplementedAdapter("Адаптер Instagram ещё не реализован")


SOURCES = [("заглушка", fetch)]


def sources_for(cfg):
    return SOURCES
