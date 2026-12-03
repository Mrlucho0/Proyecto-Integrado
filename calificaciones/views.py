import csv
from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from pymongo.errors import PyMongoError

from auditoria import servicio as auditoria
from carga.validacion import neutralizar_celda
from cuentas.models import Rol
from cuentas.seguridad import rol_requerido

from . import motor_calculo, servicio
from .forms import CalificacionForm, FiltroForm, ReglaForm
from .models import Calificacion, ReglaTributaria

OPERADORES = (Rol.CORREDOR, Rol.ANALISTA)
LECTORES = (Rol.CORREDOR, Rol.ANALISTA, Rol.AUDITOR)


def _obtener(request, pk):
    """Busca solo dentro de lo visible para el usuario: un id ajeno responde 404 (evita IDOR)."""
    return get_object_or_404(Calificacion.objects.visibles_para(request.user).select_related("instrumento"), pk=pk)


@rol_requerido(*OPERADORES)
def lista(request):
    datos = request.GET.copy()
    if "anio" not in datos:                       # primera visita: año en curso y RN-01 activa
        datos.update({"anio": date.today().year, "rn01": "on"})
    filtro = FiltroForm(datos)
    qs = Calificacion.objects.visibles_para(request.user).select_related("instrumento", "corredor")
    rn01 = True
    if filtro.is_valid():
        f = filtro.cleaned_data
        rn01 = f["rn01"]
        if f["mercado"]:
            qs = qs.filter(instrumento__mercado=f["mercado"])
        if f["origen"]:
            qs = qs.filter(origen=f["origen"])
        if f["anio"]:
            qs = qs.filter(anio=f["anio"])
        if f["instrumento"]:
            qs = qs.filter(instrumento__nemotecnico__icontains=f["instrumento"].strip())
    if rn01:
        qs = qs.con_precedencia(request.user)
    qs = qs.annotate(suma=Sum("valores__factor")).order_by("-fecha_pago", "instrumento__nemotecnico", "pk")
    pagina = Paginator(qs, 50).get_page(request.GET.get("pagina"))
    datos.pop("pagina", None)
    return render(request, "calificaciones/lista.html",
                  {"filtro": filtro, "pagina": pagina, "total": pagina.paginator.count, "rn01": rn01,
                   "query": datos.urlencode()})


@rol_requerido(*LECTORES)
def detalle(request, pk):
    calificacion = _obtener(request, pk)
    try:   # consulta integrada: datos en PostgreSQL + historial en MongoDB con el mismo id
        historial, error = auditoria.consultar(calificacion_id=calificacion.pk, limite=20), None
    except PyMongoError:
        historial, error = [], "El historial (MongoDB) no está disponible en este momento."
    return render(request, "calificaciones/detalle.html",
                  {"c": calificacion, "valores": calificacion.valores.all(), "versiones": calificacion.versiones.all()[:10],
                   "historial": historial, "error_historial": error,
                   "puede_editar": request.user.tiene_rol(*OPERADORES) and not calificacion.es_bolsa})


@rol_requerido(*OPERADORES)
def nueva(request, desde=None):
    inicial = {}
    if desde:   # RN-01: la corredora crea su propia calificación a partir de la de la Bolsa
        base = _obtener(request, desde)
        inicial = {"instrumento": base.instrumento, "secuencia_evento": base.secuencia_evento, "anio": base.anio,
                   "fecha_pago": base.fecha_pago, "dividendo": base.dividendo, "metodo": "FACTOR",
                   "descripcion": base.descripcion}
        inicial.update({f"col_{c}": f for c, f in base.factores().items()})
    form = CalificacionForm(request.POST or None, usuario=request.user, initial=inicial)
    if request.method == "POST" and form.is_valid():
        c = servicio.crear(form.datos_modelo(), form.resultado, request.user, request=request)
        messages.success(request, f"Calificación {c} creada.")
        return redirect("calificaciones:detalle", pk=c.pk)
    return render(request, "calificaciones/form.html", {"form": form, "titulo": "Nueva calificación", "desde": desde})


@rol_requerido(*OPERADORES)
def editar(request, pk):
    c = _obtener(request, pk)
    if c.es_bolsa:
        messages.warning(request, "La calificación de la Bolsa es de solo lectura. Crea una propia (RN-01).")
        return redirect("calificaciones:detalle", pk=pk)
    inicial = {"instrumento": c.instrumento, "secuencia_evento": c.secuencia_evento, "anio": c.anio,
               "fecha_pago": c.fecha_pago, "dividendo": c.dividendo, "descripcion": c.descripcion, "metodo": c.metodo}
    for v in c.valores.all():
        inicial[f"col_{v.columna}"] = v.monto if c.metodo == "MONTO" else v.factor
    form = CalificacionForm(request.POST or None, usuario=request.user, instancia=c, initial=inicial)
    if request.method == "POST" and form.is_valid():
        servicio.modificar(c, form.datos_modelo(), form.resultado, request.user, request=request)
        messages.success(request, f"Calificación {c} modificada.")
        return redirect("calificaciones:detalle", pk=pk)
    return render(request, "calificaciones/form.html", {"form": form, "titulo": f"Editar {c}", "c": c})


@rol_requerido(*OPERADORES)
def eliminar(request, pk):
    c = _obtener(request, pk)
    if c.es_bolsa:
        messages.warning(request, "La calificación de la Bolsa es de solo lectura.")
        return redirect("calificaciones:detalle", pk=pk)
    if request.method == "POST":
        servicio.eliminar(c, request.user, request=request)
        messages.success(request, f"Calificación {c} eliminada. Queda registrada en la auditoría.")
        return redirect("calificaciones:lista")
    return render(request, "calificaciones/eliminar.html", {"c": c})


@rol_requerido(*LECTORES)
def historico(request):
    anios = (Calificacion.objects.visibles_para(request.user).order_by("-anio")
             .values_list("anio", flat=True).distinct())
    try:
        anio = int(request.GET.get("anio") or (anios[0] if anios else date.today().year))
    except ValueError:
        anio = date.today().year
    qs = (Calificacion.objects.visibles_para(request.user).filter(anio=anio)
          .select_related("instrumento", "corredor").annotate(suma=Sum("valores__factor"))
          .order_by("instrumento__nemotecnico", "secuencia_evento", "pk"))
    if not request.user.es_auditor:
        qs = qs.con_precedencia(request.user)
    if request.GET.get("exportar"):
        return _exportar(request, qs, anio)
    pagina = Paginator(qs, 50).get_page(request.GET.get("pagina"))
    return render(request, "calificaciones/historico.html",
                  {"anios": anios, "anio": anio, "pagina": pagina, "query": f"anio={anio}"})


def _exportar(request, qs, anio):
    respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="calificaciones_{anio}.csv"'
    respuesta.write("﻿")   # BOM para que Excel lea los acentos
    escritor = csv.writer(respuesta, delimiter=";")
    cols = list(motor_calculo.columnas())
    escritor.writerow(["instrumento", "secuencia", "fecha_pago", "anio", "origen", "corredora"] + [f"f{c}" for c in cols])
    total = 0
    for c in qs.prefetch_related("valores").iterator(chunk_size=2000):
        f = c.factores()
        escritor.writerow([neutralizar_celda(c.instrumento.nemotecnico), c.secuencia_evento, c.fecha_pago, c.anio,
                           c.get_origen_display(), neutralizar_celda(str(c.corredor or "Bolsa"))]
                          + [f"{f.get(col, 0):.8f}" for col in cols])
        total += 1
    with transaction.atomic():
        auditoria.registrar("EXPORTAR", request, detalle=f"Año {anio}: {total} registros")
    return respuesta


# ---------------- Parámetros (administrador) ----------------
@rol_requerido(Rol.ADMINISTRADOR)
def parametros(request):
    form = ReglaForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            nueva = form.save(commit=False)
            # cierra la vigencia anterior el día en que empieza la nueva
            (ReglaTributaria.objects.filter(clave=nueva.clave, vigente_hasta__isnull=True,
                                            vigente_desde__lt=nueva.vigente_desde)
             .update(vigente_hasta=nueva.vigente_desde))
            nueva.save()
            auditoria.registrar("PARAMETRO", request, detalle=f"{nueva.clave} = {nueva.valor} desde {nueva.vigente_desde}")
        messages.success(request, "Parámetro registrado con su vigencia.")
        return redirect("calificaciones:parametros")
    return render(request, "calificaciones/parametros.html",
                  {"form": form, "reglas": ReglaTributaria.objects.all(), "hoy": date.today()})
