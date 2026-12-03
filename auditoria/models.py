from django.db import models


class OutboxAuditoria(models.Model):
    """Patrón outbox: el evento se guarda en PostgreSQL en la misma transacción que el cambio.

    Un proceso aparte (comando enviar_auditoria) lo copia a MongoDB y lo marca como enviado.
    Si MongoDB no está disponible, el evento espera aquí y no se pierde.
    """
    evento = models.JSONField()
    creado_en = models.DateTimeField(auto_now_add=True)
    enviado = models.BooleanField(default=False)

    class Meta:
        db_table = "outbox_auditoria"
        indexes = [models.Index(fields=["id"], condition=models.Q(enviado=False), name="ix_outbox_pendiente")]
