# Mantenedor de Calificaciones Tributarias · caso nuam

Proyecto Integrado (TIHV43) · INACAP · Felipe Barría y Luis Sánchez

Sistema web para que corredores y analistas de nuam **busquen, ingresen, carguen por CSV, calculen y auditen** calificaciones tributarias, reemplazando la digitación manual desde certificados PDF. Implementa el diseño de la Evaluación 2.

| Historia | Qué hace el sistema |
|---|---|
| HU-01 | Mantenedor con filtros por mercado, origen, año e instrumento; crear, editar y eliminar (lógico) |
| HU-02 | Carga masiva CSV (Factores o Montos) en 3 pasos: subir → previsualizar errores por fila → confirmar |
| HU-03 | Cálculo por factor o por monto con 8 decimales; la suma de factores no puede superar 1 |
| HU-04 | Roles, doble factor TOTP (código QR) y bloqueo tras 5 intentos |
| HU-05 | Log de auditoría inalterable en MongoDB (la app solo puede insertar y leer) |
| HU-06 | Años anteriores con exportación a CSV |
| HU-07 | Regla RN-01: la calificación propia de la corredora prevalece sobre la de la Bolsa |

## Arquitectura

```
Navegador ──HTTPS──► Nginx (TLS, límite de intentos) ──► Django + Gunicorn ──► PostgreSQL 16 (calificaciones)
                                                              │
                                                              └─ outbox ──► worker ──► MongoDB 7 (auditoría)
```

- **Capas (MVC/MTV):** plantillas → vistas → servicios (`servicio.py`, `motor_calculo.py`) → modelos.
- **Patrones:** Strategy (cálculo por monto o factor), Outbox (sincronización con MongoDB), Decorator (`@rol_requerido`), Service Layer.
- **Base de datos:** llave única `(instrumento, año, secuencia, corredor)` con `NULLS NOT DISTINCT`, llaves primarias compuestas, CHECK y un disparador que rechaza sumas de factores mayores a 1.

## Requisitos

- Docker Desktop (Windows/Mac) o Docker Engine + Compose (Linux)
- Git
- (Opcional, para desarrollar) Python 3.12 y VS Code

## Instalación paso a paso (Docker, entorno local)

1. **Clonar el repositorio**
   ```bash
   git clone https://github.com/Mrlucho0/Proyecto-Integrado.git
   cd Proyecto-Integrado
   ```
2. **Crear el archivo de configuración** a partir del ejemplo:
   ```bash
   cp .env.example .env          # en Windows PowerShell: copy .env.example .env
   ```
3. **Generar las claves** y pegarlas en `.env` (reemplazar cada `cambiar`):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(50))"                               # DJANGO_SECRET_KEY
   python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # CLAVE_CIFRADO
   ```
   Sin Python, en PowerShell (sirve para ambas claves):
   ```powershell
   $b = New-Object byte[] 32; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b).Replace('+','-').Replace('/','_')
   ```
   Las contraseñas de PostgreSQL y MongoDB las elige usted (sin los caracteres `@`, `:` ni `/`, porque van dentro de una URL).
4. **Construir y levantar** los 5 servicios:
   ```bash
   docker compose up -d --build
   docker compose ps            # todos deben quedar "running" o "healthy"
   ```
5. **Cargar datos de demostración** (corredoras, usuarios de cada rol, instrumentos y calificaciones ficticias):
   ```bash
   docker compose exec web python manage.py datos_demo
   # para pruebas de rendimiento: docker compose exec web python manage.py datos_demo --volumen 10000
   ```
6. **Entrar** a <https://localhost>. El navegador avisará que el certificado es autofirmado (entorno local): elija *Avanzado → Continuar*.
7. **Primer ingreso:** escanee el código QR con Google Authenticator o Microsoft Authenticator y escriba el código de 6 dígitos.

### Usuarios de demostración

Contraseña de todos: `ClaveDemo#2026nuam` (solo para la demostración).

| Correo | Rol | Corredora |
|---|---|---|
| analista@corredorasur.cl | Analista tributario | Corredora Sur |
| corredor@corredorasur.cl | Corredor de bolsa | Corredora Sur |
| corredor@corredoranorte.cl | Corredor de bolsa | Corredora Norte |
| auditor@nuam.cl | Auditor | — (nuam) |
| admin@nuam.cl | Administrador | — (nuam) |

Archivos CSV de ejemplo para la carga masiva: `ejemplos/factores_ejemplo.csv` (con 7 errores a propósito) y `ejemplos/montos_ejemplo.csv`.

## Monitoreo y logs

```bash
docker compose ps                         # estado y healthchecks
curl -k https://localhost/salud/          # {"postgres": "ok", "mongodb": "ok"}
docker compose logs -f web                # accesos y errores de la aplicación
docker compose logs -f worker             # envío de eventos de auditoría a MongoDB
docker compose logs -f nginx              # accesos y peticiones rechazadas por límite (503)
```

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest -v                        # 57 pruebas: unitarias, integración, seguridad y funcionales
pytest -m seguridad -v           # solo seguridad
ruff check . && bandit -r . -c pyproject.toml && pip-audit -r requirements.txt
python scripts/prueba_estres.py --url https://localhost --usuarios 50 --peticiones 20
python scripts/prueba_carga_csv.py --url https://localhost --registros 10000
```
Las pruebas necesitan PostgreSQL (variables `POSTGRES_*`); MongoDB se simula con `mongomock`. El CI de GitHub Actions las ejecuta en cada pull request.

## Estructura

```
config/          configuración, URLs, middleware de cabeceras de seguridad
cuentas/         usuarios, roles, doble factor, bloqueo, administración
calificaciones/  modelos, MotorCalculo, servicios, RN-01, histórico, parámetros
carga/           carga masiva CSV (validación en 2 niveles, previsualización, confirmación)
auditoria/       outbox, worker y consulta del log en MongoDB
templates/ static/   interfaz (Bootstrap 5 local, sin CDN, compatible con CSP)
nginx/ mongo/ docker/  despliegue
tests/ scripts/  pruebas automáticas, de estrés y de volumen
docs/            forma de trabajo y estándares (CONTRIBUTING.md)
```

## Problemas comunes

| Síntoma | Solución |
|---|---|
| `Falta la variable de entorno ...` | Revise que `.env` exista y no tenga valores `cambiar` |
| El navegador no abre `https://localhost` | El puerto 443 está ocupado: cierre otros servidores o cambie `"443:443"` por `"8443:443"` |
| `503 Service Temporarily Unavailable` en el login | Es el límite de Nginx (10 intentos por minuto por IP). Espere un minuto |
| El código TOTP siempre falla | La hora del computador está desfasada: sincronícela |
| Cuenta bloqueada | Un administrador la desbloquea en *Usuarios y roles* |
