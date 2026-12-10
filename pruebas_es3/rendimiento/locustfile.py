"""Pruebas de rendimiento (REN) del módulo de reportes y boletas con Locust.
Ejemplo (estrés):  GESTANTONIA_TOKEN=... locust -f pruebas_es3/rendimiento/locustfile.py --headless -u 60 -r 0.5 -t 150s -H http://127.0.0.1:8000
Para medir la caché sin el límite de descargas: DJANGO_LIMITE_DESCARGAS=100000/min en el servidor de pruebas."""
import random
from datetime import date, timedelta
from locust import HttpUser, between, task

import os

# Token JWT de una administradora de la base de pruebas (no usar cuentas reales)
TOKEN = os.environ["GESTANTONIA_TOKEN"]
HOY = date.today()
LOCALES = [1, 2, 3, 4]


def periodo(dias):
    return {"desde": (HOY - timedelta(days=dias - 1)).isoformat(), "hasta": HOY.isoformat()}


class Administradora(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.client.headers["Authorization"] = f"Bearer {TOKEN}"

    @task(5)
    def resumen_31(self):
        self.client.get("/api/reportes/resumen/", params={"local_id": random.choice(LOCALES), **periodo(31)},
                        name="Resumen 31 días")

    @task(2)
    def resumen_93(self):
        self.client.get("/api/reportes/resumen/", params={"local_id": random.choice(LOCALES), **periodo(93)},
                        name="Resumen 93 días")

    @task(1)
    def excel(self):
        self.client.get("/api/reportes/excel/", params={"local_id": random.choice(LOCALES), **periodo(31)},
                        name="Excel 31 días")

    @task(1)
    def pdf(self):
        self.client.get("/api/reportes/pdf/", params={"local_id": random.choice(LOCALES), **periodo(31)},
                        name="PDF 31 días")

    @task(3)
    def boleta(self):
        self.client.get(f"/api/ventas/{random.randint(245, 40003)}/boleta/", name="Boleta PDF")


import json as _json
# JSON opcional con tokens de recepcionistas de prueba: {"recep": [{"token", "trabajadoras"}], "servicios": [...]}
_RUTA = os.environ.get("GESTANTONIA_RECEP_JSON", "")
_R = _json.load(open(_RUTA)) if _RUTA and os.path.exists(_RUTA) else None


class Recepcionista(HttpUser):
    """Registra ventas mientras las administradoras consultan: cada venta invalida la caché de reportes."""
    wait_time = between(25, 35)
    fixed_count = 4 if _R else 0
    weight = 0

    def on_start(self):
        self.datos = random.choice(_R["recep"])
        self.client.headers["Authorization"] = f"Bearer {self.datos['token']}"

    @task
    def vender(self):
        self.client.post("/api/ventas/", json={"metodo_pago": "EFECTIVO", "detalles": [
            {"item": random.choice(_R["servicios"]), "cantidad": 1,
             "trabajador": random.choice(self.datos["trabajadoras"])}]}, name="Registrar venta")
