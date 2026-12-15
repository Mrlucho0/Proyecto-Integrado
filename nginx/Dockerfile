FROM nginx:1.30-alpine
RUN apk add --no-cache openssl
COPY default.conf /etc/nginx/conf.d/default.conf
COPY proxy_headers.inc /etc/nginx/conf.d/proxy_headers.inc
COPY certificado.sh /docker-entrypoint.d/40-certificado.sh
RUN chmod +x /docker-entrypoint.d/40-certificado.sh
