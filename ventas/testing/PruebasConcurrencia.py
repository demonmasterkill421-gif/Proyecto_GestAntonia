"""
Prueba de concurrencia del módulo de ventas (hallazgo H-02).

Hipótesis: al confirmar varias ventas del mismo local al mismo tiempo, el folio ("el mayor folio + 1")
se calcula igual en dos transacciones y la restricción de unicidad (local, folio) hace fallar a una
con un IntegrityError que nadie captura.

Cómo funciona la prueba:
    - Crea varias ventas en borrador, cada una con un servicio.
    - Lanza un hilo por venta y los hace esperar en una barrera, para que todos llamen a
      confirmar_venta() en el mismo instante.
    - Recoge qué pasó en cada hilo y lo imprime como evidencia.

Cómo ejecutarla (necesita PostgreSQL, como el sistema real):
    python manage.py test ventas.testing.PruebasConcurrencia -v 2

Importante: la carrera depende del azar. Si la prueba pasa, NO demuestra que el problema no exista.
Si falla, sí demuestra que existe. Por eso se repite en varias rondas; ejecútala 3 veces y anota lo que pase.
"""
import threading

from django.db import connection
from django.test import TransactionTestCase

from catalogo.models import Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import RegistroDeVenta


class ConcurrenciaFolioTest(TransactionTestCase):
    cantidadHilos = 8
    cantidadRondas = 3

    def setUp(self):
        self.local = Local.objects.create(nombre="Local Concurrencia", ubicacion="Calama")
        self.recepcionista = Usuario.objects.create_user(
            username="recep@test.cl", email="recep@test.cl", password="ClavePrueba123",
            first_name="Rita", last_name="Recepcion", rol=Usuario.Rol.RECEPCIONISTA, local=self.local,
        )
        self.servicio = Servicio.objects.create(
            nombre="Manicure simple", precio=20000, tipo=Servicio.Tipo.MANICURE, duracion=60,
        )

    def crearVentasEnBorrador(self, cantidad):
        ids = []
        for _ in range(cantidad):
            venta = RegistroDeVenta.objects.create(local=self.local, recepcionista=self.recepcionista)
            venta.agregar_item(self.servicio)
            ids.append(venta.pk)
        return ids

    def confirmarEnParalelo(self, ids):
        """Confirma todas las ventas a la vez, una por hilo, y devuelve qué pasó en cada una."""
        barrera = threading.Barrier(len(ids))
        resultados = []

        def confirmar(ventaId):
            try:
                barrera.wait()  # todos esperan aquí y arrancan juntos
                venta = RegistroDeVenta.objects.get(pk=ventaId)
                venta.confirmar_venta()
                resultados.append(("ok", ventaId, venta.folio))
            except Exception as error:
                resultados.append(("error", ventaId, f"{type(error).__name__}: {error}"))
            finally:
                connection.close()  # cada hilo tiene su propia conexión a la base de datos

        hilos = [threading.Thread(target=confirmar, args=(ventaId,)) for ventaId in ids]
        for hilo in hilos:
            hilo.start()
        for hilo in hilos:
            hilo.join()
        return resultados

    def test_x01_confirmaciones_simultaneas(self):
        confirmadas = 0
        errores = []

        for ronda in range(1, self.cantidadRondas + 1):
            ids = self.crearVentasEnBorrador(self.cantidadHilos)
            resultados = self.confirmarEnParalelo(ids)
            for estado, ventaId, detalle in resultados:
                if estado == "ok":
                    confirmadas += 1
                else:
                    errores.append(f"ronda {ronda}, venta {ventaId}: {detalle}")

        total = self.cantidadHilos * self.cantidadRondas
        print("\n" + "=" * 70)
        print(f"[H-02] RESUMEN: {total} confirmaciones simultáneas -> {confirmadas} correctas, {len(errores)} con error")
        for linea in errores:
            print("   ", linea)
        print("=" * 70)

        self.assertEqual(errores, [], "Hubo confirmaciones que fallaron al ejecutarse a la vez")
        folios = list(
            RegistroDeVenta.objects.filter(local=self.local, estado=RegistroDeVenta.Estado.CONFIRMADA)
            .values_list("folio", flat=True)
        )
        self.assertEqual(len(folios), len(set(folios)), "Hay folios repetidos")
        self.assertEqual(len(folios), total)