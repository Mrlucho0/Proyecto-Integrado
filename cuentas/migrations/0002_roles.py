from django.db import migrations

ROLES = [
    ("CORREDOR", "Crea, lee, modifica y elimina las calificaciones de su corredora; carga masiva."),
    ("ANALISTA", "Igual que el corredor, más cálculo de factores y consulta de años anteriores."),
    ("AUDITOR", "Solo lectura: log de auditoría e histórico de todas las corredoras."),
    ("ADMINISTRADOR", "Usuarios, roles y parámetros. No opera calificaciones (segregación de funciones)."),
]


def crear(apps, schema_editor):
    Rol = apps.get_model("cuentas", "Rol")
    for nombre, permisos in ROLES:
        Rol.objects.update_or_create(nombre=nombre, defaults={"permisos": permisos})


class Migration(migrations.Migration):
    dependencies = [("cuentas", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
