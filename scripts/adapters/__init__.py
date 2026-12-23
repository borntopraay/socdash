import importlib
from .base import Blocked, Unavailable, NotImplementedAdapter

NETWORKS = ["telegram", "vk", "instagram", "tiktok", "locket"]


def run(network, target, cfg, http, known_ids=None):
    """Пробует источники по очереди.
    - Блокировка платформы (CAPTCHA/429/403) сразу останавливает цепочку (не рискуем блокировкой),
      КРОМЕ адаптеров с FALLBACK_ON_BLOCK (VK: нет ключа API -> можно попробовать запасной источник).
    - Unavailable: пробуем следующий источник."""
    mod = importlib.import_module("adapters." + network)
    soft = getattr(mod, "FALLBACK_ON_BLOCK", False)
    errors, first_block = [], None
    for name, fn in mod.sources_for(cfg):
        try:
            res = fn(target, cfg, http, known_ids)
            res["source"] = res.get("source") or name
            return res
        except NotImplementedAdapter:
            raise
        except Blocked as b:
            if not soft or b.kind not in ("auth", "rate_limit"):
                raise
            first_block = first_block or b
            errors.append("%s: %s" % (name, b.message))
        except Unavailable as e:
            errors.append("%s: %s" % (name, e))
    if first_block:
        raise first_block
    raise Unavailable("; ".join(errors) or "нет источников")
