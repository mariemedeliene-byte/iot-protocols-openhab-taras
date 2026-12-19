@echo off
rem openHAB 5.2.5 для ПР3: HTTP 8081, HTTPS 8444, SSH-консоль 8102
set JAVA_HOME=D:\tools\jdk21
set OPENHAB_HTTP_ADDRESS=127.0.0.1
set OPENHAB_HTTP_PORT=8081
set OPENHAB_HTTPS_PORT=8444
set OPENHAB_CONF=D:\tools\oh_pr3\conf
set OPENHAB_USERDATA=D:\tools\oh_pr3\userdata
set OPENHAB_LOGDIR=D:\tools\oh_pr3\userdata\logs
set OPENHAB_RUNTIME=D:\tools\oh_pr3\runtime
set OPENHAB_HOME=D:\tools\oh_pr3
set EXTRA_JAVA_OPTS=-Duser.timezone=Europe/Kiev -Duser.language=en -Duser.country=US
cd /d D:\tools\oh_pr3
call D:\tools\oh_pr3\runtime\bin\karaf.bat server
