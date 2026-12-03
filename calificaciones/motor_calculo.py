"""MotorCalculo: reglas de cálculo de factores (HU-03), separadas de los datos y de las vistas.

Patrón Strategy: cada método de ingreso (por monto o por factor) es una estrategia con la
misma interfaz, así se puede agregar otro método sin tocar el resto del sistema.
"""
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.db.models import Q

from .models import ReglaTributaria

DEFECTOS = {"DECIMALES_FACTOR": "8", "COLUMNA_INICIAL": "8", "COLUMNA_FINAL": "19", "SUMA_MAXIMA": "1"}


_cache = threading.local()


@contextmanager
def reglas_en_memoria():
    """Carga las reglas una sola vez para una operación masiva (p. ej. un CSV de 10.000 filas).

    Sin esto, cada fila consultaba la base 4 veces: se detectó en la prueba de volumen (RNF-10).
    """
    _cache.reglas = list(ReglaTributaria.objects.all())
    try:
        yield
    finally:
        _cache.reglas = None


def regla(clave: str, fecha: date | None = None) -> str:
    """Valor vigente de una regla tributaria a una fecha (por defecto, hoy)."""
    fecha = fecha or date.today()
    en_memoria = getattr(_cache, "reglas", None)
    if en_memoria is not None:
        candidatas = [r for r in en_memoria if r.clave == clave and r.vigente_desde <= fecha
                      and (r.vigente_hasta is None or r.vigente_hasta > fecha)]
        vigente = max(candidatas, key=lambda r: r.vigente_desde, default=None)
    else:
        vigente = (ReglaTributaria.objects.filter(clave=clave, vigente_desde__lte=fecha)
                   .filter(Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gt=fecha))
                   .order_by("-vigente_desde").first())
    return vigente.valor if vigente else DEFECTOS[clave]


def columnas(fecha=None) -> range:
    return range(int(regla("COLUMNA_INICIAL", fecha)), int(regla("COLUMNA_FINAL", fecha)) + 1)


class ErrorCalculo(ValueError):
    pass


@dataclass
class Resultado:
    factores: dict            # {columna: Decimal}
    montos: dict              # {columna: Decimal | None}
    suma: Decimal


def _decimal(valor, campo):
    try:
        d = Decimal(str(valor).strip().replace(",", ".")) if str(valor).strip() != "" else Decimal(0)
    except InvalidOperation as e:
        raise ErrorCalculo(f"{campo}: no es un número") from e
    if not d.is_finite():
        raise ErrorCalculo(f"{campo}: no es un número")
    return d


class Estrategia:
    def calcular(self, valores: dict, dividendo, fecha=None) -> Resultado:
        raise NotImplementedError

    @staticmethod
    def validar(factores: dict, fecha=None) -> Decimal:
        decimales = int(regla("DECIMALES_FACTOR", fecha))
        maximo = Decimal(regla("SUMA_MAXIMA", fecha))
        for col, f in factores.items():
            if f < 0 or f > 1:
                raise ErrorCalculo(f"Columna {col}: el factor debe estar entre 0 y 1")
            if f.as_tuple().exponent < -decimales:
                raise ErrorCalculo(f"Columna {col}: el factor admite máximo {decimales} decimales")
        suma = sum(factores.values(), Decimal(0))
        if suma > maximo:
            raise ErrorCalculo(f"La suma de factores es {suma} y no puede ser mayor a {maximo}")
        return suma


class PorFactor(Estrategia):
    """El usuario ingresa los factores directamente."""

    def calcular(self, valores, dividendo, fecha=None):
        factores = {c: _decimal(valores.get(c, ""), f"Columna {c}") for c in columnas(fecha)}
        suma = self.validar(factores, fecha)
        montos = {c: (dividendo * f).quantize(Decimal("0.0001"), ROUND_HALF_UP) if dividendo else None
                  for c, f in factores.items()}
        return Resultado(factores, montos, suma)


class PorMonto(Estrategia):
    """El usuario ingresa montos; factor = monto de la columna / dividendo total, con 8 decimales."""

    def calcular(self, valores, dividendo, fecha=None):
        if not dividendo or dividendo <= 0:
            raise ErrorCalculo("Para calcular por monto, el dividendo debe ser mayor a 0")
        decimales = Decimal(1).scaleb(-int(regla("DECIMALES_FACTOR", fecha)))
        montos = {c: _decimal(valores.get(c, ""), f"Columna {c}") for c in columnas(fecha)}
        if any(m < 0 for m in montos.values()):
            raise ErrorCalculo("Los montos no pueden ser negativos")
        factores = {c: (m / dividendo).quantize(decimales, ROUND_HALF_UP) for c, m in montos.items()}
        suma = self.validar(factores, fecha)
        return Resultado(factores, montos, suma)


ESTRATEGIAS = {"FACTOR": PorFactor(), "MONTO": PorMonto()}


def calcular(metodo: str, valores: dict, dividendo, fecha=None) -> Resultado:
    if metodo not in ESTRATEGIAS:
        raise ErrorCalculo("Método de cálculo no válido")
    return ESTRATEGIAS[metodo].calcular(valores, dividendo, fecha)
