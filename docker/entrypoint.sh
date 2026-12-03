#!/bin/sh
# Espera a PostgreSQL, aplica las migraciones y arranca el proceso pedido (web o worker).
set -e
until python -c "import socket,os; socket.create_connection((os.environ.get('POSTGRES_HOST','db'), 5432), 2)" 2>/dev/null; do
  echo "Esperando a PostgreSQL..."; sleep 2
done
if [ "$EJECUTAR_MIGRACIONES" = "1" ]; then
  python manage.py migrate --noinput
fi
exec "$@"
