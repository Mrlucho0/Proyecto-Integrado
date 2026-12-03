"""Servicios de seguridad: doble factor (TOTP), cifrado del secreto y control de acceso por rol."""
import base64
import io
from functools import wraps

import pyotp
import qrcode
import qrcode.image.svg
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


# ---------- Cifrado del secreto TOTP (dato sensible en reposo) ----------
def _fernet():
    return Fernet(settings.CLAVE_CIFRADO.encode())


def cifrar(texto: str) -> str:
    return _fernet().encrypt(texto.encode()).decode()


def descifrar(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


# ---------- Doble factor TOTP (RFC 6238) ----------
def nuevo_secreto(usuario):
    secreto = pyotp.random_base32()
    usuario.secreto_totp = cifrar(secreto)
    usuario.totp_confirmado = False
    usuario.save(update_fields=["secreto_totp", "totp_confirmado"])
    return secreto


def verificar_codigo(usuario, codigo: str) -> bool:
    if not usuario.secreto_totp or not codigo.isdigit() or len(codigo) != 6:
        return False
    totp = pyotp.TOTP(descifrar(usuario.secreto_totp))
    return totp.verify(codigo, valid_window=1)       # tolera 30 s de desfase de reloj


def qr_svg(usuario) -> str:
    """QR en SVG (sin recursos externos, compatible con la política CSP)."""
    uri = pyotp.TOTP(descifrar(usuario.secreto_totp)).provisioning_uri(
        name=usuario.correo, issuer_name="Mantenedor nuam")
    img = qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buffer = io.BytesIO()
    img.save(buffer)
    return "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode()


# ---------- Autorización por rol (mínimo privilegio) ----------
def rol_requerido(*roles):
    """Decorador: la vista solo responde a los roles indicados; el resto recibe 403."""
    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if not request.user.tiene_rol(*roles):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return decorador
