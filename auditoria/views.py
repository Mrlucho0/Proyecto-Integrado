from django.shortcuts import render
from pymongo.errors import PyMongoError

from cuentas.models import Rol
from cuentas.seguridad import rol_requerido

from . import servicio

ACCIONES = ["CREAR", "MODIFICAR", "ELIMINAR", "CARGA_MASIVA", "EXPORTAR", "LOGIN_OK", "LOGIN_FALLIDO",
            "CUENTA_BLOQUEADA", "DESBLOQUEO", "REINICIO_2FA", "USUARIO_CREADO", "PARAMETRO"]


@rol_requerido(Rol.AUDITOR)
def registro(request):
    """Solo lectura: no existe ninguna vista ni permiso para editar o borrar el log."""
    accion = request.GET.get("accion") if request.GET.get("accion") in ACCIONES else None
    correo = request.GET.get("usuario", "").strip()
    error = None
    try:
        eventos = servicio.consultar(accion=accion, correo=correo or None)
    except PyMongoError:
        eventos, error = [], "MongoDB no está disponible. Los eventos siguen guardados en el outbox."
    return render(request, "auditoria/registro.html",
                  {"eventos": eventos, "acciones": ACCIONES, "accion": accion, "correo": correo, "error": error})
