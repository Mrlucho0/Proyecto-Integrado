"""Segunda barrera de integridad en la base: la suma de factores de una calificación no puede superar 1.

Aunque falle la validación de la aplicación (o alguien escriba directo en la base), PostgreSQL rechaza el dato.
El disparador es DEFERRABLE: se evalúa al confirmar la transacción, cuando ya se grabaron todas las columnas.
"""
from django.db import migrations

CREAR = """
CREATE OR REPLACE FUNCTION fn_valida_suma() RETURNS trigger AS $$
BEGIN
  IF (SELECT COALESCE(SUM(factor), 0) FROM valor_tributario WHERE calificacion_id = NEW.calificacion_id) > 1 THEN
    RAISE EXCEPTION 'La suma de factores de la calificacion % supera 1', NEW.calificacion_id
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NULL;
END $$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER tg_suma_factores AFTER INSERT OR UPDATE ON valor_tributario
  DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION fn_valida_suma();
"""
BORRAR = """
DROP TRIGGER IF EXISTS tg_suma_factores ON valor_tributario;
DROP FUNCTION IF EXISTS fn_valida_suma();
"""


class Migration(migrations.Migration):
    dependencies = [("calificaciones", "0001_initial")]
    operations = [migrations.RunSQL(CREAR, BORRAR)]
