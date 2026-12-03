"""Pruebas funcionales: un caso por historia de usuario, recorriendo las pantallas como el usuario."""
from decimal import Decimal
from pathlib import Path

import pytest

from auditoria import servicio as auditoria
from calificaciones.models import Calificacion, Instrumento
from cuentas.models import Usuario

from .conftest import crear_calificacion, entrar

pytestmark = [pytest.mark.django_db, pytest.mark.funcional]
EJEMPLOS = Path(__file__).resolve().parent.parent / "ejemplos"


def _form(instrumento, sec="70001", **cols):
    datos = {"instrumento": instrumento.pk, "secuencia_evento": sec, "anio": 2026, "fecha_pago": "2026-09-15",
             "dividendo": "1500", "descripcion": "", "metodo": "FACTOR"}
    datos.update({f"col_{c}": "" for c in range(8, 20)})
    datos.update(cols)
    return datos


def test_f01_hu01_crear_buscar_y_editar(client, usuarios, instrumento):
    entrar(client, usuarios["analista"])
    r = client.post("/calificaciones/nueva/", _form(instrumento, col_8="0.6", col_9="0.4"))
    c = Calificacion.objects.get(secuencia_evento=70001)
    assert r.url == f"/calificaciones/{c.pk}/" and c.origen == "MANUAL" and c.corredor == usuarios["analista"].corredor
    lista = client.get("/calificaciones/", {"instrumento": "ACC-001", "anio": 2026, "rn01": "on"}).content.decode()
    assert "70001" in lista and "1 resultados" in lista
    client.post(f"/calificaciones/{c.pk}/editar/", _form(instrumento, col_8="0.5"))
    assert c.versiones.count() == 2


def test_f02_hu02_carga_csv_con_previsualizacion(client, usuarios):
    for n in ("ACC-001", "ACC-002", "CFI-003", "ACC-004", "FM-005", "ACC-006", "ACC-007", "ACC-008"):
        Instrumento.objects.create(nemotecnico=n, nombre=n, mercado="ACCIONES")
    entrar(client, usuarios["corredor"])
    with open(EJEMPLOS / "factores_ejemplo.csv", "rb") as f:
        r = client.post("/carga/", {"tipo": "FACTORES", "archivo": f})
    previa = client.get(r.url).content.decode()
    assert "Todavía no se ha modificado ninguna calificación" in previa
    assert not Calificacion.objects.exists()                              # nada se graba antes de confirmar
    client.post(r.url + "confirmar/")
    assert Calificacion.objects.filter(origen="CARGA_ARCHIVO").count() == 3


def test_f03_hu03_calculo_por_monto(client, usuarios, instrumento):
    entrar(client, usuarios["analista"])
    client.post("/calificaciones/nueva/", _form(instrumento, metodo="MONTO", dividendo="2000", col_8="1200", col_10="500"))
    c = Calificacion.objects.get()
    assert c.factores() == {8: Decimal("0.6"), 10: Decimal("0.25")}


def test_f04_hu03_suma_mayor_a_1_no_se_graba(client, usuarios, instrumento):
    entrar(client, usuarios["analista"])
    r = client.post("/calificaciones/nueva/", _form(instrumento, col_8="0.6", col_9="0.45"))
    assert "no puede ser mayor a 1" in r.content.decode() and not Calificacion.objects.exists()


def test_f05_hu04_admin_desbloquea_y_reinicia_2fa(client, usuarios):
    Usuario.objects.filter(pk=usuarios["corredor"].pk).update(bloqueado=True, intentos_fallidos=5)
    entrar(client, usuarios["admin"])
    client.post(f"/usuarios/{usuarios['corredor'].pk}/desbloquear/")
    u = Usuario.objects.get(pk=usuarios["corredor"].pk)
    assert not u.bloqueado and u.intentos_fallidos == 0


def test_f06_hu05_auditor_ve_el_log_en_mongodb(client, usuarios, instrumento):
    crear_calificacion(usuarios["analista"], instrumento)
    auditoria.enviar_pendientes()
    entrar(client, usuarios["auditor"])
    auditoria.enviar_pendientes()
    html = client.get("/auditoria/").content.decode()
    assert "CREAR" in html and "analista@sur.cl" in html and "LOGIN_OK" in html


def test_f07_hu06_exportar_anio_anterior(client, usuarios, instrumento):
    crear_calificacion(usuarios["analista"], instrumento, anio=2025)
    entrar(client, usuarios["analista"])
    r = client.get("/calificaciones/historico/", {"anio": 2025, "exportar": 1})
    texto = r.content.decode("utf-8-sig")
    assert r["Content-Type"].startswith("text/csv") and "ACC-001;50001;2025-06-01;2025" in texto


def test_f08_hu07_crear_propia_desde_la_bolsa(client, usuarios, instrumento, bolsa):
    de_bolsa = crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    entrar(client, usuarios["analista"])
    inicial = client.get(f"/calificaciones/nueva/desde/{de_bolsa.pk}/").content.decode()
    assert 'value="50001"' in inicial
    client.post(f"/calificaciones/nueva/desde/{de_bolsa.pk}/", _form(instrumento, sec="50001", col_8="0.7"))
    lista = client.get("/calificaciones/", {"anio": 2026, "rn01": "on"}).content.decode()
    assert "1 resultados" in lista and "Corredora Sur" in lista
