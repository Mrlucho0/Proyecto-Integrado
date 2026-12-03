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

# El plan gratuito no incluye workers: se ejecuta en segundo plano y se reinicia si termina.
(while true; do python manage.py enviar_auditoria --continuo || true; sleep 10; done) &

exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-10000}" --workers 2 --access-logfile -
