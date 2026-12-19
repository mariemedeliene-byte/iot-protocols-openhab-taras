"""Показує MQTT-трафік емулятора в реальному часі: топік, QoS, retain, корисне навантаження.
Використання: python tests/mqtt_watch.py "alk43/pr3/#" [секунди]"""
import sys
import time

import ohlib as o

pattern = sys.argv[1] if len(sys.argv) > 1 else "alk43/pr3/#"
seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 30
sys.stdout.reconfigure(encoding="utf-8")
c = o.Collector(pattern, qos=1)
t0 = time.time()
shown = 0
print("subscribe %s (QoS 1), %.0f с" % (pattern, seconds), flush=True)
while time.time() - t0 < seconds:
    msgs = c.get()
    for m in msgs[shown:]:
        print("%s q%d r%d %-52s %s" % (time.strftime("%H:%M:%S", time.localtime(m[0])), m[3], int(m[4]), m[1], m[2][:70]), flush=True)
    shown = len(msgs)
    time.sleep(0.3)
c.stop()
