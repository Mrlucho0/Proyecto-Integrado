"""Carga datos ficticios para demostrar y probar el sistema. Nunca usar datos reales de clientes."""
import os
import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from calificaciones import motor_calculo, servicio
from calificaciones.models import Calificacion, Instrumento, ValorTributario, VersionCalificacion
from cuentas.models import Corredor, Rol, Usuario

# En un servidor público se define CLAVE_DEMO; la clave por defecto es solo para uso local.
CLAVE_LOCAL = "ClaveDemo#2026nuam"
CLAVE_DEMO = os.environ.get("CLAVE_DEMO") or CLAVE_LOCAL
USUARIOS = [
    ("Administración nuam", "admin@nuam.cl", Rol.ADMINISTRADOR, None),
    ("Auditoría nuam", "auditor@nuam.cl", Rol.AUDITOR, None),
    ("Ana Pérez", "analista@corredorasur.cl", Rol.ANALISTA, "Corredora Sur"),
    ("Carlos Rojas", "corredor@corredorasur.cl", Rol.CORREDOR, "Corredora Sur"),
    ("Pedro Díaz", "corredor@corredoranorte.cl", Rol.CORREDOR, "Corredora Norte"),
]


def factores_al_azar(rng):
    """Entre 1 y 4 columnas con factores que suman 1 o menos (8 decimales)."""
    n = rng.randint(1, 4)
    cortes = sorted(rng.random() for _ in range(n - 1))
    partes = [b - a for a, b in zip([0] + cortes, cortes + [1], strict=True)]
    total = Decimal(rng.choice(["1", "1", "0.95", "0.9"]))
    cols = rng.sample(range(8, 20), n)
    paso = Decimal("0.00000001")
    return {c: (Decimal(str(p)) * total).quantize(paso, rounding="ROUND_DOWN") for c, p in zip(cols, partes, strict=True)}


class Command(BaseCommand):
    help = "Crea corredoras, usuarios de cada rol, instrumentos y calificaciones de demostración."

    def add_arguments(self, parser):
        parser.add_argument("--volumen", type=int, default=0,
                            help="Calificaciones extra para pruebas de rendimiento (ej. 10000)")

    @transaction.atomic
    def handle(self, *args, **op):
        rng = random.Random(2026)  # noqa: S311  # nosec B311 - datos de demostración
        corredoras = {n: Corredor.objects.get_or_create(razon_social=n)[0] for n in ("Corredora Sur", "Corredora Norte")}
        for nombre, correo, rol, corr in USUARIOS:
            if not Usuario.objects.filter(correo=correo).exists():
                Usuario.objects.create_user(correo, nombre, Rol.objects.get(nombre=rol), CLAVE_DEMO,
                                            corredor=corredoras.get(corr))
        mercados = [("ACC", "ACCIONES", 30), ("CFI", "CFI", 10), ("FM", "FONDOS_MUTUOS", 10)]
        for pref, mercado, n in mercados:
            for i in range(1, n + 1):
                Instrumento.objects.get_or_create(nemotecnico=f"{pref}-{i:03d}",
                                                  defaults={"nombre": f"Instrumento {pref} {i:03d}", "mercado": mercado})
        if not Calificacion.objects.exists():
            self._base(rng, corredoras)
        if op["volumen"]:
            self._volumen(rng, op["volumen"])
        aviso = (f"Contraseña de los usuarios demo: {CLAVE_LOCAL} (cámbiela fuera de la demostración)."
                 if CLAVE_DEMO == CLAVE_LOCAL else "Contraseña tomada de la variable CLAVE_DEMO.")
        self.stdout.write(self.style.SUCCESS(
            f"Listo: {Calificacion.objects.count()} calificaciones, {Usuario.objects.count()} usuarios. {aviso}"))

    def _base(self, rng, corredoras):
        """Calificaciones de la Bolsa y algunas propias de cada corredora (unas coinciden: RN-01)."""
        bolsa = Usuario(corredor=None)
        sur = Usuario(corredor=corredoras["Corredora Sur"])
        norte = Usuario(corredor=corredoras["Corredora Norte"])
        instrumentos = list(Instrumento.objects.all())
        eventos = []
        for anio in (2025, 2026):
            for _ in range(30):
                inst = rng.choice(instrumentos)
                eventos.append((inst, anio, 10001 + len(eventos) * 7, date(anio, rng.randint(3, 11), rng.randint(1, 28))))
        for inst, anio, sec, fecha in eventos:
            self._crear(rng, bolsa, inst, anio, sec, fecha, "SISTEMA")
        for usuario, cuantos in ((sur, 8), (norte, 4)):
            for inst, anio, sec, fecha in rng.sample(eventos, cuantos):   # mismo evento que la Bolsa: RN-01
                self._crear(rng, usuario, inst, anio, sec, fecha, "MANUAL")
            for _ in range(cuantos):
                inst = rng.choice(instrumentos)
                self._crear(rng, usuario, inst, 2026, rng.randint(20000, 90000), date(2026, rng.randint(3, 11), 15),
                            rng.choice(["MANUAL", "CARGA_ARCHIVO"]))

    def _crear(self, rng, usuario, inst, anio, sec, fecha, origen):
        dividendo = Decimal(rng.randint(500, 250000)) / 100
        valores = {c: str(f) for c, f in factores_al_azar(rng).items()}
        resultado = motor_calculo.calcular("FACTOR", valores, dividendo, fecha)
        servicio.crear({"instrumento": inst, "anio": anio, "secuencia_evento": sec, "fecha_pago": fecha,
                        "dividendo": dividendo, "metodo": "FACTOR"}, resultado, usuario, origen=origen, auditar=False)

    def _volumen(self, rng, n):
        """Inserción masiva (bulk) para pruebas de rendimiento: calificaciones de la Bolsa del año 2024."""
        instrumentos = list(Instrumento.objects.all())
        inicio = (Calificacion.objects.order_by("-secuencia_evento").values_list("secuencia_evento", flat=True).first() or 10000) + 1
        lote = []
        for i in range(n):
            lote.append(Calificacion(instrumento=rng.choice(instrumentos), anio=2024, secuencia_evento=inicio + i,
                                     fecha_pago=date(2024, 1, 1) + timedelta(days=i % 330),
                                     dividendo=Decimal(rng.randint(500, 250000)) / 100, origen="SISTEMA", metodo="FACTOR"))
        creadas = Calificacion.objects.bulk_create(lote, batch_size=2000)
        valores, versiones = [], []
        for c in creadas:
            f = factores_al_azar(rng)
            valores += [ValorTributario(calificacion=c, columna=col, factor=v, monto=(c.dividendo * v).quantize(Decimal("0.0001")))
                        for col, v in f.items()]
            versiones.append(VersionCalificacion(calificacion=c, numero=1, anio_tributario=2024, vigente=True,
                                                 datos={"carga": "volumen de prueba"}))
        ValorTributario.objects.bulk_create(valores, batch_size=5000)
        VersionCalificacion.objects.bulk_create(versiones, batch_size=5000)
        self.stdout.write(f"Creadas {len(creadas)} calificaciones de volumen (año 2024)")
