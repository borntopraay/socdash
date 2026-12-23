"""Скачивание медиа в репозиторий с дедупликацией по SHA-256 и лимитами размера."""
import hashlib, mimetypes, os
from pathlib import Path
from common import DATA, MEDIA, load, save, now

HARD_LIMIT_MB = 45  # GitHub предупреждает с 50 МБ, блокирует с 100 МБ
EXT = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif",
       "video/mp4": ".mp4", "video/webm": ".webm", "application/pdf": ".pdf"}


def dir_size(p):
    p = Path(p)
    if not p.exists():
        return 0
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


class MediaStore:
    def __init__(self, settings, http, media_dir=None, index_path=None):
        self.cfg = settings
        self.http = http
        self.media_dir = Path(media_dir or MEDIA)
        self.index_path = Path(index_path or DATA / "media_index.json")
        idx = load(self.index_path, {"files": {}, "urls": {}})
        self.files, self.urls = idx["files"], idx["urls"]
        self.used = dir_size(self.media_dir)
        self.limit = int(settings.get("repo_limit_mb", 900)) * 1024 * 1024
        self.stats = {"saved": 0, "dedup": 0, "failed": 0, "skipped": 0}

    def flush(self):
        save(self.index_path, {"files": self.files, "urls": self.urls})

    def _limit_for(self, kind):
        mb = self.cfg.get("max_video_mb", 5) if kind in ("video", "gif") else self.cfg.get("max_file_mb", 5)
        return min(float(mb), HARD_LIMIT_MB) * 1024 * 1024

    def fetch(self, m, post_ref):
        """m — запись о медиа. Возвращает её же, дополненную полями архива."""
        m["post_ref"] = post_ref
        kind, url = m.get("kind"), m.get("url")
        if m.get("archive") == "saved":
            return m
        if not url:
            m.update(archive="link_only", reason=m.get("reason_hint") or "Нет прямой ссылки на файл")
            self.stats["skipped"] += 1
            return m
        if url in self.urls and self.urls[url] in self.files:
            self._fill(m, self.urls[url], dedup=True)
            self.stats["dedup"] += 1
            return m
        if self.used >= self.limit:
            m.update(archive="skipped", reason="Хранилище заполнено (лимит %s МБ)" % self.cfg.get("repo_limit_mb", 900))
            self.stats["skipped"] += 1
            return m
        limit = self._limit_for(kind)
        hint = m.get("size_hint")
        if hint and hint > limit:
            m.update(archive="skipped", reason="Файл больше лимита (%.1f МБ)" % (hint / 1048576))
            self.stats["skipped"] += 1
            return m
        try:
            r = self.http.get(url, stream=True)
            if r.status_code != 200:
                raise RuntimeError("HTTP %s" % r.status_code)
            cl = r.headers.get("Content-Length")
            if cl and int(cl) > limit:
                r.close()
                m.update(archive="skipped", reason="Файл больше лимита (%.1f МБ)" % (int(cl) / 1048576))
                self.stats["skipped"] += 1
                return m
            h, buf, size = hashlib.sha256(), bytearray(), 0
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > limit:
                    r.close()
                    m.update(archive="skipped", reason="Файл больше лимита")
                    self.stats["skipped"] += 1
                    return m
                h.update(chunk)
                buf += chunk
            sha = h.hexdigest()
            ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip()
            ext = EXT.get(ctype) or Path(url.split("?")[0]).suffix[:6] or mimetypes.guess_extension(ctype or "") or ".bin"
            if sha in self.files:
                self.stats["dedup"] += 1
            else:
                rel = "media/%s/%s%s" % (sha[:2], sha, ext)
                path = self.media_dir.parent / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(bytes(buf))
                self.files[sha] = {"path": rel, "size": size, "type": ctype, "downloaded_at": now()}
                self.used += size
                self.stats["saved"] += 1
            self.urls[url] = sha
            self._fill(m, sha)
        except Exception as e:  # сеть/сервер: фиксируем причину, ссылку сохраняем
            m.update(archive="failed", reason="Не скачано: %s" % str(e)[:150])
            self.stats["failed"] += 1
        return m

    def _fill(self, m, sha, dedup=False):
        f = self.files[sha]
        m.update(archive="saved", sha256=sha, path=f["path"], size=f["size"], type=f["type"],
                 downloaded_at=f["downloaded_at"], dedup=dedup)
        m.pop("reason", None)


def archive_state(media):
    real = [m for m in media if m.get("kind") not in ("thumb",) or True]
    if not real:
        return "none"
    saved = sum(1 for m in real if m.get("archive") == "saved")
    if saved == len(real):
        return "full"
    return "partial" if saved else "none"
