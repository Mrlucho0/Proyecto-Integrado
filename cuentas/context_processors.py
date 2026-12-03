MENU = {
    "CORREDOR": [("calificaciones:lista", "Calificaciones"), ("carga:subir", "Carga masiva"),
                 ("calificaciones:historico", "Años anteriores")],
    "ANALISTA": [("calificaciones:lista", "Calificaciones"), ("calificaciones:nueva", "Nueva calificación"),
                 ("carga:subir", "Carga masiva"), ("calificaciones:historico", "Años anteriores")],
    "AUDITOR": [("auditoria:registro", "Registro de auditoría"), ("calificaciones:historico", "Años anteriores")],
    "ADMINISTRADOR": [("cuentas:usuarios", "Usuarios y roles"), ("calificaciones:parametros", "Parámetros")],
}


def menu(request):
    """Cada rol ve solo las secciones que puede usar (mínimo privilegio también en la interfaz)."""
    usuario = getattr(request, "user", None)
    if usuario is None or not usuario.is_authenticated or not request.session.get("doble_factor_ok"):
        return {"menu": []}
    return {"menu": MENU.get(usuario.rol.nombre, [])}
