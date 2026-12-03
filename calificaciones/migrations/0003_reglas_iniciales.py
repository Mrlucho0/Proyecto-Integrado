from datetime import date

from django.db import migrations

REGLAS = [
    ("DECIMALES_FACTOR", "8", "Decimales con que se calculan y guardan los factores"),
    ("COLUMNA_INICIAL", "8", "Primera columna tributaria del certificado"),
    ("COLUMNA_FINAL", "19", "Última columna tributaria del certificado"),
    ("SUMA_MAXIMA", "1", "Máximo de la suma de factores de una calificación"),
]


def crear(apps, schema_editor):
    Regla = apps.get_model("calificaciones", "ReglaTributaria")
    for clave, valor, desc in REGLAS:
        Regla.objects.get_or_create(clave=clave, vigente_desde=date(2020, 1, 1),
                                    defaults={"valor": valor, "descripcion": desc})


class Migration(migrations.Migration):
    dependencies = [("calificaciones", "0002_trigger_suma_factores")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
