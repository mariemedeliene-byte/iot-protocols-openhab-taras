"""Допоміжні функції тестів: доступ до openHAB REST (токен) і MQTT (користувач tester).
Облікові дані читаються з локального secrets.json стенда і ніколи не виводяться."""
import json
import os
import threading
import time

import paho.mqtt.client as mqtt
import requests

STAND = os.environ.get("PR3_STAND", "D:/tools/oh_pr3")
OH = os.environ.get("PR3_OH", "http://127.0.0.1:8081")
_SP = os.environ.get("PR3_SECRETS", os.path.join(STAND, "secrets.json"))
SEC = json.load(open(_SP)) if os.path.exists(_SP) else {}
for _k in ("MQTT_PW_MONITOR", "MQTT_PW_STATION", "MQTT_PW_TESTER", "OH_PW", "OH_TOKEN", "HTTP_API_KEY"):
    if os.environ.get(_k):
        SEC[_k] = os.environ[_k]  # змінна середовища має пріоритет над файлом
HDR = {"Authorization": "Bearer " + SEC["OH_TOKEN"]}
LOG = os.path.join(STAND, "userdata/logs/openhab.log")


def item(name):
    r = requests.get("%s/rest/items/%s/state" % (OH, name), headers=HDR, timeout=5)
    r.encoding = "utf-8"
    return r.text.strip()


def num(name):
    """Числове значення стану Item (без одиниці)."""
    return float(item(name).split()[0])


def command(name, value):
    r = requests.post("%s/rest/items/%s" % (OH, name), headers={**HDR, "Content-Type": "text/plain"}, data=value, timeout=5)
    return r.status_code


def thing_status(uid):
    r = requests.get("%s/rest/things/%s" % (OH, uid), headers=HDR, timeout=5)
    return r.json()["statusInfo"]["status"]


def set_state(name, value):
    r = requests.put("%s/rest/items/%s/state" % (OH, name), headers={**HDR, "Content-Type": "text/plain"}, data=value, timeout=5)
    return r.status_code


def thing_enable(uid, flag):
    r = requests.put("%s/rest/things/%s/enable" % (OH, uid), headers={**HDR, "Content-Type": "text/plain"}, data="true" if flag else "false", timeout=5)
    return r.status_code


def thing_config(uid):
    r = requests.get("%s/rest/things/%s" % (OH, uid), headers=HDR, timeout=5)
    return r.json()["configuration"]


def wait_for(fn, timeout, step=1.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return None


class Collector:
    """Підписка на шаблон топіків із фіксацією часу, QoS і retain-прапора."""

    def __init__(self, pattern, user="tester", qos=1, will=None, client_id=None):
        self.msgs = []
        self.lock = threading.Lock()
        self.c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id or "pr3-test-%d" % (time.time() * 1000 % 1e9))
        self.c.username_pw_set(user, SEC["MQTT_PW_TESTER"])
        if will:
            self.c.will_set(*will[:2], qos=will[2], retain=will[3])
        self.c.on_message = self._on
        self.c.connect("127.0.0.1", 1883, keepalive=30)
        self.c.subscribe(pattern, qos=qos)
        self.c.loop_start()

    def _on(self, cl, ud, m):
        with self.lock:
            self.msgs.append((time.time(), m.topic, m.payload.decode("utf-8", "replace"), m.qos, m.retain))

    def get(self, topic=None):
        with self.lock:
            return [m for m in self.msgs if topic is None or m[1] == topic]

    def stop(self):
        self.c.loop_stop()
        self.c.disconnect()

    def kill(self):
        """Обрив TCP без DISCONNECT: брокер має опублікувати Last Will."""
        self.c.loop_stop()
        self.c._sock.close()


def publish(topic, payload, qos=1, retain=False, user="tester", password=None):
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pr3-pub-%d" % (time.time() * 1000 % 1e9))
    c.username_pw_set(user, password or SEC["MQTT_PW_TESTER"])
    c.connect("127.0.0.1", 1883)
    c.loop_start()
    info = c.publish(topic, payload, qos=qos, retain=retain)
    info.wait_for_publish(5)
    c.loop_stop()
    c.disconnect()
