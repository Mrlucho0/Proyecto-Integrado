from django.db import connection
from django.http import JsonResponse
from django.urls import include, path

from auditoria.mongo import mongo_disponible


def salud(request):
    """Endpoint de monitoreo: lo consulta el healthcheck de Docker."""
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
        postgres = "ok"
    except Exception:  # noqa: BLE001 - se reporta el estado, no el detalle
        postgres = "error"
    mongo = "ok" if mongo_disponible() else "error"
    estado = 200 if postgres == "ok" else 503
    return JsonResponse({"postgres": postgres, "mongodb": mongo}, status=estado)


urlpatterns = [
    path("salud/", salud, name="salud"),
    path("", include("cuentas.urls")),
    path("calificaciones/", include("calificaciones.urls")),
    path("carga/", include("carga.urls")),
    path("auditoria/", include("auditoria.urls")),
]

handler403 = "cuentas.views.error_403"
handler404 = "cuentas.views.error_404"
