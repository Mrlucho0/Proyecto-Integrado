"""Reinicia la contraseña de los usuarios de demostración (para el servidor público de muestra).

Genera una contraseña aleatoria, la asigna a esos usuarios, los desbloquea y la muestra una sola vez.
No toca el doble factor ni a los usuarios que no son de demostración.
"""
import secrets

from django.core.management.base import BaseCommand
from django.db import transaction

from cuentas.models import Usuario

from .datos_demo import USUARIOS

ALFABETO = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # sin letras que se confunden (l, I, O, 0, 1)


def nueva_clave():
    return "-".join("".join(secrets.choice(ALFABETO) for _ in range(5)) for _ in range(3))


class Command(BaseCommand):
    help = "Genera una contraseña nueva para los usuarios de demostración y la muestra una vez."

    @transaction.atomic
    def handle(self, *args, **op):
        clave = nueva_clave()
        reiniciados = []
        for _, correo, _, _ in USUARIOS:
            usuario = Usuario.objects.filter(correo=correo).first()
            if usuario:
                usuario.set_password(clave)
                usuario.bloqueado, usuario.intentos_fallidos = False, 0
                usuario.save(update_fields=["password", "bloqueado", "intentos_fallidos"])
                reiniciados.append(correo)
        self.stdout.write(f"Claves reiniciadas: {len(reiniciados)} usuarios")
        self.stdout.write(f"CLAVE_NUEVA {clave}")
