# Imagen de la aplicación (Django + Gunicorn). La misma imagen corre la web y el worker de auditoría.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
# Archivos estáticos (CSS/JS) que sirve Nginx. Los valores de abajo solo existen durante la construcción.
RUN DJANGO_SECRET_KEY=construccion POSTGRES_PASSWORD=construccion \
    CLAVE_CIFRADO=q8bUoS8lBLiQqFqhkTldxv8UOg0J1Y0d8yq3Zw0kVQE= \
    python manage.py collectstatic --noinput

# Usuario sin privilegios: si alguien comprometiera la app, no sería root dentro del contenedor.
RUN useradd --create-home --uid 1000 app && chown -R app /app
USER app

EXPOSE 8000
ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]
