#!/bin/sh
# Arranque en Render: un solo servicio ejecuta migraciones, el worker de auditoría y la web.
set -e
python manage.py migrate --noinput

if [ "$CARGAR_DEMO" = "1" ]; then
  if [ -z "$CLAVE_DEMO" ]; then
    echo "Defina CLAVE_DEMO: en un servidor publico no se usa la clave local." >&2
    exit 1
  fi
  python manage.py datos_demo
fi

# Interruptor de un solo uso: reinicia las claves de los usuarios demo y muestra la nueva en el registro.
if [ "$RESET_CLAVES" = "1" ]; then
  python manage.py reiniciar_claves
fi

# El plan gratuito no incluye workers: se ejecuta en segundo plano y se reinicia si termina.
(while true; do python manage.py enviar_auditoria --continuo || true; sleep 10; done) &

exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 2 --access-logfile -
