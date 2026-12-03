# Protocolo de pruebas

## 1. Alcance y métricas

| Tipo | Herramienta | Modo | Responsable | Métrica de aceptación |
|---|---|---|---|---|
| Unitarias (MotorCalculo, CSV) | pytest | Automática | Felipe | 100 % aprobadas |
| Integración (PostgreSQL, outbox, MongoDB) | pytest + PostgreSQL + mongomock | Automática | Luis | 100 % aprobadas |
| Seguridad (OWASP Top 10:2025) | pytest, Bandit, pip-audit, `check --deploy` | Automática | Luis | 0 fallas, 0 hallazgos altos/medios |
| Funcionales (una por historia) | pytest (cliente HTTP de Django) | Automática | Felipe | Cada HU cumple su criterio de aceptación |
| Carga y estrés | `scripts/prueba_estres.py` | Automática | Luis | p95 ≤ 3 s con 50 usuarios, 0 % errores |
| Volumen CSV | `scripts/prueba_carga_csv.py` | Automática | Felipe | 10.000 registros en ≤ 120 s |
| Despliegue y usabilidad | Lista de verificación (sección 3) | Manual | Ambos | Todos los pasos en "Cumple" |

**Criterio de salida:** no se entrega con pruebas fallidas, hallazgos altos o medios abiertos, ni metas de rendimiento sin cumplir.

## 2. Ejecución de las pruebas automáticas

1. Levantar PostgreSQL (o `docker compose up -d db`).
2. `pip install -r requirements-dev.txt`
3. `pytest -v | tee reportes/pytest.txt`
4. `ruff check . && bandit -r . -c pyproject.toml && pip-audit -r requirements.txt && python manage.py check --deploy`
5. Con el sistema levantado y `datos_demo --volumen 10000`: ejecutar los dos scripts de `scripts/` con 10, 50, 100 y 200 usuarios.
6. Registrar resultados en el informe (resultado esperado vs. obtenido) y abrir un *issue* por cada diferencia.

## 3. Pruebas manuales (ejecutar en `docker compose`, anotar resultado y captura)

| ID | Caso | Pasos | Resultado esperado | Obtenido | Estado |
|---|---|---|---|---|---|
| MP-01 | Instalación desde cero | Seguir el README en un computador limpio | 5 servicios en *running/healthy* en menos de 10 min | | |
| MP-02 | Doble factor con app real | Entrar con analista, escanear QR con Google Authenticator | Entra al mantenedor | | |
| MP-03 | HTTP → HTTPS | Abrir `http://localhost` | Redirige a `https://localhost` | | |
| MP-04 | Navegadores | Recorrer login, grilla, formulario y carga en Chrome, Edge y Firefox | Todo se ve y funciona igual | | |
| MP-05 | Celular | Abrir en el celular (o modo responsive, 390 px) | Menú arriba, grilla legible | | |
| MP-06 | Persistencia | `docker compose down` y `up -d` | Los datos siguen | | |
| MP-07 | MongoDB caído | `docker compose stop mongo`, crear una calificación, `start mongo` | Se graba; el auditor ve aviso; al volver, el evento aparece | | |
| MP-08 | Usabilidad | 2 personas hacen: T1 buscar y editar, T2 ingresar con suma > 1, T3 cargar el CSV de ejemplo | Cada tarea en < 3 min sin ayuda | | |
