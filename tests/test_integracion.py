"""Pruebas de integración: PostgreSQL (restricciones, disparador, RN-01), servicios y MongoDB (outbox)."""
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from pymongo.errors import ServerSelectionTimeoutError

from auditoria import servicio as auditoria
from auditoria.models import OutboxAuditoria
from calificaciones import motor_calculo, servicio
from calificaciones.models import Calificacion
from carga import servicio as carga_servicio
from carga.models import CargaMasiva

from .conftest import crear_calificacion

pytestmark = [pytest.mark.django_db(transaction=True), pytest.mark.integracion]


def test_i01_disparador_rechaza_suma_mayor_a_1_aunque_se_escriba_directo_en_la_base(usuarios, instrumento):
    c = crear_calificacion(usuarios["analista"], instrumento)
    with pytest.raises(Exception, match="supera 1"):
        with transaction.atomic(), connection.cursor() as cur:
            cur.execute("INSERT INTO valor_tributario (calificacion_id, columna, factor) VALUES (%s, 12, 0.5)", [c.pk])


@pytest.mark.borde
def test_i02_check_de_la_base_rechaza_secuencia_10000(usuarios, instrumento):
    with pytest.raises(IntegrityError, match="ck_secuencia_mayor_10000"):
        with transaction.atomic():
            Calificacion.objects.create(instrumento=instrumento, anio=2026, secuencia_evento=10000,
                                        fecha_pago="2026-01-01", origen="MANUAL", metodo="FACTOR")


def test_i03_llave_unica_una_de_la_bolsa_y_una_por_corredora(usuarios, instrumento, bolsa):
    crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    crear_calificacion(usuarios["analista"], instrumento)          # misma llave, otra "corredora": se permite
    crear_calificacion(usuarios["norte"], instrumento)
    with pytest.raises(IntegrityError, match="uq_calificacion"):   # Bolsa duplicada: NULLS NOT DISTINCT
        crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    with pytest.raises(IntegrityError, match="uq_calificacion"):   # misma corredora duplicada
        crear_calificacion(usuarios["corredor"], instrumento)


def test_i04_rn01_la_propia_prevalece_y_la_bolsa_sigue_para_las_demas(usuarios, instrumento, bolsa):
    de_bolsa = crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    propia = crear_calificacion(usuarios["analista"], instrumento, factores={8: "0.7"})
    vista_sur = set(Calificacion.objects.visibles_para(usuarios["analista"]).con_precedencia(usuarios["analista"]))
    vista_norte = set(Calificacion.objects.visibles_para(usuarios["norte"]).con_precedencia(usuarios["norte"]))
    assert vista_sur == {propia}
    assert vista_norte == {de_bolsa}
    de_bolsa.refresh_from_db()
    assert de_bolsa.suma_factores() == Decimal("0.8")             # la de la Bolsa no cambió


def test_i05_modificar_guarda_version_y_auditoria_con_valor_anterior(usuarios, instrumento):
    c = crear_calificacion(usuarios["analista"], instrumento)
    r = motor_calculo.calcular("FACTOR", {8: "0.9"}, Decimal(1000))
    servicio.modificar(c, {"descripcion": "corregida"}, r, usuarios["analista"])
    assert list(c.versiones.values_list("numero", "vigente")) == [(2, True), (1, False)]
    evento = OutboxAuditoria.objects.filter(evento__accion="MODIFICAR").get().evento
    assert evento["valor_anterior"]["valores"]["8"]["factor"] == "0.50000000"
    assert evento["valor_nuevo"]["valores"]["8"]["factor"] == "0.90000000"


def test_i06_eliminacion_logica(usuarios, instrumento):
    c = crear_calificacion(usuarios["analista"], instrumento)
    servicio.eliminar(c, usuarios["analista"])
    assert Calificacion.objects.filter(pk=c.pk).exists()
    assert not Calificacion.objects.visibles_para(usuarios["analista"]).filter(pk=c.pk).exists()


def test_i07_bolsa_es_solo_lectura_en_la_capa_de_negocio(usuarios, instrumento, bolsa):
    c = crear_calificacion(bolsa, instrumento, origen="SISTEMA")
    with pytest.raises(PermissionError):
        servicio.eliminar(c, usuarios["analista"])


def test_i08_carga_confirmada_crea_o_actualiza_en_una_transaccion(usuarios, instrumento):
    existente = crear_calificacion(usuarios["analista"], instrumento, secuencia=50001)
    fila = lambda sec, f: {"fila": 2, "instrumento_id": instrumento.pk, "nemotecnico": "ACC-001", "secuencia_evento": sec,
                           "anio": 2026, "fecha_pago": "2026-07-10", "metodo": "FACTOR", "dividendo": None,
                           "factores": {"8": f}, "montos": {"8": None}, "suma": f}
    carga = CargaMasiva.objects.create(tipo="FACTORES", nombre_archivo="x.csv", usuario=usuarios["analista"],
                                       registros_validos=[fila(50001, "0.4"), fila(50002, "0.6")], total_registros=2)
    assert carga_servicio.confirmar(carga, usuarios["analista"]) == (1, 1)
    existente.refresh_from_db()
    assert existente.origen == "CARGA_ARCHIVO" and existente.suma_factores() == Decimal("0.4")
    assert OutboxAuditoria.objects.filter(evento__accion="CARGA_MASIVA").count() == 1


def test_i09_carga_con_dato_invalido_no_aplica_nada(usuarios, instrumento):
    """Atomicidad: si un registro rompe la regla en la base, se revierte toda la carga."""
    malo = {"fila": 3, "instrumento_id": instrumento.pk, "nemotecnico": "ACC-001", "secuencia_evento": 50009,
            "anio": 2026, "fecha_pago": "2026-07-10", "metodo": "FACTOR", "dividendo": None,
            "factores": {"8": "0.9", "9": "0.9"}, "montos": {}, "suma": "1.8"}   # saltó la validación
    bueno = dict(malo, secuencia_evento=50008, factores={"8": "0.5"}, suma="0.5")
    carga = CargaMasiva.objects.create(tipo="FACTORES", nombre_archivo="x.csv", usuario=usuarios["analista"],
                                       registros_validos=[bueno, malo], total_registros=2)
    with pytest.raises(Exception, match="supera 1"):  # noqa: B017 - error del disparador de PostgreSQL
        carga_servicio.confirmar(carga, usuarios["analista"])
    assert not Calificacion.objects.filter(secuencia_evento__in=[50008, 50009]).exists()


def test_i10_outbox_envia_a_mongodb_y_no_duplica(usuarios, instrumento, mongo_simulado):
    c = crear_calificacion(usuarios["analista"], instrumento)
    assert auditoria.enviar_pendientes() == 1
    assert auditoria.enviar_pendientes() == 0
    assert mongo_simulado.count_documents({"calificacion_id": c.pk, "accion": "CREAR"}) == 1
    assert not OutboxAuditoria.objects.filter(enviado=False).exists()


def test_i11_si_mongodb_esta_caido_el_evento_espera_y_no_se_pierde(usuarios, instrumento, monkeypatch, mongo_simulado):
    crear_calificacion(usuarios["analista"], instrumento)

    def caido(*a, **k):
        raise ServerSelectionTimeoutError("sin conexión")
    monkeypatch.setattr(type(mongo_simulado), "insert_many", caido)
    assert auditoria.enviar_pendientes() == 0
    assert OutboxAuditoria.objects.filter(enviado=False).count() == 1
    monkeypatch.undo()
