"""Главный запуск мониторинга. Каждая пара (профиль, сеть) изолирована: ошибка одной не останавливает остальные."""
import os, sys, time, traceback
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, ROOT, MEDIA, Http, load, save, now, parse_ts
import adapters
from adapters.base import Blocked, Unavailable, NotImplementedAdapter
from archive import MediaStore, dir_size
from history import Ctx, sync

DEFAULT_SETTINGS = {"max_file_mb": 5, "max_video_mb": 5, "repo_limit_mb": 900, "warn_percent": [70, 90],
                    "delete_confirm_checks": 3, "request_delay_sec": 3,
                    "default_interval_hours": {"telegram": 3, "vk": 6, "instagram": 24, "tiktok": 12, "locket": 24}}
ACT_CAP, HIST_CAP = 3000, 20000


def is_due(entry, cfg, settings, force):
    if not cfg.get("enabled", True):
        return False, "выключено"
    t = parse_ts(entry.get("cooldown_until"))
    if t and t > parse_ts(now()) and not entry.get("resume"):
        return False, "пауза до " + entry["cooldown_until"]
    if force or entry.get("resume"):
        return True, ""
    hrs = cfg.get("interval_hours") or settings["default_interval_hours"].get(cfg.get("network"), 12)
    last = parse_ts(entry.get("last_attempt"))
    if last and parse_ts(now()) - last < timedelta(hours=hrs * 0.9):
        return False, "ещё не время"
    return True, ""


def storage_stats(settings, extra):
    media, data = dir_size(MEDIA), dir_size(DATA)
    total = media + data
    limit = int(settings["repo_limit_mb"]) * 1048576
    pct = round(total * 100 / limit, 1) if limit else 0
    w1, w2 = settings["warn_percent"]
    level = "critical" if pct >= w2 else "warn" if pct >= w1 else "ok"
    s = {"updated": now(), "media_bytes": media, "data_bytes": data, "total_bytes": total,
         "limit_bytes": limit, "percent": pct, "level": level}
    s.update(extra)
    return s


def run_one(pid, pname, net, cfg, settings, http, state, store, ctx_out):
    key = "%s/%s" % (pid, net)
    entry = state["tasks"].setdefault(key, {})
    entry.update(status="running", last_attempt=now(), profile_id=pid, network=net)
    path = DATA / "profiles" / pid / (net + ".json")
    data = load(path, {"account": {}, "posts": {}})
    ctx = Ctx(store, settings, now(), pid, pname, net)
    target = cfg.get("target", "")
    try:
        res = adapters.run(net, target, dict(cfg, network=net), http, set(data["posts"].keys()))
        counts = sync(data, res, ctx)
        save(path, data)
        tot = entry.setdefault("totals", {"new": 0, "changed": 0, "deleted": 0})
        for k in tot:
            tot[k] += counts[k]
        entry.update(status="resumed" if entry.get("resume") else "done", last_success=now(), last_counts=counts,
                     source=res.get("source"), last_error=res.get("warning"), action_url=None, cooldown_until=None,
                     posts_total=len(data["posts"]), resume=False)
    except Blocked as b:
        status = {"captcha": "captcha", "auth": "awaiting_auth", "rate_limit": "platform_limited", "forbidden": "platform_limited"}[b.kind]
        hrs = max(12, 2 * (cfg.get("interval_hours") or 12))
        entry.update(status=status, last_error=b.message, block_kind=b.kind, resume=False,
                     action_url=b.action_url or (cfg.get("target") and "https://" + {"telegram": "t.me/", "vk": "vk.com/", "instagram": "instagram.com/", "tiktok": "tiktok.com/@", "locket": "locket.cam/"}[net] + cfg["target"].lstrip("@")),
                     cooldown_until=(parse_ts(now()) + timedelta(hours=hrs)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        ctx.ev("check_error", "%s: %s" % (net, b.message))
    except NotImplementedAdapter as e:
        entry.update(status="not_implemented", last_error=str(e), resume=False)
    except Unavailable as e:
        entry.update(status="error", last_error=str(e)[:300], resume=False)
        ctx.ev("check_error", "%s: %s" % (net, str(e)[:150]))
    except Exception as e:
        traceback.print_exc()
        entry.update(status="error", last_error=("%s: %s" % (type(e).__name__, e))[:300], resume=False)
        ctx.ev("check_error", "%s: внутренняя ошибка" % net)
    ctx_out["activity"] += ctx.activity
    ctx_out["history"] += ctx.history
    return entry["status"]


def main():
    settings = dict(DEFAULT_SETTINGS, **load(DATA / "settings.json", {}))
    profiles = load(DATA / "profiles.json", {"profiles": []})["profiles"]
    state = load(DATA / "state.json", {"tasks": {}})
    state["repo"] = os.environ.get("GITHUB_REPOSITORY", state.get("repo", ""))
    force = os.environ.get("FORCE", "") == "1"
    only_p, only_n = os.environ.get("ONLY_PROFILE", ""), os.environ.get("ONLY_NETWORK", "")
    live = {"%s/%s" % (p["id"], n) for p in profiles for n in p.get("networks", {})}
    state["tasks"] = {k: v for k, v in state["tasks"].items() if k in live}
    http = Http(delay=float(settings["request_delay_sec"]))
    store = MediaStore(settings, http)
    out = {"activity": [], "history": []}
    ran = 0
    for p in profiles:
        if only_p and p["id"] != only_p:
            continue
        for net, cfg in p.get("networks", {}).items():
            if only_n and net != only_n:
                continue
            entry = state["tasks"].setdefault("%s/%s" % (p["id"], net), {})
            ok, why = is_due(entry, dict(cfg, network=net), settings, force or bool(only_p))
            if not ok:
                continue
            ran += 1
            print("Проверка", p["id"], net, "->", end=" ")
            print(run_one(p["id"], p["name"], net, cfg, settings, http, state, store, out))
            store.flush()
    act = (load(DATA / "activity.json", []) + out["activity"])[-ACT_CAP:]
    his = (load(DATA / "history.json", []) + out["history"])[-HIST_CAP:]
    save(DATA / "activity.json", act)
    save(DATA / "history.json", his)
    store.flush()
    state["last_run"] = now()
    state["last_run_checked"] = ran
    save(DATA / "state.json", state)
    save(DATA / "stats.json", storage_stats(settings, {"media_files": len(store.files), "run_media": store.stats}))
    print("Готово. Проверено задач:", ran)


if __name__ == "__main__":
    main()
