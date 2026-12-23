import sys, tempfile, os
from pathlib import Path
sys.path.insert(0,"scripts")
import manage
from common import load, save
d=Path(tempfile.mkdtemp()); pp=d/"p.json"; sp=d/"s.json"
def form(**k):
    return "\n\n".join("### %s\n\n%s"%(l,k[v]) for l,v in manage.LABELS.items() if v in k)
f=manage.parse_form(form(action="Создать профиль",name="Человек №1")); assert f["name"]=="Человек №1"
assert manage.apply(f,pp,sp)[0]
assert manage.apply(manage.parse_form(form(action="Добавить или изменить соцсеть",profile_id="p1",network="Telegram",target="durov",interval="3",enabled="Да",kind="Канал")),pp,sp)[0]
db=load(pp,{}); assert db["profiles"][0]["networks"]["telegram"]["interval_hours"]==3
assert not manage.apply(manage.parse_form(form(action="Добавить или изменить соцсеть",profile_id="p1",network="VK",target="x",interval="0.1")),pp,sp)[0]
save(sp,{"tasks":{"p1/telegram":{"status":"captcha"}}})
assert manage.apply(manage.parse_form(form(action="Я прошёл проверку (CAPTCHA) — продолжить",profile_id="p1",network="Telegram")),pp,sp)[0]
assert load(sp,{})["tasks"]["p1/telegram"]["resume"]
assert manage.apply(manage.parse_form(form(action="Переименовать профиль",profile_id="p1",name="Новое")),pp,sp)[0]
assert manage.apply(manage.parse_form(form(action="Удалить профиль",profile_id="p1",wipe="Нет, оставить архив")),pp,sp)[0]
assert load(pp,{})["profiles"]==[]
print("manage ok")
