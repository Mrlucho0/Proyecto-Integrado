"""Confirmación de la carga masiva: todo o nada, en una sola transacción con su auditoría."""
from datetime import date
from decimal import Decimal

from django.db import transaction

from auditoria.models import OutboxAuditoria
from auditoria.servicio import evento, registrar
from calificaciones import servicio as calificaciones
from calificaciones.models import Calificacion, ValorTributario, VersionCalificacion
from calificaciones.motor_calculo import Resultado


def _resultado(r):
    return Resultado(factores={int(c): Decimal(f) for c, f in r["factores"].items()},
                     montos={int(c): (Decimal(m) if m is not None else None) for c, m in r["montos"].items()},
                     suma=Decimal(r["suma"]))


def _datos(r):
    return {"instrumento_id": r["instrumento_id"], "secuencia_evento": r["secuencia_evento"], "anio": r["anio"],
            "fecha_pago": date.fromisoformat(r["fecha_pago"]), "metodo": r["metodo"],
            "dividendo": Decimal(r["dividendo"]) if r["dividendo"] else None}


def _instantanea(r):
    return {"instrumento": r["nemotecnico"], "secuencia_evento": r["secuencia_evento"], "anio": r["anio"],
            "fecha_pago": r["fecha_pago"], "dividendo": r["dividendo"], "metodo": r["metodo"], "origen": "CARGA_ARCHIVO",
            "valores": {c: {"monto": r["montos"].get(c), "factor": f"{Decimal(f):.8f}"}
                        for c, f in r["factores"].items() if Decimal(f) or r["montos"].get(c)}}


def _crear_en_bloque(filas, carga, usuario, request):
    """Inserción por lotes (bulk): misma validación, versión y auditoría que una por una, en pocas consultas.

    Optimización tras la prueba de volumen: 10.000 registros pasaron de 76 s a pocos segundos.
    """
    if not filas:
        return 0
    nuevas = Calificacion.objects.bulk_create(
        [Calificacion(**_datos(r), corredor_id=usuario.corredor_id, origen="CARGA_ARCHIVO", carga=carga) for r in filas],
        batch_size=2000)
    valores, versiones, eventos = [], [], []
    for c, r in zip(nuevas, filas, strict=True):
        res = _resultado(r)
        valores += [ValorTributario(calificacion=c, columna=col, factor=f, monto=res.montos.get(col))
                    for col, f in res.factores.items() if f or res.montos.get(col)]
        foto = _instantanea(r)
        versiones.append(VersionCalificacion(calificacion=c, numero=1, anio_tributario=c.anio, vigente=True, datos=foto))
        eventos.append(OutboxAuditoria(evento=evento("CREAR", request, usuario=usuario, calificacion_id=c.pk,
                                                     ingreso="CARGA_ARCHIVO", valor_nuevo=foto)))
    ValorTributario.objects.bulk_create(valores, batch_size=5000)
    VersionCalificacion.objects.bulk_create(versiones, batch_size=5000)
    OutboxAuditoria.objects.bulk_create(eventos, batch_size=5000)
    return len(nuevas)


@transaction.atomic
def confirmar(carga, usuario, request=None):
    """Cada registro válido actualiza la calificación de la corredora si ya existe o la crea (BPMN, RN-01)."""
    existentes = {(c.instrumento_id, c.anio, c.secuencia_evento): c for c in
                  Calificacion.objects.select_for_update().filter(corredor_id=usuario.corredor_id, eliminada=False)
                  .select_related("instrumento").prefetch_related("valores")}
    nuevos, actualizadas = [], 0
    for r in carga.registros_validos:
        existente = existentes.get((r["instrumento_id"], r["anio"], r["secuencia_evento"]))
        if existente:     # pocas: se actualizan una a una, guardando el valor anterior en la auditoría
            calificaciones.modificar(existente, _datos(r), _resultado(r), usuario, origen="CARGA_ARCHIVO",
                                     carga=carga, request=request)
            actualizadas += 1
        else:
            nuevos.append(r)
    creadas = _crear_en_bloque(nuevos, carga, usuario, request)
    carga.estado, carga.creadas, carga.actualizadas = "CONFIRMADA", creadas, actualizadas
    carga.registros_validos = []
    carga.save(update_fields=["estado", "creadas", "actualizadas", "registros_validos"])
    registrar("CARGA_MASIVA", request, usuario=usuario, ingreso="CARGA_ARCHIVO",
              detalle=f"{carga.nombre_archivo}: {creadas} creadas, {actualizadas} actualizadas, "
                      f"{carga.errores.count()} con error (carga {carga.pk})")
    return creadas, actualizadas
