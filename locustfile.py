"""
Pruebas de carga y estrés del módulo de Ventas (Locust).

Qué mide: el listado de ventas (GET /api/ventas/) y el detalle de una venta (GET /api/ventas/<id>/).
Solo lecturas: no crea ni modifica datos.

IMPORTANTE: úsalo SOLO contra tu servidor local (http://localhost:8000), nunca contra el desplegado en AWS.

Cómo ejecutarlo (en PowerShell, desde la carpeta donde está este archivo):

    1) Define las credenciales de una cuenta de ADMINISTRADORA o RECEPCIONISTA (no se escriben en el código):
           $env:LOCUST_EMAIL = "admin@gestantonia.cl"
           $env:LOCUST_PASSWORD = "tu-clave"

    2) Con el servidor de Django corriendo (python manage.py runserver), ejecuta:
           locust -f locustfile.py --host http://localhost:8000
       y abre http://localhost:8089 para elegir usuarios y velocidad de subida.

    3) Para dejar los resultados en archivos (una corrida de 1 minuto con 10 usuarios):
           locust -f locustfile.py --host http://localhost:8000 --headless -u 10 -r 2 -t 1m --csv resultados_carga

Nota: el login del sistema acepta solo 5 intentos por minuto. Por eso este script inicia sesión UNA sola vez
al comenzar y todos los usuarios simulados comparten ese token (se renueva solo si vence).
"""
import os
import random
from datetime import date

import requests
from locust import HttpUser, between, events, task

# Token compartido por todos los usuarios simulados
sesion = {"acceso": None, "refresco": None, "idsVentas": []}


def iniciarSesion(host):
    correo = os.environ.get("LOCUST_EMAIL")
    clave = os.environ.get("LOCUST_PASSWORD")
    if not correo or not clave:
        raise SystemExit("Faltan las variables LOCUST_EMAIL y LOCUST_PASSWORD (mira las instrucciones al inicio).")
    respuesta = requests.post(f"{host}/api/login/", json={"email": correo, "password": clave}, timeout=15)
    respuesta.raise_for_status()
    datos = respuesta.json()
    sesion["acceso"] = datos["access"]
    sesion["refresco"] = datos["refresh"]


def renovarToken(host):
    respuesta = requests.post(f"{host}/api/token/refresh/", json={"refresh": sesion["refresco"]}, timeout=15)
    respuesta.raise_for_status()
    sesion["acceso"] = respuesta.json()["access"]


@events.test_start.add_listener
def alIniciar(environment, **kwargs):
    host = environment.host
    iniciarSesion(host)
    # Se toman algunos ids reales de ventas para probar el detalle
    respuesta = requests.get(
        f"{host}/api/ventas/", headers={"Authorization": f"Bearer {sesion['acceso']}"}, timeout=180
    )
    respuesta.raise_for_status()
    datos = respuesta.json()
    ventas = datos["results"] if isinstance(datos, dict) and "results" in datos else datos
    sesion["idsVentas"] = [v["id"] for v in ventas][:500]
    print(f"Sesión iniciada. El listado devolvió {len(ventas)} ventas.")


class UsuarioDeVentas(HttpUser):
    wait_time = between(1, 3)  # pausa entre acciones, como una persona real

    def encabezados(self):
        return {"Authorization": f"Bearer {sesion['acceso']}"}

    def pedir(self, ruta, nombre, parametros=None):
        with self.client.get(
            ruta, name=nombre, params=parametros, headers=self.encabezados(), catch_response=True
        ) as respuesta:
            if respuesta.status_code == 401:
                renovarToken(self.environment.host)
                respuesta.failure("token vencido (renovado)")
            elif respuesta.status_code != 200:
                respuesta.failure(f"estado {respuesta.status_code}")

    @task(5)
    def listadoCompleto(self):
        # El caso más pesado: sin filtro de fechas, trae todas las ventas
        self.pedir("/api/ventas/", "GET /api/ventas/ (sin filtro)")

    @task(2)
    def listadoDelMes(self):
        hoy = date.today()
        self.pedir(
            "/api/ventas/",
            "GET /api/ventas/ (este mes)",
            {"desde": hoy.replace(day=1).isoformat(), "hasta": hoy.isoformat()},
        )

    @task(1)
    def detalleDeUnaVenta(self):
        if not sesion["idsVentas"]:
            return
        idVenta = random.choice(sesion["idsVentas"])
        self.pedir(f"/api/ventas/{idVenta}/", "GET /api/ventas/<id>/")