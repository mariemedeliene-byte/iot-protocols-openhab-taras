chcp 65001 >nul
prompt $P$G
cd /d D:\study-main\courses\04_iot\iot-protocols-openhab-taras\tests
D:\tools\iot_venv\Scripts\python.exe run_tests.py --only H --out D:\tools\oh_pr3\h_live.json
