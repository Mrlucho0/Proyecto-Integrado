from datetime import date
from decimal import Decimal

import mongomock
import pyotp
import pytest

from auditoria import mongo
from calificaciones import motor_calculo, servicio
from calificaciones.models import Instrumento
from cuentas.models import Corredor, Rol, Usuario
from cuentas.seguridad import descifrar, nuevo_secreto

CLAVE = "ClaveDePrueba#2026"


@pytest.fixture(autouse=True)
def mongo_simulado(monkeypatch):
    """MongoDB en memoria (mongomock) para que las pruebas no dependan del servidor."""
    cliente = mongomock.MongoClient()
    monkeypatch.setattr(mongo, "_cliente", cliente)
    cliente["auditoria"]["registro_auditoria"].create_index("outbox_id", unique=True)
    return cliente["auditoria"]["registro_auditoria"]


@pytest.fixture
def corredoras(db):
    return Corredor.objects.create(razon_social="Corredora Sur"), Corredor.objects.create(razon_social="Corredora Norte")


def _usuario(rol, correo, corredor=None):
    rol_obj = Rol.objects.get_or_create(nombre=rol, defaults={"permisos": "-"})[0]
    return Usuario.objects.create_user(correo, correo.split("@")[0], rol_obj, CLAVE, corredor=corredor)


@pytest.fixture
def usuarios(corredoras):
    sur, norte = corredoras
    return {
        "analista": _usuario(Rol.ANALISTA, "analista@sur.cl", sur),
        "corredor": _usuario(Rol.CORREDOR, "corredor@sur.cl", sur),
        "norte": _usuario(Rol.CORREDOR, "corredor@norte.cl", norte),
        "auditor": _usuario(Rol.AUDITOR, "auditor@nuam.cl"),
        "admin": _usuario(Rol.ADMINISTRADOR, "admin@nuam.cl"),
    }


@pytest.fixture
def instrumento(db):
    return Instrumento.objects.create(nemotecnico="ACC-001", nombre="Acción 1", mercado="ACCIONES")


def crear_calificacion(usuario, instrumento, secuencia=50001, factores=None, origen="MANUAL", anio=2026):
    factores = factores or {8: "0.5", 9: "0.3"}
    resultado = motor_calculo.calcular("FACTOR", factores, Decimal("1000"), date(anio, 6, 1))
    return servicio.crear({"instrumento": instrumento, "anio": anio, "secuencia_evento": secuencia,
                           "fecha_pago": date(anio, 6, 1), "dividendo": Decimal("1000"), "metodo": "FACTOR"},
                          resultado, usuario, origen=origen)


@pytest.fixture
def bolsa(db):
    return Usuario(corredor=None)   # emisor ficticio de calificaciones de la Bolsa (no se guarda)


def entrar(client, usuario):
    """Inicio de sesión completo: contraseña + código TOTP válido."""
    client.post("/ingresar/", {"correo": usuario.correo, "clave": CLAVE})
    usuario.refresh_from_db()
    if not usuario.secreto_totp:
        nuevo_secreto(usuario)
    codigo = pyotp.TOTP(descifrar(usuario.secreto_totp)).now()
    respuesta = client.post("/verificar/", {"codigo": codigo})
    assert respuesta.status_code == 302
    return client
