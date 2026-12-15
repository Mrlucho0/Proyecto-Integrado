"""Registro y consulta del log de auditoría (HU-05)."""
import logging
from datetime import datetime

from django.db import transaction
from django.utils import timezone
from pymongo import DESCENDING
from pymongo.errors import PyMongoError, ServerSelectionTimeoutError

from .models import OutboxAuditoria
from .mongo import coleccion

log = logging.getLogger("auditoria")


def _ip(request):
    if request is None:
        return None
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR")
    return reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR")


def evento(accion, request=None, usuario=None, calificacion_id=None, detalle="",
           valor_anterior=None, valor_nuevo=None, ingreso=None):
    """Arma el documento del evento de auditoría."""
    usuario = usuario or (request.user if request is not None and request.user.is_authenticated else None)
    return {
        "fecha_hora": timezone.now().isoformat(),
        "accion": accion,
        "ingreso": ingreso,
        "usuario_id": usuario.pk if usuario else None,
        "usuario_correo": usuario.correo if usuario else None,
        "calificacion_id": calificacion_id,
        "detalle": detalle,
        "valor_anterior": valor_anterior,
        "valor_nuevo": valor_nuevo,
        "ip": _ip(request),
    }


def registrar(accion, request=None, **datos):
    """Deja el evento en el outbox, dentro de la transacción en curso."""
    e = evento(accion, request, **datos)
    OutboxAuditoria.objects.create(evento=e)
    log.info("auditoria %s usuario=%s calificacion=%s", accion, e["usuario_correo"], e["calificacion_id"])


def enviar_pendientes(lote=500) -> int:
    """Copia a MongoDB los eventos pendientes. Devuelve cuántos envió."""
    enviados = 0
    with transaction.atomic():
        pendientes = list(OutboxAuditoria.objects.select_for_update(skip_locked=True)
                          .filter(enviado=False).order_by("id")[:lote])
        if not pendientes:
            return 0
        documentos = []
        for p in pendientes:
            doc = dict(p.evento)
            doc["fecha_hora"] = datetime.fromisoformat(doc["fecha_hora"])
            doc["outbox_id"] = p.id          # evita duplicar si el envío se reintenta
            documentos.append(doc)
        try:
            coleccion().insert_many(documentos, ordered=False)
        except PyMongoError as error:
            # Si un documento ya existía (reintento), el índice único outbox_id lo rechaza: se da por enviado.
            if "E11000" not in str(error):
                # El detalle solo se anota si no se encontró el servidor: nombra equipos, nunca la contraseña.
                detalle = str(error)[:400] if isinstance(error, ServerSelectionTimeoutError) else ""
                log.warning("MongoDB no disponible, los eventos quedan pendientes: %s %s",
                            error.__class__.__name__, detalle)
                return 0
        OutboxAuditoria.objects.filter(id__in=[p.id for p in pendientes]).update(enviado=True)
        enviados = len(pendientes)
    return enviados


def consultar(accion=None, correo=None, calificacion_id=None, limite=200):
    filtro = {}
    if accion:
        filtro["accion"] = accion
    if correo:
        filtro["usuario_correo"] = {"$regex": "^" + _escapar_regex(correo), "$options": "i"}
    if calificacion_id is not None:
        filtro["calificacion_id"] = calificacion_id
    return list(coleccion().find(filtro, {"_id": 0}).sort("fecha_hora", DESCENDING).limit(limite))


def _escapar_regex(texto):
    """Evita inyección en la consulta: el texto del usuario se trata como literal."""
    import re
    return re.escape(texto[:120])
