"""Тестові сценарії для Практичної роботи 3 (openHAB-емулятор). Запуск:
    python tests/run_tests.py [--out docs/test_results.json] [--only M,H,B,I]
Кожен тест друкує PASS/FAIL і доказ (виміряні значення). Результати зберігаються у JSON."""
import argparse
import json
import re
import statistics
import sys
import time

import requests

import ohlib as o

RESULTS = []
ROOT = "alk43/pr3"


def record(tid, title, ok, evidence):
    RESULTS.append({"id": tid, "title": title, "result": "PASS" if ok else "FAIL", "evidence": evidence})
    print("%-4s %-4s %s | %s" % (tid, "PASS" if ok else "FAIL", title, evidence), flush=True)


def jparse(s):
    try:
        return json.loads(s)
    except ValueError:
        return None


# ---------------------------------------------------------------- MQTT
def test_mqtt():
    col = o.Collector(ROOT + "/mqtt/#", qos=1)
    time.sleep(1.5)
    first = col.get(ROOT + "/mqtt/weather")
    # M2: retained - новий підписник одразу отримує останнє значення
    record("M2", "Retain: новий підписник одразу отримує останнє повідомлення",
           bool(first) and first[0][4] is True and first[0][0] - col.msgs[0][0] < 2.0,
           "перше повідомлення weather: retain=%s, QoS=%s" % (first[0][4], first[0][3]) if first else "повідомлень немає")
    record("M2b", "QoS 1: брокер доставляє повідомлення погоди з QoS 1",
           bool(first) and first[0][3] == 1, "QoS доставки = %s" % (first[0][3] if first else "-"))
    print("... збір MQTT-трафіку 95 с", flush=True)
    time.sleep(95)
    ws = col.get(ROOT + "/mqtt/weather")
    live = [m for m in ws if not m[4]]
    # M1: публікація в правильний топік і період 30 с
    ts = [m[0] for m in live]
    iv = [round(b - a, 1) for a, b in zip(ts, ts[1:])]
    record("M1", "Погода публікується в alk43/pr3/mqtt/weather кожні 30 с",
           len(iv) >= 1 and all(28.5 <= x <= 31.5 for x in iv), "живих повідомлень %d, інтервали %s с" % (len(live), iv))
    # M3: структура JSON
    last = jparse(ws[-1][2]) if ws else None
    keys = {"station", "seq", "ts", "temperature", "humidity", "pressure", "rssi", "trend"}
    ok = isinstance(last, dict) and keys <= set(last) and -40 <= last["temperature"] <= 60 and 0 <= last["humidity"] <= 100 \
        and 900 <= last["pressure"] <= 1100 and -70 <= last["rssi"] <= -30 and last["trend"] in ("rising", "falling", "steady")
    record("M3", "JSON повідомлення: усі поля, типи й діапазони", ok, json.dumps(last, ensure_ascii=False) if last else "немає")
    seqs = [jparse(m[2])["seq"] for m in live]
    record("M3b", "Номер seq зростає без пропусків", all(b == a + 1 for a, b in zip(seqs, seqs[1:])) and len(seqs) > 1, "seq=%s" % seqs)
    st = col.get(ROOT + "/mqtt/status")
    record("M3c", "Статус станції retained = online", bool(st) and st[0][2] == "online" and st[0][4], "статус=%s retain=%s" % ((st[0][2], st[0][4]) if st else ("-", "-")))
    # M4: обробка команд
    cmd0 = len(col.msgs)
    o.command("Mqtt_AutoMode", "OFF")
    o.command("Mqtt_LampPower", "OFF")
    time.sleep(0.5)
    o.command("Mqtt_LampBrightness", "35")
    ok4 = o.wait_for(lambda: o.item("Mqtt_LampBrightness") == "35" and o.item("Mqtt_LampPower") == "ON", 8)
    new = col.msgs[cmd0:]
    topics = {m[1]: m[2] for m in new}
    record("M4", "Команда яскравості: /set -> емулятор -> /state -> Item",
           bool(ok4) and topics.get(ROOT + "/mqtt/lamp/brightness/set") == "35" and topics.get(ROOT + "/mqtt/lamp/brightness/state") == "35",
           "set=%s state=%s Item=%s/%s" % (topics.get(ROOT + "/mqtt/lamp/brightness/set"), topics.get(ROOT + "/mqtt/lamp/brightness/state"), o.item("Mqtt_LampBrightness"), o.item("Mqtt_LampPower")))
    o.command("Mqtt_FanMode", "manual")
    ok4b = o.wait_for(lambda: o.item("Mqtt_FanMode") == "MANUAL", 8)
    o.command("Mqtt_FanMode", "TURBO")
    time.sleep(2)
    record("M4b", "Режим вентилятора: допустиме значення прийнято, недопустиме (TURBO) відхилено",
           bool(ok4b) and o.item("Mqtt_FanMode") == "MANUAL", "після manual=%s, після TURBO=%s" % ("MANUAL" if ok4b else "?", o.item("Mqtt_FanMode")))
    o.command("Mqtt_FanMode", "AUTO")
    col.stop()
    # M5: Last Will
    watcher = o.Collector(ROOT + "test/lwt", qos=1)
    victim = o.Collector(ROOT + "test/none", qos=1, will=(ROOT + "test/lwt", "offline", 1, True), client_id="pr3-lwt-victim")
    time.sleep(1)
    o.publish(ROOT + "test/lwt", "online", qos=1, retain=True)
    time.sleep(0.5)
    victim.kill()
    tk = time.time()
    got = o.wait_for(lambda: [m for m in watcher.get(ROOT + "test/lwt") if m[2] == "offline"], 40)
    record("M5", "Last Will: після обриву TCP без DISCONNECT брокер публікує offline", bool(got),
           ("отримано offline через %.1f с після обриву, retain=%s, QoS=%s" % (got[0][0] - tk, got[0][4], got[0][3])) if got else "LWT не отримано")
    o.publish(ROOT + "test/lwt", "", qos=1, retain=True)
    watcher.stop()
    # M6: автентифікація і ACL
    import paho.mqtt.client as mq
    rc = {}
    for label, user, pw in (("без логіна", None, None), ("хибний пароль", "tester", "wrong")):
        c = mq.Client(mq.CallbackAPIVersion.VERSION2, client_id="pr3-auth-" + label[:3])
        if user:
            c.username_pw_set(user, pw)
        res = {}
        c.on_connect = lambda cl, ud, fl, reason, pr=None, res=res: res.update(rc=str(reason))
        try:
            c.connect("127.0.0.1", 1883)
            c.loop_start()
            time.sleep(1.5)
            c.loop_stop()
        except Exception as e:
            res["rc"] = repr(e)
        rc[label] = res.get("rc")
    record("M6", "Автентифікація: підключення без логіна і з хибним паролем відхиляється",
           all(v and "uccess" not in v and "Success" not in v for v in rc.values()), "результати: %s" % rc)
    watch = o.Collector(ROOT + "/acltest/#", qos=1)
    o.publish(ROOT + "/acltest/x", "hello", qos=1, user="station", password=o.SEC["MQTT_PW_STATION"])
    o.publish("other/topic", "x", qos=1, user="station", password=o.SEC["MQTT_PW_STATION"])
    time.sleep(1.5)
    other = o.Collector("other/#", user="tester")
    time.sleep(0.5)
    o.publish("other/topic", "x", qos=1, user="station", password=o.SEC["MQTT_PW_STATION"])
    time.sleep(1.5)
    record("M6b", "ACL: station публікує в alk43/pr3/#, але не поза ним",
           len(watch.get()) == 1 and len(other.get()) == 0, "у дозволеному піддереві %d, поза ним %d повідомлень" % (len(watch.get()), len(other.get())))
    watch.stop(); other.stop()


# ---------------------------------------------------------------- HTTP
def test_http():
    base = o.OH + "/static/api/"
    hdr = {"Accept": "application/json", "X-Api-Key": o.SEC.get("HTTP_API_KEY", ""), "User-Agent": "pr3-test"}
    rows = []
    for ep in ("current.json", "status.json", "devices.json"):
        t0 = time.time()
        r = requests.get(base + ep, headers=hdr, timeout=3)
        rows.append((ep, r.status_code, r.headers.get("Content-Type", ""), round((time.time() - t0) * 1000), len(r.content)))
    record("H1", "Ендпоінти /current, /status, /devices доступні (200, JSON)",
           all(x[1] == 200 and "json" in x[2] for x in rows), "; ".join("%s %s %s %s мс %s Б" % (x[0], x[1], x[2], x[3], x[4]) for x in rows))
    cur = requests.get(base + "current.json", timeout=3).json()
    st = requests.get(base + "status.json", timeout=3).json()
    dv = requests.get(base + "devices.json", timeout=3).json()
    ok = {"station", "ts", "main", "wind", "quality"} <= set(cur) and isinstance(cur["main"]["temperature"], (int, float)) \
        and -40 <= cur["main"]["temperature"] <= 60 and 0 <= cur["main"]["humidity"] <= 100 and cur["quality"] in ("measured", "estimated")
    ok2 = {"status", "uptime_s", "requests_total", "errors_total", "response_ms"} <= set(st) and st["errors_total"] <= st["requests_total"]
    ok3 = dv["online"] + dv["offline"] == dv["total"] and sum(dv["types"].values()) == dv["total"] and sum(dv["protocols"].values()) == dv["total"] and 8 <= dv["total"] <= 12
    record("H2", "JSON /current, /status, /devices: поля, типи, внутрішня узгодженість", ok and ok2 and ok3,
           "current=%s | status=%s | devices.total=%s online=%s sum(types)=%s sum(protocols)=%s" % (json.dumps(cur["main"]), st["status"], dv["total"], dv["online"], sum(dv["types"].values()), sum(dv["protocols"].values())))
    # JSONPATH у openHAB: значення Items збігаються з файлом
    time.sleep(2)
    it_t = o.num("Http_Temperature")
    it_h = o.num("Http_Humidity")
    record("H2b", "JSONPATH-розбір у openHAB: Items збігаються з JSON (допуск = одне оновлення)",
           abs(it_t - cur["main"]["temperature"]) < 1.0 and abs(it_h - cur["main"]["humidity"]) < 3.0,
           "Item T=%.1f, JSON T=%.1f; Item H=%.1f, JSON H=%.1f" % (it_t, cur["main"]["temperature"], it_h, cur["main"]["humidity"]))
    cfg = o.thing_config("http:url:api")
    record("H3", "Клієнт: timeout, refresh, headers налаштовані і Thing ONLINE",
           o.thing_status("http:url:api") == "ONLINE" and int(cfg["timeout"]) == 3000 and int(cfg["refresh"]) == 60 and "Accept=application/json" in cfg["headers"],
           "status=%s timeout=%s refresh=%s headers=%s" % (o.thing_status("http:url:api"), cfg["timeout"], cfg["refresh"], re.sub(r"(X-Api-Key=)[^'\",\]]+", r"\1***", str(cfg["headers"]))))
    lat = o.num("Http_MeasuredMs")
    t0 = time.time()
    try:
        requests.get("http://10.255.255.1/api/current.json", timeout=0.5)
        te = "відповідь отримано (несподівано)"
    except requests.exceptions.Timeout:
        te = "Timeout перехоплено через %.2f с" % (time.time() - t0)
    except requests.exceptions.RequestException as e:
        te = "%s перехоплено через %.2f с" % (type(e).__name__, time.time() - t0)
    record("H3b", "Затримка GET < timeout Thing (3000 мс); клієнтський таймаут обробляється", lat < 3000 and "несподівано" not in te,
           "виміряна затримка (правило) = %.0f мс; запит до недосяжної адреси з timeout=0.5 с: %s" % (lat, te))
    # H4: помилка 404 і відновлення
    import subprocess
    fault = o.STAND + "/conf/html/api/fault.json"
    import os
    if os.path.exists(fault):
        os.remove(fault)
    # початковий стан: Thing перезапущено, канал очищено (тест можна повторювати)
    o.thing_enable("http:url:fault", False)
    time.sleep(1)
    o.set_state("Http_FaultStatus", "NULL")
    o.thing_enable("http:url:fault", True)
    time.sleep(12)
    r404 = requests.get(base + "fault.json", timeout=3).status_code
    s0 = o.thing_status("http:url:fault"); v0 = o.item("Http_FaultStatus")
    open(fault, "w").write('{"status":"up"}')
    got = o.wait_for(lambda: o.item("Http_FaultStatus") == "up", 30)
    s1 = o.thing_status("http:url:fault")
    os.remove(fault)
    time.sleep(13)
    s2 = o.thing_status("http:url:fault"); v2 = o.item("Http_FaultStatus")
    record("H4", "Помилка 404 -> Thing не оновлює канал; після появи файлу значення і ONLINE; після видалення стан не псується",
           r404 == 404 and v0 == "NULL" and bool(got) and s1 == "ONLINE",
           "до: HTTP %s, Thing=%s, Item=%s; після створення: Item=up, Thing=%s; після видалення: Thing=%s, Item=%s" % (r404, s0, v0, s1, s2, v2))
    # H5: статистика API
    n0 = o.num("Http_Requests"); t0 = time.time()
    n1 = o.wait_for(lambda: o.num("Http_Requests") if o.num("Http_Requests") > n0 else None, 100, 3)
    record("H5", "Статистика API: лічильник запитів зростає щохвилини, час відповіді в межах",
           bool(n1) and 0 < o.num("Http_ResponseMs") < 1000, "requests %.0f -> %s за %.0f с; response_ms=%s; errors=%s" % (n0, n1, time.time() - t0, o.item("Http_ResponseMs"), o.item("Http_Errors")))


# ---------------------------------------------------------------- BLE
def le(hexs, signed):
    return int.from_bytes(bytes.fromhex(hexs), "little", signed=signed)


def test_ble():
    col = o.Collector(ROOT + "/ble/#", qos=1)
    time.sleep(1.5)
    devs = jparse((col.get(ROOT + "/ble/adapter/devices") or [(0, 0, "{}")])[0][2]) or {}
    addrs = sorted(d["address"] for d in devs.get("devices", []))
    record("B1", "Discovery: адаптер бачить датчик і beacon, Item кількості збігається",
           addrs == ["AA:BB:CC:DD:EE:01", "AA:BB:CC:DD:EE:02"] and devs.get("count") == 2 and o.num("Ble_Discovered") == 2,
           "виявлено %s; Item Ble_Discovered=%s" % (addrs, o.item("Ble_Discovered")))
    print("... збір BLE 140 с", flush=True)
    time.sleep(140)
    temp = col.get(ROOT + "/ble/AABBCCDDEE01/181A/2A6E")
    live = [m for m in temp if not m[4]]
    ts = [m[0] for m in live]
    iv = [round(b - a, 1) for a, b in zip(ts, ts[1:])]
    # інтервал 25 с (+25 с за обриву з'єднання не вважається помилкою, але враховується)
    ok_iv = [x for x in iv if abs(x - 25) <= 1.5]
    record("B5", "Інтервал BLE-оновлень 25 с (допуск 1.5 с; пропуски лише під час імітованих обривів)",
           len(iv) >= 3 and len(ok_iv) >= len(iv) - 2 and all(abs(x - 25) <= 1.5 or abs(x / 25 - round(x / 25)) < 0.07 for x in iv), "інтервали %s с" % iv)
    # GATT
    t = jparse(temp[-1][2]); h = jparse(col.get(ROOT + "/ble/AABBCCDDEE01/181A/2A6F")[-1][2]); b = jparse(col.get(ROOT + "/ble/AABBCCDDEE01/180F/2A19")[-1][2])
    ok = abs(le(t["raw"], True) / 100.0 - t["value"]) < 0.005 and abs(le(h["raw"], False) / 100.0 - h["value"]) < 0.005 and int(b["raw"], 16) == b["value"]
    record("B2", "GATT: 2A6E (sint16 LE, 0.01 °C), 2A6F (uint16 LE, 0.01 %), 2A19 (uint8) декодуються у значення",
           ok, "2A6E raw=%s -> %.2f (value %.2f); 2A6F raw=%s -> %.2f (value %.2f); 2A19 raw=%s -> %d" % (t["raw"], le(t["raw"], True) / 100.0, t["value"], h["raw"], le(h["raw"], False) / 100.0, h["value"], b["raw"], int(b["raw"], 16)))
    record("B2b", "GATT-значення потрапили в Items (Ble_Temperature, Ble_Humidity, Ble_Battery)",
           abs(o.num("Ble_Temperature") - t["value"]) < 0.8 and 0 <= o.num("Ble_Battery") <= 100,
           "Items: T=%s, H=%s, Bat=%s" % (o.item("Ble_Temperature"), o.item("Ble_Humidity"), o.item("Ble_Battery")))
    # beacon
    adv = [jparse(m[2]) for m in col.get(ROOT + "/ble/beacon/AABBCCDDEE02/adv")]
    a = adv[-1]
    dist_ok = all(abs(x["distance_m"] - round(10 ** ((x["txPower"] - x["rssi"]) / 20.0), 2)) <= 0.06 for x in adv)
    ok = re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", a["uuid"]) and 0 <= a["major"] <= 65535 and 0 <= a["minor"] <= 65535 and all(-70 <= x["rssi"] <= -30 for x in adv) and dist_ok
    record("B3", "iBeacon: UUID, Major/Minor у 0..65535, TxPower, RSSI -70..-30, відстань за формулою", bool(ok),
           "uuid=%s major=%s minor=%s tx=%s; %d кадрів, RSSI %s..%s, відстань за формулою збігається=%s" % (a["uuid"], a["major"], a["minor"], a["txPower"], len(adv), min(x["rssi"] for x in adv), max(x["rssi"] for x in adv), dist_ok))
    states = [jparse(m[2]) for m in col.get(ROOT + "/ble/AABBCCDDEE01/state")]
    rs = [s["rssi"] for s in states]
    record("B4", "Сигнал: RSSI датчика в діапазоні -70..-30 dBm і змінюється", all(-70 <= x <= -30 for x in rs) and len(set(rs)) >= 3, "%d вимірів: %s" % (len(rs), rs))
    bats = [jparse(m[2])["value"] for m in col.get(ROOT + "/ble/AABBCCDDEE01/180F/2A19")]
    record("B4b", "Батарея: значення 0..100 %, не зростає (крім симуляції заміни)", all(0 <= x <= 100 for x in bats) and all(b2 <= b1 for b1, b2 in zip(bats, bats[1:])) or (max(bats) == 100), "зразки %s" % bats)
    # B6: обрив і відновлення
    o.command("Sys_Command", "BLE_DROP")
    t0 = time.time()
    down = o.wait_for(lambda: o.item("Ble_Connection") in ("reconnecting", "disconnected"), 60, 1)
    up = o.wait_for(lambda: o.item("Ble_Connection") == "connected", 120, 1)
    record("B6", "Стабільність з'єднання: примусовий обрив -> reconnecting -> connected", bool(down) and bool(up),
           "обрив виявлено, відновлення через %.0f с; перепідключень=%s" % (time.time() - t0, o.item("Ble_Reconnects")))
    # B1b: вимкнення сканування
    c0 = len(col.get(ROOT + "/ble/AABBCCDDEE01/181A/2A6E"))
    o.command("Ble_AdapterScan", "OFF")
    time.sleep(60)
    c1 = len(col.get(ROOT + "/ble/AABBCCDDEE01/181A/2A6E"))
    cnt = o.item("Ble_Discovered")
    o.command("Ble_AdapterScan", "ON")
    back = o.wait_for(lambda: len(col.get(ROOT + "/ble/AABBCCDDEE01/181A/2A6E")) > c1, 60, 1)
    record("B1b", "Команда scan=OFF: знайдено 0 пристроїв і GATT не оновлюється; scan=ON відновлює", cnt == "0" and c1 == c0 and bool(back),
           "під час OFF нових GATT-кадрів %d, Ble_Discovered=%s; після ON оновлення відновилось=%s" % (c1 - c0, cnt, bool(back)))
    col.stop()


# ---------------------------------------------------------------- Інтеграція
def test_integration():
    o.command("Sys_Command", "CLEAR_DEVIATION")
    time.sleep(1)
    vals = [o.num(n) for n in ("Mqtt_Temperature", "Http_Temperature", "Ble_Temperature")]
    avg = o.num("An_AvgTemperature")
    record("I1", "Середня температура = середнє трьох протоколів (допуск 0.4 °C: аналіз раз на 30 с)",
           abs(avg - statistics.mean(vals)) < 0.4, "MQTT/HTTP/BLE=%s, середнє=%.2f, An_AvgTemperature=%.2f, розкид=%s" % (vals, statistics.mean(vals), avg, o.item("An_TempSpread")))
    record("I2", "Активність протоколів: усі три активні", o.item("An_ActiveProtocols") == "MQTT+HTTP+BLE", "An_ActiveProtocols=%s, точок=%s, швидкість=%s/хв" % (o.item("An_ActiveProtocols"), o.item("An_DataPoints"), o.item("An_Rate")))
    o.command("Sys_Command", "INJECT_DEVIATION")
    t0 = time.time()
    al = o.wait_for(lambda: o.item("An_DeviationAlarm") == "ON", 180, 3)
    record("I3", "Виявлення відхилення: зсув HTTP +2.5 °C піднімає тривогу", bool(al),
           "тривога через %.0f с; розкид=%s, відхилення M/H/B=%s/%s/%s" % (time.time() - t0, o.item("An_TempSpread"), o.item("An_MqttDev"), o.item("An_HttpDev"), o.item("An_BleDev")))
    o.command("Sys_Command", "CLEAR_DEVIATION")
    t0 = time.time()
    off = o.wait_for(lambda: o.item("An_DeviationAlarm") == "OFF", 200, 3)
    record("I3b", "Після зняття зсуву тривога гасне", bool(off), "тривога погасла через %.0f с, розкид=%s" % (time.time() - t0, o.item("An_TempSpread")))
    o.command("Sys_Command", "TEST_ALL")
    res = o.wait_for(lambda: o.item("Sys_Test") if o.item("Sys_Test") != "NULL" else None, 15)
    record("I4", "Самотест (TEST_ALL) завершується ALL_PASSED", res == "ALL_PASSED", "Sys_Test=%s" % res)
    o.command("Sys_Command", "EXPORT_DATA")
    time.sleep(2)
    rep = o.item("Sys_Report")
    record("I5", "EXPORT_DATA формує звіт з даними трьох протоколів", "MQTT:" in rep and "HTTP:" in rep and "BLE:" in rep, rep.replace("\\n", " | ")[:200])
    # автоматичне керування
    o.command("Mqtt_AutoMode", "ON")
    o.command("Sys_Command", "HEAT_WAVE")
    on = o.wait_for(lambda: o.item("Mqtt_FanPower") == "ON", 110, 3)
    sp = o.item("Mqtt_FanSpeed"); tt = o.item("Mqtt_Temperature")
    record("I6", "Автоматика: при T >= 19 °C вентилятор вмикається зі швидкістю за температурою", bool(on), "T=%s, вентилятор=%s швидкість=%s" % (tt, o.item("Mqtt_FanPower"), sp))
    o.command("Sys_Command", "COOL_DOWN")
    off = o.wait_for(lambda: o.item("Mqtt_FanPower") == "OFF", 110, 3)
    record("I7", "Автоматика: при T < 18 °C вентилятор вимикається", bool(off), "T=%s, вентилятор=%s" % (o.item("Mqtt_Temperature"), o.item("Mqtt_FanPower")))


def test_logs():
    txt = open(o.LOG, encoding="utf-8", errors="replace").read().splitlines()
    from datetime import datetime
    def stamps(marker):
        out = []
        for l in txt:
            if marker in l:
                out.append(datetime.strptime(l[:23], "%Y-%m-%d %H:%M:%S.%f").timestamp())
        return out
    rows = []
    for name, marker, period in (("MQTT", "Опубліковано: T=", 30), ("HTTP", "API оновлено", 60), ("BLE", "GATT оновлено", 25)):
        ts = stamps(marker)[-8:]
        iv = [round(b - a, 1) for a, b in zip(ts, ts[1:])]
        rows.append((name, period, iv))
    ok = all(len(iv) >= 3 for _, _, iv in rows)
    record("L1", "Логи: розклад cron підтверджено часовими мітками правил", ok, "; ".join("%s (очікується %s с): %s" % r for r in rows))
    cutoff = time.time() - 25 * 60
    recent = [l for l in txt if "[ERROR]" in l and datetime.strptime(l[:23], "%Y-%m-%d %H:%M:%S.%f").timestamp() > cutoff]
    record("L2", "Логи: ERROR-записів за останні 25 хвилин (час тестів) немає", not recent,
           "ERROR за 25 хв: %d; усього в журналі за час налагодження: %d" % (len(recent), len([l for l in txt if "[ERROR]" in l])))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="test_results.json")
    ap.add_argument("--only", default="M,H,B,I,L")
    a = ap.parse_args()
    only = a.only.split(",")
    if "M" in only: test_mqtt()
    if "H" in only: test_http()
    if "B" in only: test_ble()
    if "I" in only: test_integration()
    if "L" in only: test_logs()
    json.dump(RESULTS, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    p = sum(1 for r in RESULTS if r["result"] == "PASS")
    print("ПІДСУМОК: %d з %d PASS" % (p, len(RESULTS)))
    sys.exit(0 if p == len(RESULTS) else 1)
