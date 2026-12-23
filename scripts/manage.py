"""Применяет правку из Issue Form («Управление») к data/profiles.json.
Запускается workflow manage.yml, только если автор issue — владелец репозитория."""
import os, re, sys, shutil
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, load, save

LABELS = {"Действие": "action", "ID профиля": "profile_id", "Название профиля": "name", "Соцсеть": "network",
          "Адрес / username / ссылка": "target", "Интервал проверки (часов)": "interval", "Мониторинг включён": "enabled",
          "Тип Telegram": "kind", "Удалить также архив": "wipe"}
NETS = {"Telegram": "telegram", "VK": "vk", "Instagram": "instagram", "TikTok": "tiktok", "Locket": "locket"}


def parse_form(body):
    out, cur = {}, None
    for line in (body or "").replace("\r", "").split("\n"):
        m = re.match(r"^###\s+(.*)$", line)
        if m:
            cur = LABELS.get(m.group(1).strip())
            out[cur] = "" if cur else None
        elif cur:
            out[cur] = (out[cur] + "\n" + line).strip() if out[cur] else line.strip()
    return {k: ("" if v in ("_No response_",) else v) for k, v in out.items() if k}


def apply(form, profiles_path=None, state_path=None):
    pp = profiles_path or DATA / "profiles.json"
    sp = state_path or DATA / "state.json"
    db = load(pp, {"profiles": []})
    ps = db["profiles"]
    act = form.get("action", "")
    pid = form.get("profile_id", "").strip()
    find = lambda: next((p for p in ps if p["id"] == pid), None)
    net = NETS.get(form.get("network", ""), "")
    if act.startswith("Создать профиль"):
        name = form.get("name", "").strip()
        if not name:
            return False, "Не указано название профиля"
        n = 1 + max([int(p["id"][1:]) for p in ps if re.match(r"^p\d+$", p["id"])] + [0])
        ps.append({"id": "p%d" % n, "name": name[:80], "networks": {}})
        msg = "Создан профиль «%s» (ID p%d)" % (name, n)
    elif act.startswith("Переименовать"):
        p = find()
        if not p or not form.get("name", "").strip():
            return False, "Профиль или новое название не найдены"
        p["name"] = form["name"].strip()[:80]
        msg = "Профиль %s переименован в «%s»" % (pid, p["name"])
    elif act.startswith("Удалить профиль"):
        p = find()
        if not p:
            return False, "Профиль не найден"
        ps.remove(p)
        if form.get("wipe", "").startswith("Да"):
            shutil.rmtree(DATA / "profiles" / pid, ignore_errors=True)
        msg = "Профиль «%s» удалён из списка%s" % (p["name"], " вместе с архивом" if form.get("wipe", "").startswith("Да") else " (архив сохранён в репозитории)")
    elif act.startswith("Добавить или изменить соцсеть"):
        p = find()
        if not p or not net or not form.get("target", "").strip():
            return False, "Нужны: ID профиля, соцсеть и адрес"
        try:
            hrs = float(form.get("interval") or 0) or None
        except ValueError:
            return False, "Интервал должен быть числом"
        if hrs is not None and hrs < 1:
            return False, "Интервал не меньше 1 часа"
        cfg = p["networks"].get(net, {})
        cfg.update(target=form["target"].strip(), enabled=not form.get("enabled", "Да").startswith("Нет"))
        if hrs:
            cfg["interval_hours"] = hrs
        if net == "telegram":
            cfg["kind"] = "user" if form.get("kind", "").startswith("Личный") else "channel"
        p["networks"][net] = cfg
        msg = "%s: настройки сохранены для «%s»" % (net, p["name"])
    elif act.startswith("Убрать соцсеть"):
        p = find()
        if not p or net not in p["networks"]:
            return False, "Соцсеть в профиле не найдена"
        del p["networks"][net]
        msg = "%s убрана из «%s» (архив сохранён)" % (net, p["name"])
    elif act.startswith("Я прошёл проверку"):
        st = load(sp, {"tasks": {}})
        e = st["tasks"].get("%s/%s" % (pid, net))
        if not e:
            return False, "Задача не найдена"
        e.update(resume=True, status="confirmed", cooldown_until=None)
        save(sp, st)
        save(pp, db)
        return True, "Подтверждение принято. Запускаю повторную проверку: %s/%s" % (pid, net)
    else:
        return False, "Неизвестное действие"
    save(pp, db)
    return True, msg


if __name__ == "__main__":
    owner = os.environ.get("REPO_OWNER", "")
    author = os.environ.get("ISSUE_AUTHOR", "")
    if not owner or owner.lower() != author.lower():
        print("::warning::Автор не владелец — игнорируем")
        open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a").write("ok=false\nmsg=Игнорировано: управлять может только владелец репозитория\n")
        sys.exit(0)
    form = parse_form(os.environ.get("ISSUE_BODY", ""))
    ok, msg = apply(form)
    print(ok, msg)
    with open(os.environ.get("GITHUB_OUTPUT", os.devnull), "a") as f:
        f.write("ok=%s\nmsg=%s\n" % (str(ok).lower(), msg.replace("\n", " ")))
        f.write("pid=%s\nnet=%s\nresume=%s\n" % (form.get("profile_id", ""), NETS.get(form.get("network", ""), ""),
                                                      str(form.get("action", "").startswith("Я прошёл")).lower()))
