"""Prueba de carga y estrés del mantenedor (RNF-05 y RNF-10).

Simula N usuarios simultáneos que buscan, filtran y abren calificaciones a través de Nginx (HTTPS),
y mide el tiempo de respuesta (promedio, p95, máximo) y la tasa de errores.

El inicio de sesión no forma parte de la medición: cada usuario virtual recibe una sesión ya autenticada
(contraseña + doble factor) creada directamente en la base, porque Nginx limita los intentos de login
por IP (eso se prueba aparte, caso CP-S05).

Uso (con el sistema levantado y datos de volumen cargados):
    python scripts/prueba_estres.py --url https://localhost --usuarios 50 --peticiones 20
"""
import argparse
import os
import statistics
import sys
import threading
import time
from pathlib import Path

import requests
import urllib3

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django  # noqa: E402

django.setup()
from django.conf import settings  # noqa: E402
from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY  # noqa: E402
from django.contrib.sessions.backends.db import SessionStore  # noqa: E402

from calificaciones.models import Calificacion  # noqa: E402
from cuentas.models import Usuario  # noqa: E402

urllib3.disable_warnings()   # certificado autofirmado del entorno local


def sesion_autenticada(usuario):
    s = SessionStore()
    s[SESSION_KEY] = str(usuario.pk)
    s[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
    s[HASH_SESSION_KEY] = usuario.get_session_auth_hash()
    s["doble_factor_ok"] = True
    s.create()
    return s.session_key


def usuario_virtual(url, cookie, rutas, resultados, bloqueo):
    cliente = requests.Session()
    cliente.verify = False
    cliente.trust_env = False   # sin proxy ni CA del sistema: servidor local
    cliente.cookies.set(settings.SESSION_COOKIE_NAME, cookie)
    for ruta in rutas:
        inicio = time.perf_counter()
        try:
            r = cliente.get(url + ruta, timeout=30, allow_redirects=False)
            ok = r.status_code == 200
        except requests.RequestException:
            ok = False
        with bloqueo:
            resultados.append((ruta.split("?")[0], time.perf_counter() - inicio, ok))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="https://localhost")
    p.add_argument("--usuarios", type=int, default=50)
    p.add_argument("--peticiones", type=int, default=20)
    a = p.parse_args()

    usuario = Usuario.objects.get(correo="analista@corredorasur.cl")
    ids = list(Calificacion.objects.visibles_para(usuario).values_list("pk", flat=True)[:500])
    rutas_base = [
        "/calificaciones/?anio=2026&rn01=on",
        "/calificaciones/?anio=2024&mercado=ACCIONES&rn01=on",
        "/calificaciones/?anio=2024&instrumento=ACC-01&rn01=on&pagina=3",
        "/calificaciones/historico/?anio=2024",
    ]
    hilos, resultados, bloqueo = [], [], threading.Lock()
    for i in range(a.usuarios):
        rutas = [rutas_base[j % len(rutas_base)] if j % 2 == 0 else f"/calificaciones/{ids[(i * 7 + j) % len(ids)]}/"
                 for j in range(a.peticiones)]
        hilos.append(threading.Thread(target=usuario_virtual,
                                      args=(a.url, sesion_autenticada(usuario), rutas, resultados, bloqueo)))
    inicio = time.perf_counter()
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    total = time.perf_counter() - inicio

    tiempos = sorted(t for _, t, _ in resultados)
    errores = sum(1 for *_, ok in resultados if not ok)
    p95 = tiempos[int(len(tiempos) * 0.95) - 1]
    print(f"Usuarios simultáneos: {a.usuarios} · peticiones: {len(resultados)} · duración: {total:.1f} s")
    print(f"Rendimiento: {len(resultados) / total:.1f} peticiones/s")
    print(f"Tiempo de respuesta: promedio {statistics.mean(tiempos):.3f} s · p95 {p95:.3f} s · máximo {tiempos[-1]:.3f} s")
    print(f"Errores: {errores} ({errores / len(resultados):.1%})")
    print(f"Meta RNF-05 (p95 ≤ 3 s): {'CUMPLE' if p95 <= 3 and errores == 0 else 'NO CUMPLE'}")


if __name__ == "__main__":
    main()
