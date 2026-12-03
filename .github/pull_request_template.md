## Qué cambia
<!-- Historia de usuario (HU-0X) y resumen del cambio -->

## Cómo se probó
- [ ] Pruebas automáticas nuevas o actualizadas (`pytest`)
- [ ] Probado a mano en `docker compose` (indicar pantallas)

## Lista de seguridad (la revisa quien aprueba)
- [ ] Toda vista nueva usa `@rol_requerido` y busca con `visibles_para()` (sin IDOR)
- [ ] Las entradas se validan en el servidor con lista blanca
- [ ] No hay SQL armado con texto ni `|safe` en plantillas
- [ ] No hay secretos en el código (solo variables de entorno)
- [ ] Los cambios de datos quedan en la auditoría (`registrar(...)`)
- [ ] CI en verde (Ruff, Bandit, pip-audit, pytest, check --deploy)

## Revisor
<!-- El otro integrante: nadie aprueba su propio pull request -->
