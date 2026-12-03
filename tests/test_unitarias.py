"""Pruebas unitarias: MotorCalculo y validación del CSV (reglas aisladas). Incluye valores límite."""
from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from calificaciones import motor_calculo as mc
from calificaciones.models import Instrumento, ReglaTributaria
from carga import validacion as v

pytestmark = pytest.mark.django_db


# ---------------- MotorCalculo: por factor ----------------
@pytest.mark.unitaria
@pytest.mark.borde
def test_u01_suma_exactamente_1_es_valida():
    r = mc.calcular("FACTOR", {8: "0.5", 9: "0.25", 10: "0.25"}, Decimal(100))
    assert r.suma == Decimal("1")


@pytest.mark.unitaria
@pytest.mark.borde
def test_u02_suma_1_00000001_se_rechaza():
    with pytest.raises(mc.ErrorCalculo, match="no puede ser mayor"):
        mc.calcular("FACTOR", {8: "0.5", 9: "0.50000001"}, Decimal(100))


@pytest.mark.unitaria
@pytest.mark.borde
def test_u03_ocho_decimales_si_nueve_no():
    assert mc.calcular("FACTOR", {8: "0.12345678"}, None).suma == Decimal("0.12345678")
    with pytest.raises(mc.ErrorCalculo, match="8 decimales"):
        mc.calcular("FACTOR", {8: "0.123456789"}, None)


@pytest.mark.unitaria
@pytest.mark.borde
def test_u04_factor_negativo_o_mayor_a_1():
    with pytest.raises(mc.ErrorCalculo, match="entre 0 y 1"):
        mc.calcular("FACTOR", {8: "-0.1"}, None)
    with pytest.raises(mc.ErrorCalculo, match="entre 0 y 1"):
        mc.calcular("FACTOR", {8: "1.5"}, None)


@pytest.mark.unitaria
def test_u05_texto_no_numerico():
    with pytest.raises(mc.ErrorCalculo, match="no es un número"):
        mc.calcular("FACTOR", {8: "abc"}, None)
    with pytest.raises(mc.ErrorCalculo, match="no es un número"):
        mc.calcular("FACTOR", {8: "NaN"}, None)


@pytest.mark.unitaria
def test_u06_monto_calculado_desde_factor():
    r = mc.calcular("FACTOR", {8: "0.6"}, Decimal("1500"))
    assert r.montos[8] == Decimal("900.0000")


# ---------------- MotorCalculo: por monto ----------------
@pytest.mark.unitaria
def test_u07_por_monto_redondea_a_8_decimales():
    r = mc.calcular("MONTO", {8: "111.1111", 9: "111.1111", 10: "111.1111"}, Decimal("333.3333"))
    assert r.factores[8] == Decimal("0.33333333")      # 111,1111 / 333,3333 = 0,333333300…
    assert r.suma == Decimal("0.99999999")


@pytest.mark.unitaria
@pytest.mark.borde
def test_u08_por_monto_con_dividendo_cero():
    with pytest.raises(mc.ErrorCalculo, match="dividendo debe ser mayor a 0"):
        mc.calcular("MONTO", {8: "100"}, Decimal(0))


@pytest.mark.unitaria
def test_u09_montos_que_superan_el_dividendo():
    with pytest.raises(mc.ErrorCalculo, match="no puede ser mayor"):
        mc.calcular("MONTO", {8: "600", 9: "500"}, Decimal(1000))


@pytest.mark.unitaria
def test_u10_regla_tributaria_vigente_cambia_el_calculo():
    """Un cambio normativo (8 → 6 decimales) se aplica desde su fecha, sin reprogramar."""
    ReglaTributaria.objects.filter(clave="DECIMALES_FACTOR").update(vigente_hasta=date(2027, 1, 1))
    ReglaTributaria.objects.create(clave="DECIMALES_FACTOR", valor="6", vigente_desde=date(2027, 1, 1))
    assert mc.calcular("FACTOR", {8: "0.12345678"}, None, date(2026, 12, 31))
    with pytest.raises(mc.ErrorCalculo, match="6 decimales"):
        mc.calcular("FACTOR", {8: "0.12345678"}, None, date(2027, 2, 1))


# ---------------- Validación del CSV ----------------
def _csv(texto, nombre="carga.csv"):
    return SimpleUploadedFile(nombre, texto.encode("utf-8"))


ENC = "instrumento;secuencia;fecha_pago;anio;f8;f9;f10;f11;f12;f13;f14;f15;f16;f17;f18;f19\n"


def _fila(nemo="ACC-001", sec="50001", fecha="2026-07-10", anio="2026", f8="0.5"):
    return f"{nemo};{sec};{fecha};{anio};{f8};0;0;0;0;0;0;0;0;0;0;0\n"


@pytest.fixture
def instrumentos(db):
    for n in ("ACC-001", "ACC-002"):
        Instrumento.objects.create(nemotecnico=n, nombre=n, mercado="ACCIONES")


@pytest.mark.unitaria
@pytest.mark.parametrize("archivo,mensaje", [
    (lambda: _csv(ENC + _fila(), "carga.xlsx"), "Solo se aceptan archivos .csv"),
    (lambda: _csv("a;b\n1;2\n"), "Encabezados incorrectos"),
    (lambda: _csv(ENC), "no tiene registros"),
    (lambda: SimpleUploadedFile("c.csv", (ENC + _fila()).encode("latin-1") + "ñ".encode("latin-1")), "UTF-8"),
])
def test_u11_validacion_del_archivo(archivo, mensaje):
    with pytest.raises(v.ErrorArchivo, match=mensaje):
        v.leer_archivo(archivo(), "FACTORES")


@pytest.mark.unitaria
@pytest.mark.borde
def test_u12_archivo_de_5mb_mas_1_byte(settings):
    grande = SimpleUploadedFile("g.csv", b"x" * (settings.TAMANO_MAXIMO_CSV + 1))
    with pytest.raises(v.ErrorArchivo, match="5 MB"):
        v.leer_archivo(grande, "FACTORES")


@pytest.mark.unitaria
@pytest.mark.borde
def test_u13_cada_error_indica_fila_y_motivo(instrumentos):
    filas = v.leer_archivo(_csv(ENC + _fila() + _fila(sec="10000") + _fila(sec="10001", nemo="ACC-002")
                                + _fila(fecha="") + _fila(nemo="=CMD|'/C calc'!A0", sec="50003")
                                + _fila(nemo="ACC-999", sec="50004") + _fila(sec="50001")), "FACTORES")
    validos, errores = v.validar_filas(filas, "FACTORES")
    motivos = {fila: motivo for fila, _, motivo in errores}
    assert [r["fila"] for r in validos] == [2, 4]                       # 10.001 es válido (límite)
    assert "mayor a 10.000" in motivos[3]                                # 10.000 no es válido (límite)
    assert "Fecha de pago" in motivos[5]
    assert "posible fórmula" in motivos[6]
    assert "no existe" in motivos[7]
    assert "repetido" in motivos[8]


@pytest.mark.unitaria
def test_u14_fila_con_columnas_faltantes(instrumentos):
    filas = v.leer_archivo(_csv(ENC + "ACC-001;50001;2026-07-10\n"), "FACTORES")
    _, errores = v.validar_filas(filas, "FACTORES")
    assert errores[0][2] == "Cantidad de columnas incorrecta"


@pytest.mark.unitaria
def test_u15_neutraliza_formulas_al_exportar():
    assert v.neutralizar_celda("=SUMA(A1)") == "'=SUMA(A1)"
    assert v.neutralizar_celda("@cmd") == "'@cmd"
    assert v.neutralizar_celda("ACC-001") == "ACC-001"
