# Cómo trabajamos (equipo de 2)

## Roles
| Integrante | Responsable de | Revisa |
|---|---|---|
| Luis Sánchez | Seguridad (`cuentas/`, `config/`), base de datos (modelos y migraciones), despliegue (`docker-compose.yml`, `nginx/`, `mongo/`) | El código de Felipe |
| Felipe Barría | Interfaces (`templates/`, `static/`), carga masiva (`carga/`), pruebas (`tests/`, `scripts/`) | El código de Luis |

## Flujo de trabajo (ramas feature → develop → main + Scrum)
1. Cada tarea del tablero (GitHub Projects) es una rama que sale de `develop`: `feature/t6-mantenedor`, `fix/...`, `docs/...`.
2. Commits pequeños y en español, en modo imperativo: `Agrega validación de encabezados del CSV`.
3. Se abre un **pull request hacia `develop`** con la plantilla.
4. **El otro integrante revisa, comenta y aprueba.** Nadie aprueba ni fusiona su propio pull request.
5. Al cerrar cada sprint, `develop` se integra a `main` con un pull request que **debe pasar el CI completo**
   (Ruff, Bandit, pip-audit, 57 pruebas y check --deploy). La tarjeta pasa a **Hecho**.

## Estándares de codificación
- **Python:** PEP 8 verificado con `ruff check .` (líneas de 120 caracteres). Nombres de dominio en español (`calificacion`, `corredor`).
- **Capas:** las vistas no escriben en la base directamente; toda escritura pasa por `servicio.py` (validación + versión + auditoría).
- **Seguridad (OWASP ASVS 5.0 nivel 2):**
  - Autorización con `@rol_requerido` y consultas con `Calificacion.objects.visibles_para(usuario)`.
  - Validación en el servidor con lista blanca; el JavaScript solo ayuda al usuario.
  - ORM de Django para SQL; nada de `raw()` con texto del usuario.
  - Plantillas sin `|safe`; sin scripts ni estilos en línea (lo exige la política CSP).
  - Secretos solo en variables de entorno.
- **Pruebas:** cada historia tiene al menos una prueba funcional; cada regla, una unitaria con sus valores límite.

## Comandos útiles
```bash
ruff check .                      # estilo
bandit -r . -c pyproject.toml     # seguridad del código
pytest -m seguridad -v            # solo pruebas de seguridad
```
