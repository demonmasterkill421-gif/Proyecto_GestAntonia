from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F, Sum, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.utils.html import strip_tags
from rest_framework import serializers, status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from locales.models import Local
from .models import Inventario, MovimientoInventario, Producto


class EsAdministrador(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user.is_authenticated and request.user.es_administrador)


# ---------------------------------------------------------------------------
# Ítem 2 – Fortalecimiento de la seguridad
# ---------------------------------------------------------------------------

class LimiteEscritura(UserRateThrottle):
    """Límite de operaciones que modifican el inventario, por usuaria y por minuto.
    Usa el mismo mecanismo de DRF que el login y la clave de anulación del proyecto, pero la
    tasa se define aquí para no modificar settings.py (archivo compartido del equipo).
    Una persona nunca llega a este número; un script automatizado o un ataque, sí. Al superarlo, 429."""
    scope = "inventario_escritura"
    rate = "100/min"


def limpiar_texto(valor):
    """Sanitiza texto libre: quita etiquetas HTML (<script>, <img ...>) y espacios sobrantes.
    React ya muestra el texto sin ejecutarlo, pero así el dato se guarda limpio para
    cualquier otro uso (exportaciones, panel de Django, otros clientes de la API)."""
    return strip_tags(valor or "").strip()


class TextoLimpioMixin:
    """Validaciones de texto compartidas por el registro y la edición (antes no existían)."""

    def validate_nombre(self, valor):
        valor = limpiar_texto(valor)
        if not valor:
            raise serializers.ValidationError("Ingresa un nombre válido para el producto.")
        return valor

    def validate_marca(self, valor):
        return limpiar_texto(valor)

    def validate_descripcion(self, valor):
        return limpiar_texto(valor)


# ---------------------------------------------------------------------------
# Ítem 2 – Gestión de errores: reglas del negocio compartidas
# ---------------------------------------------------------------------------

MENSAJE_PRECIO_VENTA = "El precio de un producto de venta debe ser mayor que $0."
MENSAJE_STOCK_MINIMO = "El stock mínimo debe ser al menos 1."


def validar_precio_venta(tipo, precio):
    """H03: un producto de VENTA no puede costar $0. Un INSUMO sí, porque no se vende."""
    if tipo == Producto.Tipo.VENTA and (precio is None or precio <= 0):
        raise serializers.ValidationError({"precio": MENSAJE_PRECIO_VENTA})


# ---------------------------------------------------------------------------
# Ítem 2 – Refactorización del listado (H04)
# Antes: la consulta con "último movimiento" estaba escrita dos veces, el resumen se
# calculaba sobre la consulta con subconsultas y cada fila pasaba por un ModelSerializer.
# Ahora: una sola función arma la consulta, el resumen usa la tabla sin anotaciones
# y las filas se leen con values_list(), con el mismo formato de respuesta de antes.
# ---------------------------------------------------------------------------

TIPOS = dict(Producto.Tipo.choices)

COLUMNAS_LISTADO = (
    "id", "producto_id", "producto__nombre", "producto__marca", "producto__descripcion",
    "producto__tipo", "local__nombre", "cantidad", "stock_minimo", "producto__precio",
    "producto__activo", "ultimo_movimiento", "ultimo_movimiento_fecha",
)


def consulta_inventario():
    """Inventario con el último movimiento de cada registro (una sola definición)."""
    ultimo = MovimientoInventario.objects.filter(inventario_id=OuterRef("pk")).order_by("-fecha", "-pk")
    return Inventario.objects.annotate(
        ultimo_movimiento=Subquery(ultimo.values("cantidad")[:1]),
        ultimo_movimiento_fecha=Subquery(ultimo.values("fecha")[:1]),
    )


def filas_inventario(queryset):
    """Convierte la consulta en la lista que recibe React (mismas claves que antes)."""
    filas = []
    for (pk, producto_id, nombre, marca, descripcion, tipo, local, cantidad, minimo,
         precio, activo, ultimo, ultimo_fecha) in queryset.values_list(*COLUMNAS_LISTADO):
        filas.append({
            "id": pk,
            "producto_id": producto_id,
            "producto": nombre,
            "marca": marca,
            "descripcion": descripcion,
            "tipo": TIPOS.get(tipo, tipo),
            "local": local,
            "cantidad": cantidad,
            "stock_minimo": minimo,
            "precio": precio,
            "activo": activo,
            "bajo_minimo": cantidad <= minimo,
            "ultimo_movimiento": ultimo,
            "ultimo_movimiento_fecha": ultimo_fecha,
        })
    return filas


def fila_inventario(pk):
    """Un solo registro, con el mismo formato que una fila del listado."""
    return filas_inventario(consulta_inventario().filter(pk=pk))[0]


class FiltrosInventario(serializers.Serializer):
    busqueda = serializers.CharField(required=False, allow_blank=True, max_length=100)
    local = serializers.IntegerField(required=False, min_value=1)
    bajo_minimo = serializers.BooleanField(required=False, default=False)


class InventarioView(APIView):
    permission_classes = [IsAuthenticated, EsAdministrador]

    def get(self, request):
        filtros = FiltrosInventario(data=request.query_params)
        filtros.is_valid(raise_exception=True)
        datos = filtros.validated_data

        # El resumen general no necesita el último movimiento: se calcula sobre la tabla simple.
        base = Inventario.objects.all()
        resumen = {
            "total_productos": base.values("producto_id").distinct().order_by().count(),
            "stock_total": base.aggregate(total=Sum("cantidad"))["total"] or 0,
            "stock_bajo": base.filter(cantidad__lte=F("stock_minimo")).count(),
        }

        registros = consulta_inventario().order_by("producto__nombre", "local__nombre", "pk")
        if datos.get("busqueda"):
            registros = registros.filter(producto__nombre__icontains=datos["busqueda"])
        if datos.get("local"):
            registros = registros.filter(local_id=datos["local"])
        if datos["bajo_minimo"]:
            registros = registros.filter(cantidad__lte=F("stock_minimo"))

        return Response({"resumen": resumen, "registros": filas_inventario(registros)})


class LocalesInventarioView(APIView):
    permission_classes = [IsAuthenticated, EsAdministrador]

    def get(self, request):
        return Response(list(Local.objects.order_by("nombre").values("id", "nombre")))


class RegistrarProductoSerializer(TextoLimpioMixin, serializers.ModelSerializer):
    local = serializers.PrimaryKeyRelatedField(
        queryset=Local.objects.filter(estado=Local.Estado.ACTIVO)
    )
    cantidad = serializers.IntegerField(min_value=0, max_value=10000)
    # H05: antes aceptaba 0; con mínimo 0 un producto agotado no se distingue del «stock bajo».
    stock_minimo = serializers.IntegerField(
        min_value=1, max_value=10000,
        error_messages={"min_value": MENSAJE_STOCK_MINIMO},
    )

    class Meta:
        model = Producto
        fields = ["id", "nombre", "marca", "descripcion", "tipo", "precio", "costo",
                  "local", "cantidad", "stock_minimo"]
        read_only_fields = ["id"]

    def validate(self, datos):
        validar_precio_venta(datos.get("tipo", Producto.Tipo.INSUMO), datos.get("precio"))
        return datos

    @transaction.atomic
    def create(self, validated_data):
        local = validated_data.pop("local")
        cantidad = validated_data.pop("cantidad")
        stock_minimo = validated_data.pop("stock_minimo")

        producto = Producto.objects.create(**validated_data)
        Inventario.objects.create(producto=producto, local=local, cantidad=0, stock_minimo=stock_minimo)
        if cantidad > 0:
            producto.actualizar_stock(local=local, cantidad=cantidad,
                                      motivo=MovimientoInventario.Motivo.REGISTRO)
        return producto


class RegistrarProductoView(APIView):
    permission_classes = [IsAuthenticated, EsAdministrador]

    def get_throttles(self):
        # Solo se limita el registro (POST); consultar las opciones no modifica datos.
        return [LimiteEscritura()] if self.request.method == "POST" else []

    def get(self, request):
        locales = Local.objects.filter(estado=Local.Estado.ACTIVO).order_by("nombre").values("id", "nombre")
        tipos = [{"valor": valor, "nombre": nombre} for valor, nombre in Producto.Tipo.choices]
        return Response({"locales": list(locales), "tipos": tipos})

    def post(self, request):
        serializer = RegistrarProductoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        producto = serializer.save()
        return Response({"id": producto.pk, "mensaje": "Producto registrado correctamente."},
                        status=status.HTTP_201_CREATED)


# ---------------------------------------------------------------------------
# M11: editar un producto y reponer stock desde la pantalla de Inventario.
# Las dos rutas reciben el id del registro de inventario (producto + local),
# que ya viene en cada fila de la tabla de React.
# ---------------------------------------------------------------------------

class EditarInventarioSerializer(TextoLimpioMixin, serializers.Serializer):
    # Datos del producto (se comparten entre todos los locales).
    nombre = serializers.CharField(required=False, max_length=100)
    marca = serializers.CharField(required=False, allow_blank=True, max_length=100)
    descripcion = serializers.CharField(required=False, allow_blank=True)
    tipo = serializers.ChoiceField(required=False, choices=Producto.Tipo.choices)
    precio = serializers.IntegerField(required=False, min_value=0)
    activo = serializers.BooleanField(required=False)
    # Dato del inventario de este local (H05: mínimo 1).
    stock_minimo = serializers.IntegerField(
        required=False, min_value=1, max_value=10000,
        error_messages={"min_value": MENSAJE_STOCK_MINIMO},
    )
    # La cantidad NO se edita aquí: se cambia con /ajustar/ para que quede
    # registrada en MovimientoInventario.

    CAMPOS_PRODUCTO = ["nombre", "marca", "descripcion", "tipo", "precio", "activo"]

    def validate(self, datos):
        # H03: se valida con el valor final (el enviado o el que ya tenía el producto),
        # así no se puede dejar en $0 un producto de venta ni cambiar un insumo a venta sin precio.
        producto = self.instance.producto
        validar_precio_venta(datos.get("tipo", producto.tipo), datos.get("precio", producto.precio))
        return datos

    @transaction.atomic
    def update(self, inventario, validated_data):
        producto = inventario.producto
        campos_producto = [c for c in self.CAMPOS_PRODUCTO if c in validated_data]
        for campo in campos_producto:
            setattr(producto, campo, validated_data[campo])
        if campos_producto:
            producto.save(update_fields=campos_producto)
        if "stock_minimo" in validated_data:
            inventario.stock_minimo = validated_data["stock_minimo"]
            inventario.save(update_fields=["stock_minimo"])
        return inventario


class EditarInventarioView(APIView):
    """PATCH /api/catalogo/inventario/<pk>/"""
    permission_classes = [IsAuthenticated, EsAdministrador]
    throttle_classes = [LimiteEscritura]

    def patch(self, request, pk):
        inventario = get_object_or_404(Inventario.objects.select_related("producto", "local"), pk=pk)
        serializer = EditarInventarioSerializer(inventario, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(fila_inventario(pk))


# Motivos que la dueña puede elegir al ajustar el stock a mano
MOTIVOS_ENTRADA = {
    MovimientoInventario.Motivo.COMPRA,
    MovimientoInventario.Motivo.CORRECCION,
}
MOTIVOS_SALIDA = {
    MovimientoInventario.Motivo.DANADO,
    MovimientoInventario.Motivo.CORRECCION,
}


class AjustarStockSerializer(serializers.Serializer):
    # Positivo = entrada; negativo = salida.
    cantidad = serializers.IntegerField(min_value=-10000, max_value=10000)
    motivo = serializers.ChoiceField(choices=sorted(MOTIVOS_ENTRADA | MOTIVOS_SALIDA))

    def validate_cantidad(self, valor):
        if valor == 0:
            raise serializers.ValidationError("La cantidad no puede ser 0.")
        return valor

    def validate(self, datos):
        # "Compra" solo sirve para sumar y "Dañado" solo para restar.
        permitidos = MOTIVOS_ENTRADA if datos["cantidad"] > 0 else MOTIVOS_SALIDA
        if datos["motivo"] not in permitidos:
            raise serializers.ValidationError("Ese motivo no corresponde a este tipo de ajuste.")
        return datos


class AjustarStockView(APIView):
    """POST /api/catalogo/inventario/<pk>/ajustar/  {"cantidad": 10, "motivo": "COMPRA"}"""
    permission_classes = [IsAuthenticated, EsAdministrador]
    throttle_classes = [LimiteEscritura]

    def post(self, request, pk):
        inventario = get_object_or_404(Inventario.objects.select_related("producto", "local"), pk=pk)
        datos = AjustarStockSerializer(data=request.data)
        if not datos.is_valid():
            return Response({"detail": "Indica una cantidad distinta de 0 y un motivo válido."},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            # actualizar_stock() ya valida que no quede bajo cero y deja el movimiento.
            inventario.producto.actualizar_stock(
                inventario.local,
                datos.validated_data["cantidad"],
                motivo=datos.validated_data["motivo"],
            )
        except ValidationError as error:
            return Response({"detail": error.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(fila_inventario(pk))


class HistorialMovimientosView(APIView):
    """GET /api/catalogo/inventario/<pk>/movimientos/: todos los movimientos de ese registro."""
    permission_classes = [IsAuthenticated, EsAdministrador]

    def get(self, request, pk):
        inventario = get_object_or_404(Inventario, pk=pk)
        movimientos = inventario.movimientos.order_by("-fecha", "-pk")

        # "Quedó en": se parte del stock actual y se va hacia atrás.
        stock = inventario.cantidad
        lista = []
        for movimiento in movimientos:
            lista.append({
                "id": movimiento.pk,
                "fecha": movimiento.fecha,
                "cantidad": movimiento.cantidad,
                "motivo": movimiento.motivo,
                "stock_resultante": stock,
            })
            stock -= movimiento.cantidad

        return Response({"movimientos": lista})
