"""Pruebas de seguridad: autenticación, doble factor, autorización por rol y corredora, y ataques comunes (OWASP)."""
from decimal import Decimal

import pyotp
import pytest
from django.conf import settings
from django.test import Client

from auditoria.models import OutboxAuditoria
from calificaciones.models import Calificacion
from cuentas.models import Usuario
from cuentas.seguridad import descifrar

from .conftest import CLAVE, crear_calificacion, entrar

pytestmark = [pytest.mark.django_db, pytest.mark.seguridad]


def test_s01_sin_sesion_redirige_al_login(client, usuarios):
    r = client.get("/calificaciones/")
    assert r.status_code == 302 and r.url.startswith("/ingresar/")


def test_s02_la_contrasena_sola_no_basta(client, usuarios):
    client.post("/ingresar/", {"correo": "analista@sur.cl", "clave": CLAVE})
    r = client.get("/calificaciones/")
    assert r.status_code == 302 and r.url == "/verificar/"


def test_s03_mensaje_generico_no_revela_si_el_correo_existe(client, usuarios):
    r1 = client.post("/ingresar/", {"correo": "noexiste@sur.cl", "clave": "x" * 12}, follow=True)
    r2 = client.post("/ingresar/", {"correo": "analista@sur.cl", "clave": "x" * 12}, follow=True)
    assert "Correo o contraseña incorrectos." in r1.content.decode()
    assert "Correo o contraseña incorrectos." in r2.content.decode()


@pytest.mark.borde
def test_s04_bloqueo_al_quinto_intento_fallido(client, usuarios):
    for _ in range(4):
        client.post("/ingresar/", {"correo": "corredor@sur.cl", "clave": "incorrecta12345"})
    assert not Usuario.objects.get(correo="corredor@sur.cl").bloqueado          # 4 intentos: aún no
    client.post("/ingresar/", {"correo": "corredor@sur.cl", "clave": "incorrecta12345"})
    assert Usuario.objects.get(correo="corredor@sur.cl").bloqueado              # 5 intentos: bloqueado
    r = client.post("/ingresar/", {"correo": "corredor@sur.cl", "clave": CLAVE}, follow=True)
    assert "Cuenta bloqueada" in r.content.decode()
    assert OutboxAuditoria.objects.filter(evento__accion="CUENTA_BLOQUEADA").exists()


def test_s05_codigo_totp_incorrecto_cuenta_como_intento(client, usuarios):
    client.post("/ingresar/", {"correo": "analista@sur.cl", "clave": CLAVE})
    client.get("/verificar/")
    for _ in range(5):
        client.post("/verificar/", {"codigo": "000000"})
    assert Usuario.objects.get(correo="analista@sur.cl").bloqueado


def test_s06_secreto_totp_cifrado_y_clave_con_argon2(client, usuarios):
    u = usuarios["analista"]
    entrar(client, u)
    u.refresh_from_db()
    assert u.password.startswith("argon2")
    assert u.secreto_totp.startswith("gAAAA")                      # token Fernet, no el secreto en claro
    assert len(descifrar(u.secreto_totp)) == 32 and pyotp.TOTP(descifrar(u.secreto_totp)).now()


def test_s07_idor_corredora_ajena_responde_404(client, usuarios, instrumento):
    ajena = crear_calificacion(usuarios["analista"], instrumento)
    entrar(client, usuarios["norte"])
    for url in (f"/calificaciones/{ajena.pk}/", f"/calificaciones/{ajena.pk}/editar/", f"/calificaciones/{ajena.pk}/eliminar/"):
        assert client.get(url).status_code == 404
    assert client.post(f"/calificaciones/{ajena.pk}/eliminar/").status_code == 404
    ajena.refresh_from_db()
    assert not ajena.eliminada


def test_s08_calificacion_de_la_bolsa_no_se_edita_ni_elimina(client, usuarios, instrumento, bolsa):
    c = crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    entrar(client, usuarios["analista"])
    client.post(f"/calificaciones/{c.pk}/eliminar/")
    client.post(f"/calificaciones/{c.pk}/editar/", {"instrumento": instrumento.pk})
    c.refresh_from_db()
    assert not c.eliminada and c.suma_factores() == Decimal("0.8")


@pytest.mark.parametrize("rol,url,esperado", [
    ("admin", "/calificaciones/", 403),          # segregación de funciones
    ("auditor", "/calificaciones/nueva/", 403),  # el auditor solo lee
    ("corredor", "/usuarios/", 403),
    ("analista", "/auditoria/", 403),
    ("auditor", "/auditoria/", 200),
    ("admin", "/usuarios/", 200),
])
def test_s09_matriz_de_roles(client, usuarios, rol, url, esperado):
    entrar(client, usuarios[rol])
    assert client.get(url).status_code == esperado


def test_s10_xss_el_texto_se_escapa(client, usuarios, instrumento):
    c = crear_calificacion(usuarios["analista"], instrumento)
    Calificacion.objects.filter(pk=c.pk).update(descripcion="<script>alert(1)</script>")
    entrar(client, usuarios["analista"])
    html = client.get(f"/calificaciones/{c.pk}/").content.decode()
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_s11_csrf_post_sin_token_se_rechaza(usuarios, instrumento):
    c = crear_calificacion(usuarios["analista"], instrumento)
    cliente = Client(enforce_csrf_checks=True)
    cliente.force_login(usuarios["analista"])
    sesion = cliente.session
    sesion["doble_factor_ok"] = True
    sesion.save()
    assert cliente.post(f"/calificaciones/{c.pk}/eliminar/").status_code == 403


def test_s12_cabeceras_de_seguridad(client, usuarios):
    r = client.get("/ingresar/")
    assert "default-src 'self'" in r["Content-Security-Policy"]
    assert r["X-Frame-Options"] == "DENY"
    assert r["X-Content-Type-Options"] == "nosniff"


def test_s13_politica_de_contrasenas(client, usuarios):
    entrar(client, usuarios["admin"])
    datos = {"nombre": "Nuevo", "correo": "nuevo@sur.cl", "rol": usuarios["analista"].rol.pk,
             "corredor": usuarios["analista"].corredor.pk}
    corta = client.post("/usuarios/nuevo/", dict(datos, clave="Corta#2026"))
    comun = client.post("/usuarios/nuevo/", dict(datos, clave="password1234"))
    assert "al menos 12" in corta.content.decode() or "12 caracteres" in corta.content.decode()
    assert "demasiado común" in comun.content.decode() or "común" in comun.content.decode()
    assert not Usuario.objects.filter(correo="nuevo@sur.cl").exists()


def test_s14_sesion_expira_por_inactividad():
    assert settings.SESSION_COOKIE_AGE == 900 and settings.SESSION_SAVE_EVERY_REQUEST
    assert settings.SESSION_COOKIE_HTTPONLY and settings.SESSION_COOKIE_SAMESITE == "Strict"
    assert settings.CSRF_COOKIE_HTTPONLY          # hallazgo de OWASP ZAP corregido


def test_s15_inyeccion_sql_en_filtro_se_trata_como_texto(client, usuarios, instrumento):
    crear_calificacion(usuarios["analista"], instrumento)
    entrar(client, usuarios["analista"])
    r = client.get("/calificaciones/", {"instrumento": "' OR 1=1 --", "anio": 2026})
    assert r.status_code == 200 and "0 resultados" in r.content.decode()
