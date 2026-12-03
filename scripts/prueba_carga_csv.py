"""Prueba de volumen de la carga masiva (RNF-10): un CSV de 10.000 registros debe procesarse en ≤ 2 minutos.

Genera el archivo, lo sube por HTTPS (previsualización) y confirma, midiendo cada paso.
Uso: python scripts/prueba_carga_csv.py --url https://localhost --registros 10000
"""
import argparse
import random
import re
import sys
import time
from pathlib import Path

import requests
import urllib3

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prueba_estres import Usuario, sesion_autenticada, settings  # noqa: E402  (configura Django)

urllib3.disable_warnings()


def generar_csv(n, ruta):
    rng = random.Random(10)  # noqa: S311  # nosec B311 - datos de prueba
    filas = ["instrumento;secuencia;fecha_pago;anio;f8;f9;f10;f11;f12;f13;f14;f15;f16;f17;f18;f19"]
    for i in range(n):
        f8 = rng.randint(10, 60) / 100
        f9 = rng.randint(0, 39) / 100
        filas.append(f"ACC-{rng.randint(1, 30):03d};{200001 + i};2026-10-{rng.randint(1, 28):02d};2026;"
                     f"{f8};{f9};0;0;0;0;0;0;0;0;0;0")
    ruta.write_text("\n".join(filas) + "\n", encoding="utf-8")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="https://localhost")
    p.add_argument("--registros", type=int, default=10000)
    a = p.parse_args()
    ruta = Path("reportes") / f"carga_{a.registros}.csv"
    ruta.parent.mkdir(exist_ok=True)
    generar_csv(a.registros, ruta)

    c = requests.Session()
    c.verify = False
    c.trust_env = False
    c.cookies.set(settings.SESSION_COOKIE_NAME, sesion_autenticada(Usuario.objects.get(correo="analista@corredorasur.cl")))
    c.get(a.url + "/carga/")
    token = c.cookies["csrftoken"]
    cab = {"X-CSRFToken": token, "Referer": a.url + "/carga/"}
    t0 = time.perf_counter()
    with open(ruta, "rb") as f:
        r = c.post(a.url + "/carga/", data={"tipo": "FACTORES"}, files={"archivo": (ruta.name, f, "text/csv")},
                   headers=cab, allow_redirects=False)
    t1 = time.perf_counter()
    if r.status_code != 302:
        sys.exit(f"La subida falló: HTTP {r.status_code} {r.text[:300]}")
    previa = r.headers["Location"]
    html = c.get(a.url + previa).text
    validos = re.search(r"Confirmar (\d+) válidos", html)
    r2 = c.post(a.url + previa + "confirmar/", headers=cab, allow_redirects=False)
    t2 = time.perf_counter()
    print(f"Archivo: {ruta.name} ({ruta.stat().st_size / 1024:.0f} KB, {a.registros} registros)")
    print(f"Validación y previsualización: {t1 - t0:.1f} s · registros válidos: {validos.group(1) if validos else '?'}")
    print(f"Confirmación (grabado + versiones + auditoría): {t2 - t1:.1f} s · respuesta HTTP {r2.status_code}")
    print(f"Total: {t2 - t0:.1f} s · Meta RNF-10 (≤ 120 s): {'CUMPLE' if t2 - t0 <= 120 and r2.status_code == 302 else 'NO CUMPLE'}")


if __name__ == "__main__":
    main()
