#!/usr/bin/env bash
set -eu
umask 077
openbox &
IFS= read -r TIMBA_M05_DOCKER_IMAGE </opt/timba/sandbox-id
export TIMBA_M05_DOCKER_IMAGE TIMBA_PORTABLE_LIBRARY=1
while true; do
    log=$(mktemp "$HOME/arranque-XXXXXXXX.log")
    bash /opt/timba/scripts/demo_fase6.sh >"$log" 2>&1 &
    pid=$!
    while kill -0 "$pid" 2>/dev/null; do
        if grep -q '^Preflight aprobado' "$log" && curl -fsS http://127.0.0.1:8000/ >/dev/null; then
            expediente=$(sed -n 's/^Expediente local de la demo //p' "$log")
            firefox http://127.0.0.1:8000/ >/dev/null 2>&1 &
            zenity --text-info --title='Copia tu clave de acceso y pégala en Timba' --filename="$expediente/token" || true
            break
        fi
        sleep 1
    done
    wait "$pid" || true
    zenity --text-info --title='Timba se ha detenido. Cierra esta ventana para reintentar.' --filename="$log" || sleep 2
done
