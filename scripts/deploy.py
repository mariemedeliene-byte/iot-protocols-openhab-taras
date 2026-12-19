"""Розгортання стенда: копіює openhab_config/conf і mosquitto/* у каталог стенда,
підставляє паролі з локального файлу секретів (у репозиторії їх немає).

Використання: python scripts/deploy.py [каталог_стенда]   (за замовчуванням D:/tools/oh_pr3)
Секрети: <стенд>/secrets.json, створюється при першому запуску випадковими значеннями.
"""
import json
import os
import secrets
import shutil
import subprocess
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAND = sys.argv[1] if len(sys.argv) > 1 else "D:/tools/oh_pr3"
MOSQ_EXE = os.environ.get("MOSQUITTO_DIR", "D:/tools/mosquitto")
USERS = {"oh_pr3": "MQTT_PW_MONITOR", "station": "MQTT_PW_STATION", "tester": "MQTT_PW_TESTER"}


def load_secrets():
    path = os.path.join(STAND, "secrets.json")
    data = json.load(open(path)) if os.path.exists(path) else {}
    for key in list(USERS.values()) + ["OH_PW", "HTTP_API_KEY"]:
        data.setdefault(key, secrets.token_urlsafe(14))
    json.dump(data, open(path, "w"))
    return data


def main():
    sec = load_secrets()
    conf_dst = os.path.join(STAND, "conf")
    src = os.path.join(REPO, "openhab_config", "conf")
    for root, _, files in os.walk(src):
        rel = os.path.relpath(root, src)
        os.makedirs(os.path.join(conf_dst, rel), exist_ok=True)
        for name in files:
            text = open(os.path.join(root, name), encoding="utf-8").read()
            for key, val in sec.items():
                text = text.replace("@@%s@@" % key, val)
            with open(os.path.join(conf_dst, rel, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
    mosq = os.path.join(STAND, "mosq")
    os.makedirs(os.path.join(mosq, "data"), exist_ok=True)
    for name in ("mosquitto.conf", "acl"):
        text = open(os.path.join(REPO, "mosquitto", name), encoding="utf-8").read().replace("@@STAND@@", STAND.replace("\\", "/"))
        open(os.path.join(mosq, name), "w", encoding="utf-8", newline="\n").write(text)
    passwd = os.path.join(mosq, "passwd")
    if os.path.exists(passwd):
        os.remove(passwd)
    open(passwd, "w").close()
    for user, key in USERS.items():
        subprocess.run([os.path.join(MOSQ_EXE, "mosquitto_passwd.exe"), "-b", passwd, user, sec[key]], check=True)
    print("deploy ok:", STAND)


if __name__ == "__main__":
    main()
