from django.shortcuts import redirect
from django.urls import reverse

LIBRES = ("/verificar/", "/salir/", "/static/", "/salud/")


class DobleFactorMiddleware:
    """Un usuario con la contraseña correcta todavía no entra: debe pasar el segundo factor."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (request.user.is_authenticated and not request.session.get("doble_factor_ok")
                and not request.path.startswith(LIBRES)):
            return redirect(reverse("cuentas:verificar"))
        return self.get_response(request)
