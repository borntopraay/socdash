"""Сравнение с прошлой версией: новые/изменённые/удалённые публикации и изменения профиля."""
from archive import archive_state

CONFIRM_DELETE_CHECKS = 3  # сколько успешных проверок подряд пост должен отсутствовать


class Ctx:
    def __init__(self, store, settings, now, pid, pname, net):
        self.store, self.settings, self.now = store, settings, now
        self.pid, self.pname, self.net = pid, pname, net
        self.activity, self.history = [], []

    def ev(self, type_, title, post=None, **extra):
        e = {"ts": self.now, "type": type_, "profile_id": self.pid, "profile_name": self.pname,
             "network": self.net, "title": title}
        if post:
            e["post_id"] = post["id"]
            e["url"] = post.get("url")
        e.update(extra)
        self.activity.append(e)

    def hist(self, type_, field, old, new, post_id=None):
        self.history.append({"ts": self.now, "network": self.net, "profile_id": self.pid,
                             "profile_name": self.pname, "post_id": post_id, "type": type_,
                             "field": field, "old": old, "new": new})


def _sig(media):
    return sorted((m.get("sha256") or m.get("url") or m.get("link") or m.get("name") or "") for m in media if not m.get("removed"))


def sync_account(data, acc, ctx, initial):
    old = data.get("account") or {}
    new = {k: acc.get(k) for k in ("name", "username", "bio", "url")}
    av = None
    if acc.get("avatar_url"):
        av = ctx.store.fetch({"kind": "avatar", "url": acc["avatar_url"]}, "%s:avatar" % ctx.net)
    new["avatar"] = av or old.get("avatar")
    new["avatar_history"] = list(old.get("avatar_history", []))
    new["first_seen"] = old.get("first_seen") or ctx.now
    new["last_checked"] = ctx.now
    n = 0
    if old:
        for f, label in (("name", "Имя"), ("username", "Username"), ("bio", "Описание/Bio")):
            if (old.get(f) or "") != (new.get(f) or "") and new.get(f) is not None:
                ctx.hist("profile_" + f, label, old.get(f), new.get(f))
                ctx.ev("profile_changed", "%s изменено" % label)
                n += 1
    old_sha = (old.get("avatar") or {}).get("sha256")
    new_sha = (new.get("avatar") or {}).get("sha256")
    if new_sha and new_sha != old_sha:
        new["avatar_history"].append({"at": ctx.now, "sha256": new_sha, "path": new["avatar"].get("path")})
        if old_sha:
            ctx.hist("profile_avatar", "Аватарка", (old.get("avatar") or {}).get("path"), new["avatar"].get("path"))
            ctx.ev("profile_changed", "Аватарка изменена")
            n += 1
    data["account"] = new
    return n


def sync(data, result, ctx):
    posts = data.setdefault("posts", {})
    initial = not posts
    counts = {"new": 0, "changed": 0, "deleted": 0, "restored": 0, "profile_changes": 0}
    counts["profile_changes"] = sync_account(data, result.get("account") or {}, ctx, initial)
    fetched = {}
    for p in result["posts"]:
        fetched[p["id"]] = p
        for m in p["media"]:
            ctx.store.fetch(m, "%s:%s" % (ctx.net, p["id"]))
        ex = posts.get(p["id"])
        if ex is None:
            posts[p["id"]] = _new_post(p, ctx, initial)
            counts["new"] += 1
            if not initial:
                ctx.ev("new_post", (p["text"] or "(без текста)")[:120], p)
            continue
        if _update(ex, p, ctx, counts):
            pass
    if initial and result["posts"]:
        ctx.ev("imported", "Первичный импорт: %d публикаций" % len(result["posts"]))
    _reconcile(posts, fetched, result, ctx, counts)
    for p in posts.values():
        p["archive"] = archive_state([m for m in p["media"] if not m.get("removed")])
    return counts


def _new_post(p, ctx, initial):
    q = dict(p)
    q.update(status="active" if initial else "new", first_seen=ctx.now, last_seen=ctx.now,
             last_checked=ctx.now, missing_count=0, deleted_at=None,
             versions=[{"at": ctx.now, "text": p["text"], "media": _sig(p["media"])}],
             stats_history=[{"at": ctx.now, "stats": p.get("stats", {})}])
    return q


def _update(ex, p, ctx, counts):
    changed = False
    ex["last_checked"] = ctx.now
    ex["last_seen"] = ctx.now
    ex["missing_count"] = 0
    if ex["status"] in ("deleted", "unavailable", "unconfirmed"):
        was = ex["status"]
        ex["status"] = "modified" if len(ex["versions"]) > 1 else "active"
        if was in ("deleted", "unavailable"):
            ctx.ev("post_restored", "Снова доступна: " + (ex["text"] or "")[:100], ex)
            ctx.hist("post_restored", "Доступность", was, ex["status"], ex["id"])
            counts["restored"] += 1
        ex["deleted_at"] = None
    elif ex["status"] == "new":
        ex["status"] = "active"
    if (p["text"] or "") != (ex["text"] or ""):
        ctx.hist("post_text", "Текст", ex["text"], p["text"], ex["id"])
        ctx.ev("post_changed", "Текст изменён: " + (p["text"] or "")[:100], ex)
        ex["text"] = p["text"]
        ex["status"] = "modified"
        changed = True
    old_media = [m for m in ex["media"] if not m.get("removed")]
    new_urls = {m.get("url") or m.get("link") or m.get("name") for m in p["media"]}
    if _sig(old_media) != _sig(p["media"]):
        added = [m for m in p["media"] if (m.get("sha256") or m.get("url")) not in set(_sig(old_media))]
        removed = [dict(m, removed=True) for m in old_media
                   if (m.get("url") or m.get("link") or m.get("name")) not in new_urls and m.get("archive") == "saved"]
        ctx.hist("post_media", "Вложения", len(old_media), len(p["media"]), ex["id"])
        if added:
            ctx.ev("new_media", "Новые вложения (%d)" % len(added), ex)
        ex["media"] = p["media"] + removed
        ex["status"] = "modified" if ex["status"] != "deleted" else ex["status"]
        changed = True
    else:
        ex["media"] = p["media"] + [m for m in ex["media"] if m.get("removed")]
    if changed:
        ex["versions"].append({"at": ctx.now, "text": ex["text"], "media": _sig(ex["media"])})
        counts["changed"] += 1
    if p.get("stats") and p["stats"] != ex.get("stats"):
        ex["stats"] = p["stats"]
        ex["stats_history"] = (ex.get("stats_history", []) + [{"at": ctx.now, "stats": p["stats"]}])[-40:]
    for k in ("url", "edited", "pinned"):
        if k in p:
            ex[k] = p[k]
    return changed


def _reconcile(posts, fetched, result, ctx, counts):
    """Пост считается удалённым только если он должен был попасть в выборку и
    отсутствовал в нескольких успешных проверках подряд."""
    if not result.get("listing_complete"):
        return
    dates = [p["date"] for p in fetched.values() if p.get("date")]
    if not dates:
        return
    oldest = min(dates)
    need = int(ctx.settings.get("delete_confirm_checks", CONFIRM_DELETE_CHECKS))
    for pid, ex in posts.items():
        if pid in fetched or ex["status"] == "deleted" or not ex.get("date") or ex["date"] < oldest:
            continue
        ex["missing_count"] = ex.get("missing_count", 0) + 1
        ex["last_checked"] = ctx.now
        if ex["missing_count"] >= need:
            ex["status"] = "deleted"
            ex["deleted_at"] = ctx.now
            ctx.ev("post_deleted", "Удалена в оригинале: " + (ex["text"] or "")[:100], ex)
            ctx.hist("post_deleted", "Доступность", "доступна", "удалена в оригинале", pid)
            counts["deleted"] += 1
        elif ex["status"] in ("active", "new", "modified"):
            ex["prev_status"] = ex["status"]
            ex["status"] = "unconfirmed"
