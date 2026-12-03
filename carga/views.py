from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cuentas.models import Rol
from cuentas.seguridad import rol_requerido

from . import servicio, validacion
from .forms import SubirForm
from .models import CargaMasiva, ErrorCarga

OPERADORES = (Rol.CORREDOR, Rol.ANALISTA)


@rol_requerido(*OPERADORES)
def subir(request):
    """Paso 1: subir el archivo. Se valida y se guarda como previsualización, sin tocar calificaciones."""
    form = SubirForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        archivo, tipo = form.cleaned_data["archivo"], form.cleaned_data["tipo"]
        try:
            filas = validacion.leer_archivo(archivo, tipo)
        except validacion.ErrorArchivo as e:
            messages.error(request, str(e))
        else:
            validos, errores = validacion.validar_filas(filas, tipo)
            with transaction.atomic():
                carga = CargaMasiva.objects.create(tipo=tipo, nombre_archivo=archivo.name[:200], usuario=request.user,
                                                   registros_validos=validos, total_registros=len(filas))
                ErrorCarga.objects.bulk_create([ErrorCarga(carga=carga, fila=f, instrumento=i, motivo=m[:300])
                                                for f, i, m in errores])
            return redirect("carga:previsualizar", pk=carga.pk)
    cargas = CargaMasiva.objects.filter(usuario=request.user)[:5]
    return render(request, "carga/subir.html", {"form": form, "cargas": cargas,
                                                "formato_f": ";".join(validacion.encabezados("FACTORES")),
                                                "formato_m": ";".join(validacion.encabezados("MONTOS"))})


def _carga_propia(request, pk):
    return get_object_or_404(CargaMasiva, pk=pk, usuario=request.user)


@rol_requerido(*OPERADORES)
def previsualizar(request, pk):
    """Paso 2: el usuario ve qué registros son válidos y cuáles fallan, con el motivo, antes de confirmar."""
    carga = _carga_propia(request, pk)
    return render(request, "carga/previsualizar.html",
                  {"carga": carga, "errores": carga.errores.all()[:500], "n_errores": carga.errores.count(),
                   "muestra": carga.registros_validos[:20], "n_validos": len(carga.registros_validos)})


@require_POST
@rol_requerido(*OPERADORES)
def confirmar(request, pk):
    """Paso 3: aplica los registros válidos en una sola transacción."""
    carga = _carga_propia(request, pk)
    if carga.estado != "PREVISUALIZADA" or not carga.registros_validos:
        messages.warning(request, "Esta carga ya fue procesada o no tiene registros válidos.")
        return redirect("carga:subir")
    creadas, actualizadas = servicio.confirmar(carga, request.user, request=request)
    messages.success(request, f"Carga confirmada: {creadas} calificaciones creadas y {actualizadas} actualizadas.")
    return redirect("calificaciones:lista")


@require_POST
@rol_requerido(*OPERADORES)
def cancelar(request, pk):
    carga = _carga_propia(request, pk)
    if carga.estado == "PREVISUALIZADA":
        carga.estado, carga.registros_validos = "RECHAZADA", []
        carga.save(update_fields=["estado", "registros_validos"])
    messages.info(request, "Carga cancelada. No se modificó ninguna calificación.")
    return redirect("carga:subir")
