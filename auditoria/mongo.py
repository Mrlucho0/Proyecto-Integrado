"""Acceso a MongoDB. La aplicación solo puede insertar y leer el log (ver mongo/init-mongo.js)."""
from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import PyMongoError

_cliente = None


def coleccion():
    global _cliente
    if _cliente is None:
        # 4 s: en Render la base está en otra región; bajo los 5 s del chequeo de salud.
        _cliente = MongoClient(settings.MONGO_URI, serverSelectionTimeoutMS=4000, tz_aware=True)
    return _cliente[settings.MONGO_DB]["registro_auditoria"]


def mongo_disponible() -> bool:
    try:
        coleccion().database.client.admin.command("ping")
        return True
    except PyMongoError:
        return False
