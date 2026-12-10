"""
Comando para poblar la base de datos LOCAL con ventas de prueba (pruebas de rendimiento).

Dónde va:  ventas/management/commands/poblarventas.py
           (las carpetas ventas/management/ y ventas/management/commands/ deben tener cada una
           un archivo vacío llamado __init__.py)

Uso:
    python manage.py poblarventas --cantidad 10000
    python manage.py poblarventas --cantidad 50000 --dias 180
    python manage.py poblarventas --limpiar          # borra TODAS las ventas y solicitudes (pide confirmación)

Qué hace:
    - Usa los locales, recepcionistas, trabajadoras, servicios y productos que YA existen en la base.
    - Crea registros de venta con 1 a 4 líneas, descuentos variados, algunas anuladas y fechas
      repartidas en los últimos días. Los folios continúan desde el último de cada local.
    - Cada venta lleva una descripción realista (o ninguna, como pasa en la vida real).
    - Crea solicitudes de anulación: una APROBADA por cada venta anulada (como la bitácora que deja
      anular()) y algunas RECHAZADAS sobre ventas confirmadas.

Ojo con --limpiar: como las descripciones ya no llevan una marca, borra TODAS las ventas y solicitudes
de la base de datos (no distingue las sembradas de las reales). Úsalo solo en tu base local.

Qué NO hace (a propósito, para que sea rápido):
    - No descuenta stock ni pasa por registrar_venta(): inserta las filas directamente en bloques.
      Sirve para medir cómo responde el sistema con muchos datos, no para probar la lógica de negocio.
    - No toca ninguna otra tabla (usuarios, catálogo, reservas, asistencia, etc.).

Seguridad: se niega a correr si la base de datos no es local, salvo que se use --forzar.
"""
import random
import time
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Count, Max
from django.utils import timezone

from catalogo.models import Producto, Servicio
from locales.models import Local
from usuarios.models import Usuario
from ventas.models import DetalleVenta, RegistroDeVenta, SolicitudAnulacion

HOSTS_LOCALES = ("", "localhost", "127.0.0.1", "::1")
TAMANO_BLOQUE = 1000
PROBABILIDAD_ANULADA = 0.08          # 8 % de las ventas quedan anuladas
PROBABILIDAD_RECHAZADA = 0.02        # 2 % de las confirmadas tuvieron una solicitud rechazada

MOTIVOS_ANULACION = [
    "Error al digitar el monto",
    "La clienta se arrepintió del servicio",
    "Servicio cobrado dos veces",
    "Método de pago incorrecto",
    "Venta registrada en el local equivocado",
]
MOTIVOS_RECHAZO = [
    "No corresponde anular, el servicio sí se realizó",
    "Falta respaldo de la clienta",
]

PROBABILIDAD_SIN_DESCRIPCION = 0.30  # 30 % de las ventas no lleva descripción
DESCRIPCIONES_GENERALES = [
    "Clienta frecuente",
    "Clienta nueva, llegó recomendada por una amiga",
    "Reservó por Instagram",
    "Reservó por WhatsApp",
    "Llegó sin hora, se atendió en el bloque libre",
    "Viene con su hija, se atienden las dos",
    "Pidió un diseño adicional en dos uñas",
    "Retoque de la semana pasada, sin costo de materiales",
    "Pide factura, se envía al correo",
    "Pagó con transferencia, comprobante enviado por WhatsApp",
    "Pide agenda para dentro de dos semanas",
    "Alérgica al acrílico, se usó gel",
    "Regalo de cumpleaños de su pareja",
    "Se atendió con la especialista de siempre",
]
DESCRIPCIONES_CON_DESCUENTO = [
    "Descuento por cupón de ofertas",
    "Descuento por cumpleaños",
    "Convenio con empresa",
    "Descuento por cliente frecuente",
    "Se dejó el total en un monto cerrado",
    "Promoción de la semana",
]
DESCRIPCIONES_CON_PRODUCTO = [
    "Se llevó el esmalte que usó en el servicio",
    "Compra productos para el cuidado en casa",
    "Producto recomendado por la especialista",
]


class Command(BaseCommand):
    help = "Puebla la base de datos local con ventas y solicitudes de anulación de prueba."

    def add_arguments(self, parser):
        parser.add_argument("--cantidad", type=int, default=10000, help="Cuántas ventas crear (por defecto 10000)")
        parser.add_argument("--dias", type=int, default=90, help="Reparte las fechas en los últimos N días (por defecto 90)")
        parser.add_argument("--semilla", type=int, default=42, help="Semilla del azar, para repetir los mismos datos")
        parser.add_argument("--limpiar", action="store_true",
                            help="Borra TODAS las ventas y solicitudes de anulación (pide confirmación) y termina")
        parser.add_argument("--forzar", action="store_true", help="Permite correr aunque la base de datos no parezca local")

    # ------------------------------------------------------------------ punto de entrada
    def handle(self, *args, **opciones):
        self.verificarBaseLocal(opciones["forzar"])

        if opciones["limpiar"]:
            self.limpiar()
            return

        cantidad = opciones["cantidad"]
        if cantidad < 1:
            raise CommandError("La cantidad debe ser al menos 1.")
        if opciones["dias"] < 1:
            raise CommandError("Los días deben ser al menos 1.")

        generador = random.Random(opciones["semilla"])
        datos = self.cargarDatosBase()

        inicio = time.time()
        resumen = self.crearVentas(cantidad, opciones["dias"], generador, datos)
        segundos = time.time() - inicio

        self.stdout.write(self.style.SUCCESS(
            f"Listo: {resumen['ventas']} ventas y {resumen['solicitudes']} solicitudes de anulación "
            f"creadas en {segundos:.1f} segundos."
        ))
        self.mostrarTotales()
        self.stdout.write("Para borrar todas las ventas de la base local: python manage.py poblarventas --limpiar")

    # ------------------------------------------------------------------ seguridad
    def verificarBaseLocal(self, forzar):
        ajustes = connection.settings_dict
        host = (ajustes.get("HOST") or "").strip().lower()
        self.stdout.write(f"Base de datos: {ajustes.get('NAME')}  |  host: {host or '(local por socket)'}")
        if host not in HOSTS_LOCALES and not forzar:
            raise CommandError(
                f"La base de datos apunta a '{host}', que no parece local. "
                "Por seguridad no se hace nada. Si de verdad quieres seguir, usa --forzar."
            )

    # ------------------------------------------------------------------ limpieza
    def limpiar(self):
        """
        Borra TODAS las ventas y solicitudes. Pide escribir SI para confirmar.
        Primero las solicitudes (la FK a la venta es PROTECT) y después las ventas y sus detalles.
        """
        totalVentas = RegistroDeVenta.objects.count()
        totalSolicitudes = SolicitudAnulacion.objects.count()
        self.stdout.write(f"Se van a borrar {totalVentas} ventas y {totalSolicitudes} solicitudes de anulación.")
        respuesta = input("Escribe SI (en mayúsculas) para confirmar: ").strip()
        if respuesta != "SI":
            self.stdout.write("Cancelado. No se borró nada.")
            return

        with transaction.atomic():
            solicitudesBorradas, _ = SolicitudAnulacion.objects.all().delete()
            filasBorradas, _ = RegistroDeVenta.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(
            f"Se borraron {solicitudesBorradas} solicitudes y {filasBorradas} filas "
            "(ventas y sus detalles)."
        ))

    # ------------------------------------------------------------------ datos existentes
    def cargarDatosBase(self):
        locales = list(Local.objects.all())
        servicios = list(Servicio.objects.filter(activo=True))
        productos = list(Producto.objects.filter(activo=True, tipo=Producto.Tipo.VENTA))
        trabajadoras = list(Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR, is_active=True))
        recepcionistas = list(Usuario.objects.filter(rol__in=[Usuario.Rol.RECEPCIONISTA, Usuario.Rol.ADMINISTRADOR]))
        administradores = [u for u in recepcionistas if u.rol == Usuario.Rol.ADMINISTRADOR]

        faltantes = [
            nombre for nombre, lista in (
                ("locales", locales), ("servicios activos", servicios),
                ("trabajadoras activas", trabajadoras), ("recepcionistas o administradores", recepcionistas),
            ) if not lista
        ]
        if faltantes:
            raise CommandError("Faltan datos base en la base de datos: " + ", ".join(faltantes))

        trabajadorasPorLocal = {local.id: [t for t in trabajadoras if t.local_id == local.id] for local in locales}
        recepcionistasPorLocal = {local.id: [r for r in recepcionistas if r.local_id == local.id] for local in locales}
        return {
            "locales": locales, "servicios": servicios, "productos": productos,
            "trabajadoras": trabajadoras, "recepcionistas": recepcionistas,
            "administradores": administradores,
            "trabajadorasPorLocal": trabajadorasPorLocal, "recepcionistasPorLocal": recepcionistasPorLocal,
        }

    # ------------------------------------------------------------------ creación
    def crearVentas(self, cantidad, dias, generador, datos):
        siguienteFolio = {
            local.id: (RegistroDeVenta.objects.filter(local=local).aggregate(m=Max("folio"))["m"] or 0) + 1
            for local in datos["locales"]
        }
        ahora = timezone.now()
        ventasCreadas = 0
        solicitudesCreadas = 0

        for desde in range(0, cantidad, TAMANO_BLOQUE):
            tamano = min(TAMANO_BLOQUE, cantidad - desde)
            ventasBloque = []
            lineasPorVenta = []

            for _ in range(tamano):
                local = generador.choice(datos["locales"])
                lineas, montoBase = self.armarLineas(local, generador, datos)
                descuento, descuentoMonto, montoTotal = self.armarDescuento(montoBase, generador)
                recepcionista = generador.choice(
                    datos["recepcionistasPorLocal"][local.id] or datos["recepcionistas"]
                )
                anulada = generador.random() < PROBABILIDAD_ANULADA
                fecha = ahora - timedelta(
                    days=generador.randint(0, max(dias - 1, 0)),
                    hours=generador.randint(0, 11), minutes=generador.randint(0, 59),
                )

                ventasBloque.append(RegistroDeVenta(
                    local=local, recepcionista=recepcionista, fecha=fecha,
                    descripcion=self.armarDescripcion(generador, lineas, descuento, descuentoMonto),
                    metodo_pago=generador.choice([m.value for m in RegistroDeVenta.MetodoPago]),
                    descuento=descuento, descuento_monto=descuentoMonto,
                    monto_base=montoBase, monto_total=montoTotal,
                    estado=RegistroDeVenta.Estado.ANULADA if anulada else RegistroDeVenta.Estado.CONFIRMADA,
                    folio=siguienteFolio[local.id],
                ))
                siguienteFolio[local.id] += 1
                lineasPorVenta.append(lineas)

            with transaction.atomic():
                RegistroDeVenta.objects.bulk_create(ventasBloque)  # en PostgreSQL devuelve los id
                detalles = []
                for venta, lineas in zip(ventasBloque, lineasPorVenta):
                    for linea in lineas:
                        detalles.append(DetalleVenta(venta=venta, **linea))
                DetalleVenta.objects.bulk_create(detalles)

                solicitudes = self.armarSolicitudes(ventasBloque, generador, datos)
                SolicitudAnulacion.objects.bulk_create(solicitudes)

            ventasCreadas += tamano
            solicitudesCreadas += len(solicitudes)
            self.stdout.write(f"  {ventasCreadas}/{cantidad} ventas...")

        return {"ventas": ventasCreadas, "solicitudes": solicitudesCreadas}

    def armarLineas(self, local, generador, datos):
        """1 o 2 servicios (con trabajadora) y 0 a 2 productos. Devuelve las líneas y el monto base."""
        lineas = []
        trabajadorasDelLocal = datos["trabajadorasPorLocal"][local.id] or datos["trabajadoras"]

        for servicio in generador.sample(datos["servicios"], k=min(generador.randint(1, 2), len(datos["servicios"]))):
            trabajadora = generador.choice(trabajadorasDelLocal)
            lineas.append({
                "item": servicio, "cantidad": 1, "precio_unitario": servicio.precio,
                "trabajador": trabajadora, "porcentaje_comision": trabajadora.porcentaje_comision,
                "comision_por_servicio": False,
            })

        if datos["productos"]:
            cantidadProductos = generador.randint(0, min(2, len(datos["productos"])))
            for producto in generador.sample(datos["productos"], k=cantidadProductos):
                lineas.append({
                    "item": producto, "cantidad": generador.randint(1, 3), "precio_unitario": producto.precio,
                    "trabajador": None, "porcentaje_comision": None, "comision_por_servicio": False,
                })

        montoBase = sum(linea["cantidad"] * linea["precio_unitario"] for linea in lineas)
        return lineas, montoBase

    def armarDescuento(self, montoBase, generador):
        """70 % sin descuento, 20 % con porcentaje y 10 % con monto fijo. Devuelve (%, monto, total)."""
        sorteo = generador.random()
        if sorteo < 0.70 or montoBase == 0:
            return Decimal(0), 0, montoBase
        if sorteo < 0.90:
            porcentaje = Decimal(generador.choice([5, 10, 15, 20]))
            total = int((Decimal(montoBase) * (100 - porcentaje) / 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            return porcentaje, 0, total
        monto = generador.randint(500, max(montoBase // 2, 500))
        monto = min(monto, montoBase)
        porcentaje = (Decimal(monto) * 100 / Decimal(montoBase)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return porcentaje, monto, montoBase - monto

    def armarDescripcion(self, generador, lineas, descuento, descuentoMonto):
        """
        Descripción realista de la venta. 30 % quedan sin descripción. Si hubo descuento, a veces explica
        por qué; si se vendió un producto, a veces lo comenta; y si no, una nota general.
        """
        if generador.random() < PROBABILIDAD_SIN_DESCRIPCION:
            return ""

        hayDescuento = descuento > 0 or descuentoMonto > 0
        # isinstance y no item.es_producto: esa propiedad hace una consulta a la base por cada línea
        hayProducto = any(isinstance(linea["item"], Producto) for linea in lineas)

        sorteo = generador.random()
        if hayDescuento and sorteo < 0.6:
            return generador.choice(DESCRIPCIONES_CON_DESCUENTO)
        if hayProducto and sorteo < 0.5:
            return generador.choice(DESCRIPCIONES_CON_PRODUCTO)
        return generador.choice(DESCRIPCIONES_GENERALES)

    def armarSolicitudes(self, ventasBloque, generador, datos):
        """
        Solicitudes de anulación del bloque (las ventas ya tienen id):
          - ANULADA    -> una solicitud APROBADA, como la bitácora que deja anular().
          - CONFIRMADA -> con probabilidad PROBABILIDAD_RECHAZADA, una solicitud RECHAZADA.
        Nunca se crean PENDIENTES (solo puede haber una pendiente por venta y aquí no hace falta).
        """
        solicitudes = []
        for venta in ventasBloque:
            if venta.estado == RegistroDeVenta.Estado.ANULADA:
                estado = SolicitudAnulacion.Estado.APROBADA
                motivo = generador.choice(MOTIVOS_ANULACION)
                respuesta = "Aprobada"
            elif generador.random() < PROBABILIDAD_RECHAZADA:
                estado = SolicitudAnulacion.Estado.RECHAZADA
                motivo = generador.choice(MOTIVOS_ANULACION)
                respuesta = generador.choice(MOTIVOS_RECHAZO)
            else:
                continue

            quienResuelve = generador.choice(datos["administradores"] or datos["recepcionistas"])
            fechaSolicitud = venta.fecha + timedelta(minutes=generador.randint(5, 180))
            solicitudes.append(SolicitudAnulacion(
                venta=venta, solicitante=venta.recepcionista,
                motivo=motivo, estado=estado,
                fecha_solicitud=fechaSolicitud,
                resuelta_por=quienResuelve,
                fecha_resolucion=fechaSolicitud + timedelta(minutes=generador.randint(1, 30)),
                respuesta=respuesta,
            ))
        return solicitudes

    # ------------------------------------------------------------------ resumen
    def mostrarTotales(self):
        """Muestra cuántas filas hay en total en la base (no solo las sembradas)."""
        totalesPorEstado = dict(
            RegistroDeVenta.objects.values_list("estado").annotate(c=Count("id")).order_by()
        )
        totalesSolicitudes = dict(
            SolicitudAnulacion.objects.values_list("estado").annotate(c=Count("id")).order_by()
        )
        self.stdout.write(f"Ventas en la base: {RegistroDeVenta.objects.count()}  {totalesPorEstado}")
        self.stdout.write(f"Solicitudes en la base: {SolicitudAnulacion.objects.count()}  {totalesSolicitudes}")