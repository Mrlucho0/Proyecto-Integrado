import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.db.utils import DatabaseError

from auditoria.servicio import enviar_pendientes

log = logging.getLogger("auditoria")


class Command(BaseCommand):
    help = "Envía a MongoDB los eventos de auditoría pendientes (patrón outbox)."

    def add_arguments(self, parser):
        parser.add_argument("--continuo", action="store_true", help="Queda revisando cada 5 segundos")

    def handle(self, *args, **opciones):
        while True:
            try:
                enviados = enviar_pendientes()
                if enviados:
                    self.stdout.write(f"Enviados {enviados} eventos a MongoDB")
            except DatabaseError as error:          # PostgreSQL caído: se reintenta, no se pierde nada
                log.warning("PostgreSQL no disponible, se reintenta: %s", error.__class__.__name__)
                close_old_connections()
            if not opciones["continuo"]:
                break
            time.sleep(5)
