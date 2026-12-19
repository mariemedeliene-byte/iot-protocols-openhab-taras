# iot-protocols-openhab-taras

Практична робота 3 «Мультипротокольна метеостанція» (версія з openHAB-емулятором) - «Технології IoT та SMART-технології».
Автор: Тарас Денис Миколайович (alk43).

Мультипротокольна метеостанція в емуляторі openHAB 5.2.5: MQTT (Mosquitto з автентифікацією, ACL, Last Will, retain, QoS 1), HTTP REST (JSON, JSONPATH) та BLE (GATT 181A/180F, iBeacon). Дані генерують правила rules DSL, інтеграційні правила рахують середні значення, розбіжності між протоколами й активність. Версія на ESP32 лежить в окремому репозиторії `iot-protocols-taras`.

## Інструкції з запуску

Потрібні Windows, openHAB 5.2.5 (розпакований у `D:\tools\oh_pr3`), JDK 21, Mosquitto 2.x, Python 3 з `paho-mqtt`, `requests`, `playwright`.

```
python scripts/deploy.py                 # копіює конфігурацію у стенд, генерує паролі в secrets.json, створює passwd для Mosquitto
scripts\start_mosquitto.cmd              # брокер на 127.0.0.1:1883
scripts\start_openhab.cmd                # openHAB: HTTP 8081, HTTPS 8444, консоль 8102
python tests/run_tests.py --out docs/test_results.json
python tests/mqtt_watch.py "alk43/pr3/#" 30
python scripts/screens.py docs/screenshots
```

Перший вхід в openHAB: користувача й токен API створено через SSH-консоль (`openhab:users add`, `openhab:users addApiToken`). Паролі й токен лежать лише в `secrets.json` стенда, у репозиторії їх немає (у файлах конфігурації стоять маркери `@@...@@`). Докладніше в розділі «Налаштування секретів».

## Налаштування секретів

У репозиторії немає жодного пароля, токена чи ключа. Замість них у конфігурації стоять маркери-плейсхолдери, а реальні значення беруться з локального файлу, який у git не потрапляє (`.gitignore`: `secrets*`, `*.pem`).

| Маркер у конфігурації (аналог) | Ключ у `secrets.json` / змінній середовища | Де використовується |
|---|---|---|
| `@@MQTT_PW_MONITOR@@` (`YOUR_MQTT_PASSWORD`) | `MQTT_PW_MONITOR` | `things/mqtt.things`, `things/ble.things`: користувач `oh_pr3` |
| `@@MQTT_PW_STATION@@` | `MQTT_PW_STATION` | пароль користувача `station` у Mosquitto |
| `@@MQTT_PW_TESTER@@` | `MQTT_PW_TESTER` | пароль користувача `tester` (тести, `mqtt_watch.py`) |
| `@@HTTP_API_KEY@@` (`YOUR_API_KEY`) | `HTTP_API_KEY` | заголовок `X-Api-Key` у `things/http.things` |
| - | `OH_PW`, `OH_TOKEN` | пароль адміністратора openHAB і токен REST API (скрипти знімків і тести) |

Як підставити значення:

1. `python scripts/deploy.py` створює `<стенд>/secrets.json` (за замовчуванням `D:/tools/oh_pr3`) з випадковими значеннями для відсутніх ключів, підставляє їх у копію конфігурації у стенді та створює `passwd` для Mosquitto. `OH_TOKEN` додається вручну після `openhab:users addApiToken`.
2. Для `tests/*.py` і `scripts/screens.py` значення читаються з `secrets.json` стенда (шлях можна змінити змінною `PR3_SECRETS`) або зі змінних середовища з тими самими іменами, наприклад `set MQTT_PW_TESTER=...` перед запуском. Змінна середовища має пріоритет над файлом.
3. Значення ніколи не виводяться в консоль, у `docs/test_results.json` заголовок `X-Api-Key` маскується як `***`.

## Структура

```
openhab_config/conf/
  services/    addons.cfg (mqtt, http, jsonpath, map, rrd4j)
  things/      mqtt.things, http.things, ble.things
  items/       weather.items, devices.items, publish.items, system.items
  rules/       00_core_model, 10_emulator_mqtt, 20_emulator_http, 30_emulator_ble, 40_integration, 50_system
  sitemaps/    pr3.sitemap
  persistence/ rrd4j.persist
  transform/   ble_conn.map, api_status.map
  html/api/    JSON-відповіді HTTP-емулятора (створюються правилами)
mosquitto/     mosquitto.conf, acl
scripts/       deploy.py, start_*.cmd, screens.py, winshot.ps1, shots/
tests/         run_tests.py, ohlib.py, mqtt_watch.py, show_results.py, showlog.py
docs/          test_results.json, screenshots/
```

## Що реалізовано

| Протокол | Емуляція | Параметри |
|---|---|---|
| MQTT | JSON погоди кожні 30 с, RSSI −70…−30 dBm, лампа й вентилятор із підтвердженням стану, автоматика за температурою й часом доби | `alk43/pr3/mqtt/#`, QoS 1, retain для станів, Last Will, ACL |
| HTTP | `/current` і `/status` щохвилини, `/devices` раз на 2 хв, час відповіді, 5 % деградації, вимір GET | Thing `http:url:api`: refresh 60 с, timeout 3000 мс, заголовки, JSONPATH |
| BLE | GATT 2A6E/2A6F/2A19 кожні 25 с, розряд батареї, обриви з'єднання, iBeacon (UUID, Major, Minor, TxPower, RSSI), команда сканування | шлюз BLE → MQTT: `alk43/pr3/ble/#` |
| Інтеграція | середні, відхилення, тривога за розбіжності, активні протоколи, швидкість даних, самотест, звіт | `An_*` Items, sitemap `pr3` |

12 Things, 68 каналів, 108 Items (11 груп), 20 правил.

## Результати тестів

37 з 37 перевірок пройдено (MQTT, HTTP, BLE, інтеграція, журнали). Докази (виміряні значення) лежать у `docs/test_results.json`.

| № | Перевірка | Результат |
|---|---|---|
| M1 | Погода публікується в alk43/pr3/mqtt/weather кожні 30 с | PASS |
| M2 | Retain: новий підписник одразу отримує останнє повідомлення | PASS |
| M2b | QoS 1: брокер доставляє повідомлення погоди з QoS 1 | PASS |
| M3 | JSON повідомлення: усі поля, типи й діапазони | PASS |
| M3b | Номер seq зростає без пропусків | PASS |
| M3c | Статус станції retained = online | PASS |
| M4 | Команда яскравості: /set -> емулятор -> /state -> Item | PASS |
| M4b | Режим вентилятора: допустиме значення прийнято, недопустиме (TURBO) відхилено | PASS |
| M5 | Last Will: після обриву TCP без DISCONNECT брокер публікує offline | PASS |
| M6 | Автентифікація: підключення без логіна і з хибним паролем відхиляється | PASS |
| M6b | ACL: station публікує в alk43/pr3/#, але не поза ним | PASS |
| H1 | Ендпоінти /current, /status, /devices доступні (200, JSON) | PASS |
| H2 | JSON /current, /status, /devices: поля, типи, внутрішня узгодженість | PASS |
| H2b | JSONPATH-розбір у openHAB: Items збігаються з JSON (допуск = одне оновлення) | PASS |
| H3 | Клієнт: timeout, refresh, headers налаштовані і Thing ONLINE | PASS |
| H3b | Затримка GET < timeout Thing (3000 мс); клієнтський таймаут обробляється | PASS |
| H4 | Помилка 404 -> Thing не оновлює канал; після появи файлу значення і ONLINE; після видалення стан не псується | PASS |
| H5 | Статистика API: лічильник запитів зростає щохвилини, час відповіді в межах | PASS |
| B1 | Discovery: адаптер бачить датчик і beacon, Item кількості збігається | PASS |
| B1b | Команда scan=OFF: знайдено 0 пристроїв і GATT не оновлюється; scan=ON відновлює | PASS |
| B2 | GATT: 2A6E (sint16 LE, 0.01 °C), 2A6F (uint16 LE, 0.01 %), 2A19 (uint8) декодуються у значення | PASS |
| B2b | GATT-значення потрапили в Items (Ble_Temperature, Ble_Humidity, Ble_Battery) | PASS |
| B3 | iBeacon: UUID, Major/Minor у 0..65535, TxPower, RSSI -70..-30, відстань за формулою | PASS |
| B4 | Сигнал: RSSI датчика в діапазоні -70..-30 dBm і змінюється | PASS |
| B4b | Батарея: значення 0..100 %, не зростає (крім симуляції заміни) | PASS |
| B5 | Інтервал BLE-оновлень 25 с (допуск 1.5 с; пропуски лише під час імітованих обривів) | PASS |
| B6 | Стабільність з'єднання: примусовий обрив -> reconnecting -> connected | PASS |
| I1 | Середня температура = середнє трьох протоколів (допуск 0.4 °C: аналіз раз на 30 с) | PASS |
| I2 | Активність протоколів: усі три активні | PASS |
| I3 | Виявлення відхилення: зсув HTTP +2.5 °C піднімає тривогу | PASS |
| I3b | Після зняття зсуву тривога гасне | PASS |
| I4 | Самотест (TEST_ALL) завершується ALL_PASSED | PASS |
| I5 | EXPORT_DATA формує звіт з даними трьох протоколів | PASS |
| I6 | Автоматика: при T >= 19 °C вентилятор вмикається зі швидкістю за температурою | PASS |
| I7 | Автоматика: при T < 18 °C вентилятор вимикається | PASS |
| L1 | Логи: розклад cron підтверджено часовими мітками правил | PASS |
| L2 | Логи: ERROR-записів за останні 25 хвилин (час тестів) немає | PASS |

## Скриншоти

Знімки справжні: сторінки Main UI і Basic UI зняті в Chrome, консольні вікна зняті як вікна Windows 10. Пароль на кадри не потрапляє. Лежать у `docs/screenshots/`.

| Things | Items | Sitemap |
|---|---|---|
| ![things](docs/screenshots/PR03o_02_things.png) | ![items](docs/screenshots/PR03o_03_items.png) | ![sitemap](docs/screenshots/PR03o_11_sitemap.png) |

| MQTT-трафік | Журнал правил | Тести |
|---|---|---|
| ![mqtt](docs/screenshots/PR03o_09_mqtt_traffic.png) | ![log](docs/screenshots/PR03o_08_log_rules.png) | ![tests](docs/screenshots/PR03o_12_tests.png) |

## Що ще не зроблено

- Binding `bluetooth` з реальним BLE-адаптером не перевірявся: він працює через BlueZ лише на Linux, на Windows-стенді його немає. BLE емульовано шлюзом BLE → MQTT.
- InfluxDB/Grafana не використовувались, графіки зроблено через `rrd4j`.
- HTTP-binding не має параметра повторів: повтор відбувається за `refresh`.
- Заголовок `X-Api-Key` демонстраційний, емульований сервер його не перевіряє.

## Декларація використання ШІ

Відповідно до принципів академічної доброчесності зазначаю, що під час виконання роботи використовувався ШІ-асистент Claude (Anthropic) для: налагодження коду, пошуку довідкової інформації та форматування звітів і документації.

- Інструмент: Claude (Anthropic).
- Мета: налагодження коду, пошук довідкової інформації, форматування звітів і документації.
- Фрагменти, що увійшли до роботи: конфігурація в `openhab_config/`, скрипти й тести в `scripts/` і `tests/`, текст README.
