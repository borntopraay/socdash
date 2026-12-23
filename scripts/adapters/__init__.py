import importlib
from .base import Blocked, Unavailable, NotImplementedAdapter

NETWORKS = ["telegram", "vk", "instagram", "tiktok", "locket"]


def run(network, target, cfg, http, known_ids=None):
    """Пробует источники по очереди. Блокировка платформы (CAPTCHA/429/403) —
    сразу останавливает цепочку, чтобы не рисковать блокировкой. Возвращает результат + имя источника."""
    mod = importlib.import_module("adapters." + network)
    errors = []
    for name, fn in mod.sources_for(cfg):
        try:
            res = fn(target, cfg, http, known_ids)
            res["source"] = name
            return res
        except (Blocked, NotImplementedAdapter):
            raise
        except Unavailable as e:
            errors.append("%s: %s" % (name, e))
    raise Unavailable("; ".join(errors) or "нет источников")
