#!/bin/sh
# Certificado autofirmado para el entorno local (en producción se usa uno emitido por una CA, p. ej. Let's Encrypt).
if [ ! -f /etc/nginx/certs/local.crt ]; then
  mkdir -p /etc/nginx/certs
  openssl req -x509 -nodes -newkey rsa:2048 -days 365 -subj "/CN=localhost" \
    -keyout /etc/nginx/certs/local.key -out /etc/nginx/certs/local.crt >/dev/null 2>&1
fi
