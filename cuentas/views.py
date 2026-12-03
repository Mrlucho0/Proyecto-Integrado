from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from auditoria.servicio import registrar

from . import seguridad
from .forms import CodigoForm, LoginForm, UsuarioForm
from .models import Rol, Usuario

MENSAJE_GENERICO = "Correo o contraseña incorrectos."


def _sumar_intento(usuario, request):
    """Cuenta un intento fallido; al quinto bloquea la cuenta (RNF de seguridad, HU-04)."""
    usuario.intentos_fallidos = min(usuario.intentos_fallidos + 1, settings.MAX_INTENTOS_FALLIDOS)
    if usuario.intentos_fallidos >= settings.MAX_INTENTOS_FALLIDOS:
        usuario.bloqueado = True
        registrar("CUENTA_BLOQUEADA", request, usuario=usuario, detalle="5 intentos fallidos")
    usuario.save(update_fields=["intentos_fallidos", "bloqueado"])


@transaction.atomic
def iniciar_sesion(request):
    form = LoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        correo = form.cleaned_data["correo"].lower()
        usuario = Usuario.objects.filter(correo__iexact=correo).first()
        if usuario and usuario.bloqueado:
            messages.error(request, "Cuenta bloqueada por intentos fallidos. Contacte al administrador.")
        else:
            autenticado = authenticate(request, correo=correo, password=form.cleaned_data["clave"])
            if autenticado is None:
                if usuario:
                    registrar("LOGIN_FALLIDO", request, usuario=usuario, detalle="Contraseña incorrecta")
                    _sumar_intento(usuario, request)
                messages.error(request, MENSAJE_GENERICO)     # no revela si el correo existe
            else:
                login(request, autenticado)                    # rota el id de sesión
                request.session["doble_factor_ok"] = False
                return redirect("cuentas:verificar")
    return render(request, "cuentas/login.html", {"form": form})


@login_required
@transaction.atomic
def verificar(request):
    usuario = request.user
    if request.session.get("doble_factor_ok"):
        return redirect("cuentas:panel")
    if not usuario.secreto_totp:
        seguridad.nuevo_secreto(usuario)
    form = CodigoForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if seguridad.verificar_codigo(usuario, form.cleaned_data["codigo"]):
            usuario.intentos_fallidos = 0
            usuario.totp_confirmado = True
            usuario.save(update_fields=["intentos_fallidos", "totp_confirmado"])
            request.session["doble_factor_ok"] = True
            registrar("LOGIN_OK", request)
            return redirect("cuentas:panel")
        registrar("LOGIN_FALLIDO", request, detalle="Código TOTP incorrecto")
        _sumar_intento(usuario, request)
        if usuario.bloqueado:
            logout(request)
            messages.error(request, "Cuenta bloqueada por intentos fallidos. Contacte al administrador.")
            return redirect("cuentas:login")
        restantes = settings.MAX_INTENTOS_FALLIDOS - usuario.intentos_fallidos
        messages.error(request, f"Código incorrecto. Quedan {restantes} intentos antes del bloqueo.")
    contexto = {"form": form, "configurar": not usuario.totp_confirmado}
    if contexto["configurar"]:
        contexto["qr"] = seguridad.qr_svg(usuario)
    return render(request, "cuentas/verificar.html", contexto)


@require_POST
def cerrar_sesion(request):
    logout(request)
    return redirect("cuentas:login")


@login_required
def panel(request):
    """Cada rol entra directo a su sección principal."""
    destino = {Rol.CORREDOR: "calificaciones:lista", Rol.ANALISTA: "calificaciones:lista",
               Rol.AUDITOR: "auditoria:registro", Rol.ADMINISTRADOR: "cuentas:usuarios"}
    return redirect(destino[request.user.rol.nombre])


# ---------------- Administración de usuarios (solo administrador) ----------------
@seguridad.rol_requerido(Rol.ADMINISTRADOR)
def usuarios(request):
    lista = Usuario.objects.select_related("rol", "corredor").order_by("nombre")
    return render(request, "cuentas/usuarios.html", {"usuarios": lista})


@seguridad.rol_requerido(Rol.ADMINISTRADOR)
@transaction.atomic
def crear_usuario(request):
    form = UsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save()
        registrar("USUARIO_CREADO", request, detalle=f"{nuevo.correo} con rol {nuevo.rol.nombre}")
        messages.success(request, f"Usuario {nuevo.correo} creado. Configurará su doble factor al entrar.")
        return redirect("cuentas:usuarios")
    return render(request, "cuentas/usuario_form.html", {"form": form})


@require_POST
@seguridad.rol_requerido(Rol.ADMINISTRADOR)
@transaction.atomic
def desbloquear(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    usuario.bloqueado, usuario.intentos_fallidos = False, 0
    usuario.save(update_fields=["bloqueado", "intentos_fallidos"])
    registrar("DESBLOQUEO", request, detalle=usuario.correo)
    messages.success(request, f"Usuario {usuario.correo} desbloqueado.")
    return redirect("cuentas:usuarios")


@require_POST
@seguridad.rol_requerido(Rol.ADMINISTRADOR)
@transaction.atomic
def reiniciar_2fa(request, pk):
    usuario = get_object_or_404(Usuario, pk=pk)
    usuario.secreto_totp, usuario.totp_confirmado = "", False
    usuario.save(update_fields=["secreto_totp", "totp_confirmado"])
    registrar("REINICIO_2FA", request, detalle=usuario.correo)
    messages.warning(request, f"{usuario.correo} deberá configurar de nuevo su app autenticadora.")
    return redirect("cuentas:usuarios")


def error_403(request, exception=None):
    return render(request, "error.html", {"titulo": "Acceso denegado",
                                          "texto": "No tienes permiso para ver esta página."}, status=403)


def error_404(request, exception=None):
    return render(request, "error.html", {"titulo": "No encontrado",
                                          "texto": "La página o el registro no existe."}, status=404)
