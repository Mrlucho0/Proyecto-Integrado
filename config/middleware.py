class CabecerasSeguridadMiddleware:
    """Agrega la política de seguridad de contenido (CSP) y permisos del navegador.

    CSP solo permite recursos del mismo origen: aunque se colara un script en una
    página (XSS), el navegador no lo ejecuta si viene de otro sitio o va en línea.
    """

    CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
           "form-action 'self'; frame-ancestors 'none'; base-uri 'self'")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        respuesta.setdefault("Content-Security-Policy", self.CSP)
        respuesta.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return respuesta
