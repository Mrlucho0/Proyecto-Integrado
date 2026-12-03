from django.db import models
from django.db.models import Exists, OuterRef, Q

from cuentas.models import Corredor


class Cliente(models.Model):
    rut = models.CharField(max_length=12, primary_key=True)
    nombre = models.CharField(max_length=120)
    corredor = models.ForeignKey(Corredor, on_delete=models.PROTECT)

    class Meta:
        db_table = "cliente"


class Instrumento(models.Model):
    MERCADOS = [("ACCIONES", "Acciones"), ("CFI", "CFI"), ("FONDOS_MUTUOS", "Fondos mutuos")]
    nemotecnico = models.CharField(max_length=40, unique=True)
    nombre = models.CharField(max_length=120)
    mercado = models.CharField(max_length=15, choices=MERCADOS)
    inscrito = models.BooleanField(default=True)

    class Meta:
        db_table = "instrumento"
        ordering = ["nemotecnico"]

    def __str__(self):
        return self.nemotecnico


class CalificacionQuerySet(models.QuerySet):
    def vigentes(self):
        return self.filter(eliminada=False)

    def visibles_para(self, usuario):
        """Aislamiento por corredora: cada uno ve lo suyo y lo publicado por la Bolsa.

        El auditor (nuam) ve todo en modo lectura; el administrador no opera calificaciones.
        """
        base = self.vigentes()
        if usuario.es_auditor:
            return base
        if usuario.es_admin or usuario.corredor_id is None:
            return base.none()
        return base.filter(Q(corredor_id=usuario.corredor_id) | Q(corredor__isnull=True))

    def con_precedencia(self, usuario):
        """Regla RN-01: si la corredora tiene su propia calificación para el mismo evento,
        se oculta la de la Bolsa. La de la Bolsa no se modifica y sigue vigente para los demás."""
        if usuario.corredor_id is None:
            return self
        local = Calificacion.objects.vigentes().filter(
            corredor_id=usuario.corredor_id, instrumento_id=OuterRef("instrumento_id"),
            anio=OuterRef("anio"), secuencia_evento=OuterRef("secuencia_evento"))
        return self.exclude(Q(corredor__isnull=True) & Exists(local))


class Calificacion(models.Model):
    ORIGENES = [("MANUAL", "Manual"), ("CARGA_ARCHIVO", "Archivo"), ("SISTEMA", "Sistema")]
    METODOS = [("MONTO", "Por monto"), ("FACTOR", "Por factor")]

    instrumento = models.ForeignKey(Instrumento, on_delete=models.PROTECT)
    corredor = models.ForeignKey(Corredor, null=True, blank=True, on_delete=models.PROTECT,
                                 help_text="Vacío = calificación publicada por la Bolsa")
    cliente = models.ForeignKey(Cliente, null=True, blank=True, on_delete=models.PROTECT, db_column="cliente_rut")
    carga = models.ForeignKey("carga.CargaMasiva", null=True, blank=True, on_delete=models.PROTECT)
    secuencia_evento = models.PositiveIntegerField()
    anio = models.PositiveSmallIntegerField("año tributario")
    dividendo = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    fecha_pago = models.DateField()
    descripcion = models.CharField(max_length=200, blank=True)
    origen = models.CharField(max_length=15, choices=ORIGENES)
    metodo = models.CharField(max_length=10, choices=METODOS)
    eliminada = models.BooleanField(default=False)
    fecha_ultima_modificacion = models.DateTimeField(auto_now=True)

    objects = CalificacionQuerySet.as_manager()

    class Meta:
        db_table = "calificacion"
        constraints = [
            # Llave del negocio: una calificación de la Bolsa (corredor nulo) y una por corredor para cada evento.
            models.UniqueConstraint(fields=["instrumento", "anio", "secuencia_evento", "corredor"],
                                    nulls_distinct=False, name="uq_calificacion"),
            models.CheckConstraint(condition=Q(secuencia_evento__gt=10000), name="ck_secuencia_mayor_10000"),
            models.CheckConstraint(condition=Q(anio__gte=2000) & Q(anio__lte=2100), name="ck_anio_rango"),
        ]
        indexes = [
            models.Index(fields=["anio", "origen"], condition=Q(eliminada=False), name="ix_calif_busqueda"),
            models.Index(fields=["corredor", "anio"], condition=Q(eliminada=False), name="ix_calif_corredor"),
        ]
        ordering = ["-fecha_pago", "instrumento__nemotecnico"]

    def __str__(self):
        return f"{self.instrumento} · sec. {self.secuencia_evento} · {self.anio}"

    @property
    def es_bolsa(self):
        return self.corredor_id is None

    def factores(self):
        return {v.columna: v.factor for v in self.valores.all()}

    def suma_factores(self):
        return sum((v.factor for v in self.valores.all()), start=0)

    def instantanea(self):
        """Estado completo para versiones y auditoría (valores como texto para no perder decimales)."""
        return {
            "instrumento": self.instrumento.nemotecnico, "secuencia_evento": self.secuencia_evento,
            "anio": self.anio, "fecha_pago": self.fecha_pago.isoformat(),
            "dividendo": str(self.dividendo) if self.dividendo is not None else None,
            "metodo": self.metodo, "origen": self.origen,
            "valores": {str(v.columna): {"monto": str(v.monto) if v.monto is not None else None,
                                          "factor": str(v.factor)} for v in self.valores.all()},
        }


class ValorTributario(models.Model):
    """Una fila por columna (8 a 19): si cambia el rango, no cambia la estructura."""
    pk = models.CompositePrimaryKey("calificacion", "columna")
    calificacion = models.ForeignKey(Calificacion, on_delete=models.CASCADE, related_name="valores",
                                     db_index=False)   # ya lo cubre la llave primaria compuesta
    columna = models.PositiveSmallIntegerField()
    monto = models.DecimalField(max_digits=20, decimal_places=4, null=True, blank=True)
    factor = models.DecimalField(max_digits=10, decimal_places=8)

    class Meta:
        db_table = "valor_tributario"
        ordering = ["columna"]
        constraints = [
            models.CheckConstraint(condition=Q(columna__gte=8) & Q(columna__lte=19), name="ck_columna_8_19"),
            models.CheckConstraint(condition=Q(factor__gte=0) & Q(factor__lte=1), name="ck_factor_0_1"),
        ]


class VersionCalificacion(models.Model):
    """Cada modificación guarda la versión anterior: se puede ver cualquier año tal como estaba (HU-06)."""
    pk = models.CompositePrimaryKey("calificacion", "numero")
    calificacion = models.ForeignKey(Calificacion, on_delete=models.CASCADE, related_name="versiones",
                                     db_index=False)
    numero = models.PositiveIntegerField()
    anio_tributario = models.PositiveSmallIntegerField()
    creada_en = models.DateTimeField(auto_now_add=True)
    vigente = models.BooleanField()
    datos = models.JSONField()

    class Meta:
        db_table = "version_calificacion"
        ordering = ["-numero"]


class ReglaTributaria(models.Model):
    """Parámetros con vigencia: un cambio normativo se registra sin reprogramar."""
    pk = models.CompositePrimaryKey("clave", "vigente_desde")
    clave = models.CharField(max_length=50)
    vigente_desde = models.DateField()
    vigente_hasta = models.DateField(null=True, blank=True)
    valor = models.CharField(max_length=100)
    descripcion = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "regla_tributaria"
        ordering = ["clave", "-vigente_desde"]
        constraints = [
            models.CheckConstraint(condition=Q(vigente_hasta__isnull=True) | Q(vigente_hasta__gt=models.F("vigente_desde")),
                                   name="ck_vigencia_valida"),
        ]
