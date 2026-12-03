"""Validación del CSV de carga masiva con lista blanca (HU-02).

Nivel 1: el archivo completo (extensión, tamaño, codificación, encabezados).
Nivel 2: cada registro (formato, rangos y reglas del MotorCalculo). Todo lo que no cumple se rechaza.
"""
import csv
import io
import re
from datetime import date

from django.conf import settings

from calificaciones import motor_calculo
from calificaciones.models import Instrumento

NEMOTECNICO = re.compile(r"^[A-Z0-9][A-Z0-9\-\.]{0,39}$")
INYECCION_CSV = ("=", "+", "-", "@", "\t", "\r")
MAX_FILAS = 20000


class ErrorArchivo(ValueError):
    pass


def encabezados(tipo):
    cols = list(motor_calculo.columnas())
    base = ["instrumento", "secuencia", "fecha_pago", "anio"]
    if tipo == "MONTOS":
        return base + ["dividendo"] + [f"m{c}" for c in cols]
    return base + [f"f{c}" for c in cols]


def neutralizar_celda(texto: str) -> str:
    """Evita inyección de fórmulas al abrir una exportación en Excel (OWASP CSV Injection)."""
    texto = str(texto)
    return "'" + texto if texto.startswith(INYECCION_CSV) else texto


def leer_archivo(archivo, tipo):
    """Nivel 1. Devuelve la lista de filas (dict) o lanza ErrorArchivo."""
    if not archivo.name.lower().endswith(".csv"):
        raise ErrorArchivo("Solo se aceptan archivos .csv")
    if archivo.size > settings.TAMANO_MAXIMO_CSV:
        raise ErrorArchivo("El archivo supera los 5 MB")
    try:
        texto = archivo.read().decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ErrorArchivo("El archivo debe estar en UTF-8") from e
    lector = csv.DictReader(io.StringIO(texto), delimiter=";")
    esperados = encabezados(tipo)
    if [h.strip().lower() for h in (lector.fieldnames or [])] != esperados:
        raise ErrorArchivo("Encabezados incorrectos. Se esperaba: " + ";".join(esperados))
    filas = []
    for fila in lector:
        if len(filas) >= MAX_FILAS:
            raise ErrorArchivo(f"El archivo supera el máximo de {MAX_FILAS} registros")
        filas.append(fila)
    if not filas:
        raise ErrorArchivo("El archivo no tiene registros")
    return filas


def validar_filas(filas, tipo):
    """Nivel 2. Devuelve (validos, errores). Cada error indica la fila y el motivo."""
    instrumentos = dict(Instrumento.objects.filter(inscrito=True).values_list("nemotecnico", "id"))
    metodo = "MONTO" if tipo == "MONTOS" else "FACTOR"
    prefijo = "m" if tipo == "MONTOS" else "f"
    validos, errores, vistas = [], [], set()
    with motor_calculo.reglas_en_memoria():
        for n, fila in enumerate(filas, start=2):          # fila 1 = encabezado
            _validar_fila(n, fila, tipo, metodo, prefijo, instrumentos, validos, errores, vistas)
    return validos, errores


def _validar_fila(n, fila, tipo, metodo, prefijo, instrumentos, validos, errores, vistas):
    if None in fila or any(v is None for v in fila.values()):
        errores.append((n, "", "Cantidad de columnas incorrecta"))
        return
    nemo = fila["instrumento"].strip()
    try:
        datos = _validar_campos(fila, nemo, instrumentos)
        dividendo = motor_calculo._decimal(fila["dividendo"], "dividendo") if tipo == "MONTOS" else None
        valores = {c: fila[f"{prefijo}{c}"] for c in motor_calculo.columnas()}
        resultado = motor_calculo.calcular(metodo, valores, dividendo, datos["fecha_pago"])
    except (ValueError, motor_calculo.ErrorCalculo) as e:
        errores.append((n, nemo[:60], str(e)))
        return
    llave = (nemo, datos["anio"], datos["secuencia"])
    if llave in vistas:
        errores.append((n, nemo, "Registro repetido en el archivo (mismo instrumento, año y secuencia)"))
        return
    vistas.add(llave)
    validos.append({
        "fila": n, "instrumento_id": instrumentos[nemo], "nemotecnico": nemo,
        "secuencia_evento": datos["secuencia"], "anio": datos["anio"],
        "fecha_pago": datos["fecha_pago"].isoformat(), "metodo": metodo,
        "dividendo": str(dividendo) if dividendo is not None else None,
        "factores": {str(c): str(f) for c, f in resultado.factores.items()},
        "montos": {str(c): (str(m) if m is not None else None) for c, m in resultado.montos.items()},
        "suma": str(resultado.suma),
    })


def _validar_campos(fila, nemo, instrumentos):
    if nemo.startswith(INYECCION_CSV):
        raise ValueError("El instrumento empieza con un carácter no permitido (posible fórmula)")
    if not NEMOTECNICO.fullmatch(nemo):
        raise ValueError("Código de instrumento con formato no permitido")
    if nemo not in instrumentos:
        raise ValueError("El instrumento no existe o no está inscrito")
    try:
        secuencia = int(fila["secuencia"])
    except ValueError as e:
        raise ValueError("La secuencia no es un número entero") from e
    if secuencia <= 10000:
        raise ValueError("La secuencia debe ser mayor a 10.000")
    try:
        fecha_pago = date.fromisoformat(fila["fecha_pago"].strip())
    except ValueError as e:
        raise ValueError("Fecha de pago vacía o con formato distinto de AAAA-MM-DD") from e
    try:
        anio = int(fila["anio"])
    except ValueError as e:
        raise ValueError("El año no es un número entero") from e
    if not 2000 <= anio <= 2100:
        raise ValueError("Año tributario fuera de rango")
    return {"secuencia": secuencia, "fecha_pago": fecha_pago, "anio": anio}
