from django.http import Http404, HttpResponse

from .boleta import construir_boleta, nombre_archivo
from .exportarExcel import construir_excel

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import CharField, Q, Sum, Value
from django.db.models.functions import Cast, Concat
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers, viewsets

from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle


from .models import ClaveAnulacion, DetalleVenta, RegistroDeVenta, SolicitudAnulacion
from .permissions import EsAdministrador, EsRecepcionista, MismoLocal
from .serializers import (
    CambiarClaveAnulacionSerializer,
    ResponderSolicitudSerializer,
    SolicitarAnulacionSerializer,
    SolicitudAnulacionSerializer,
    VentaSerializer,
    AnularVentaSerializer
)


from catalogo.models import Producto, Servicio, precios_del_local
from locales.models import Local
from usuarios.models import Usuario

LIMITE_EXPORTAR = 20000


def _fecha_o_none(texto):
    try:
        return parse_date(texto or "")
    except ValueError:
        return None


def _error(texto, codigo=400):
    return Response({"detail": texto}, status=codigo)


SIN_CLAVE = ("Aún no hay clave de anulación. La administradora debe crearla en Ventas "
             "(botón «Crear clave de anulación»).")


def _hay_clave():
    return ClaveAnulacion.objects.exists()


# Indica si la clave coincide con la clave de anulación guardada (False si no hay ninguna).
def _clave_correcta(clave):
    registro = ClaveAnulacion.objects.first()
    return registro is not None and registro.validar(clave)


# Devuelve si existe la clave de anulación, cuándo se cambió y quién la cambió (nunca la clave).
def _estado_clave():
    registro = ClaveAnulacion.objects.select_related("actualizada_por").first()
    if registro is None:
        return {"existe": False, "fecha_actualizacion": None, "actualizada_por": None}

    quien = registro.actualizada_por
    return {
        "existe": True,
        "fecha_actualizacion": registro.fecha_actualizacion,
        "actualizada_por": (quien.get_full_name() or quien.email) if quien else None,
    }


# H-06: la revisión de la clave estaba repetida en «anular» y en «verificar_clave».
# Devuelve la respuesta de error si la clave no sirve, o None si es correcta.
def revisarClave(clave):
    if not _hay_clave():
        return _error(SIN_CLAVE)
    if not _clave_correcta(clave):
        return _error("Clave incorrecta.")
    return None

class PaginacionVentas(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 500

    def paginate_queryset(self, queryset, request, view=None):
        confirmadas = queryset.filter(estado=RegistroDeVenta.Estado.CONFIRMADA)
        self.totalConfirmado = confirmadas.aggregate(total=Sum("monto_total"))["total"] or 0
        return super().paginate_queryset(queryset, request, view)

    def get_paginated_response(self, data):
        respuesta = super().get_paginated_response(data)
        respuesta.data["total_confirmado"] = self.totalConfirmado
        return respuesta


class VentaViewSet(viewsets.ModelViewSet):
    serializer_class = VentaSerializer
    pagination_class = PaginacionVentas
    permission_classes = [IsAuthenticated, EsRecepcionista, MismoLocal]
    http_method_names = ["get", "post", "head", "options"]
    throttle_scope = None

    def get_permissions(self):
        if self.action == "anular":
            return [IsAuthenticated(), EsRecepcionista(), MismoLocal()]
        if self.action == "verificar_clave":
            return [IsAuthenticated(), EsRecepcionista()]
        if self.action == "clave_anulacion":
            return [IsAuthenticated(), EsAdministrador()]
        return super().get_permissions()

    def get_object(self):
        # H-03: el mensaje por defecto es técnico y en inglés («No RegistroDeVenta matches the given query.»)
        try:
            return super().get_object()
        except Http404:
            raise NotFound("La venta no existe o no pertenece a tu local.")

    def get_queryset(self): #Define las ventas que visualiza cada rol
        qs = RegistroDeVenta.objects.select_related("local").prefetch_related(
            "detalles__trabajador", "detalles__item", "solicitudes_anulacion"
        )
        user = self.request.user

        desde = _fecha_o_none(self.request.query_params.get("desde"))
        hasta = _fecha_o_none(self.request.query_params.get("hasta"))
        if desde:
            qs = qs.filter(fecha__date__gte=desde)
        if hasta:
            qs = qs.filter(fecha__date__lte=hasta)

        if user.rol == "ADMIN":
            local = self.request.query_params.get("local")
            if local:
                qs = qs.filter(local_id=local)
        else:
            qs = qs.filter(local=user.local)

        if self.action == "list":
            qs = self.filtrarListado(qs)
        return qs

    # H-04: como el listado llega por páginas, el estado, el método de pago, la búsqueda y el orden
    # se resuelven aquí, en el servidor, y no en la pantalla (que ya no tiene todas las ventas).
    def filtrarListado(self, qs):
        params = self.request.query_params
        qs = qs.exclude(estado=RegistroDeVenta.Estado.BORRADOR)

        estado = params.get("estado")
        if estado in RegistroDeVenta.Estado.values:
            qs = qs.filter(estado=estado)

        pago = params.get("metodo_pago")
        if pago in RegistroDeVenta.MetodoPago.values:
            qs = qs.filter(metodo_pago=pago)

        # Búsqueda por folio o por el nombre de una trabajadora de la venta
        texto = (params.get("q") or "").strip()[:100]
        if texto:
            trabajadoras = (
                Usuario.objects.annotate(nombreCompleto=Concat("first_name", Value(" "), "last_name"))
                .filter(Q(nombreCompleto__icontains=texto) | Q(email__icontains=texto))
                .values("pk")
            )
            ventasDeTrabajadoras = DetalleVenta.objects.filter(trabajador__in=trabajadoras).values("venta")
            qs = qs.annotate(folioTexto=Cast("folio", CharField())).filter(
                Q(folioTexto__icontains=texto) | Q(pk__in=ventasDeTrabajadoras)
            )

        # Orden: por fecha (por defecto), folio o total; el empate se resuelve con la más reciente
        campos = {"fecha": "fecha", "folio": "folio", "total": "monto_total"}
        campo = campos.get(params.get("orden"), "fecha")
        descendente = params.get("sentido", "desc") != "asc"
        return qs.order_by(f"-{campo}" if descendente else campo, "-fecha", "-id")

    def perform_create(self, serializer): 
        user = self.request.user

        if user.rol == "ADMIN":
            local = serializer.validated_data.get("local") or user.local

        else:
            local = user.local

        if local is None:
            raise serializers.ValidationError({"local":"Indique el local de la venta"})

        serializer.save(recepcionista=user, local=local)


    @action(detail=True, methods=["post"], throttle_classes=[ScopedRateThrottle], throttle_scope="clave_anulacion")
    def anular(self, request, pk=None):
        #Anula una venta confirmada. Exige el motivo y la clave de anulación, y devuelve el stock.
        venta = self.get_object()

        datos = AnularVentaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        motivo = datos.validated_data["motivo"]

        # La clave se revisa antes de tocar la venta: si no sirve, no se bloquea nada ni se mueve el stock
        errorClave = revisarClave(datos.validated_data["clave"])
        if errorClave is not None:
            return errorClave

        try:
            with transaction.atomic():
                # Se bloquea la venta para que nadie más la anule al mismo tiempo
                bloqueada = RegistroDeVenta.objects.select_for_update().get(pk=venta.pk)
                bloqueada.anular()

                ahora = timezone.now()

                # Si la recepcionista había pedido anularla, ese pedido queda aprobado
                SolicitudAnulacion.objects.filter(
                    venta=bloqueada, estado=SolicitudAnulacion.Estado.PENDIENTE
                ).update(
                    estado=SolicitudAnulacion.Estado.APROBADA,
                    resuelta_por=request.user,
                    fecha_resolucion=ahora,
                    respuesta="La venta se anuló directamente con la clave de anulación.",
                )

                # Queda el registro de quién anuló, cuándo y por qué
                SolicitudAnulacion.objects.create(
                    venta=bloqueada,
                    solicitante=request.user,
                    motivo=motivo,
                    estado=SolicitudAnulacion.Estado.APROBADA,
                    resuelta_por=request.user,
                    fecha_resolucion=ahora,
                    respuesta="Anulada directamente con la clave de anulación.",
                )
        except DjangoValidationError as e:
            return _error(" ".join(e.messages))

        venta.refresh_from_db()
        return Response(self.get_serializer(venta).data)

    # POST verificar-clave: comprueba la clave de anulación sin anular ninguna venta.
    @action(detail=False, methods=["post"], url_path="verificar-clave", throttle_classes=[ScopedRateThrottle], throttle_scope="clave_anulacion")
    def verificar_clave(self, request):
        clave = request.data.get("clave")
        if not isinstance(clave, str) or not clave or len(clave) > 128:
            return _error("Clave incorrecta.")

        errorClave = revisarClave(clave)
        if errorClave is not None:
            return errorClave

        return Response({"detail": "Clave correcta."})

    # GET: estado de la clave de anulación. POST: crea o cambia la clave (solo administradora).
    @action(detail=False, methods=["get", "post"], url_path="clave-anulacion")
    def clave_anulacion(self, request):
        if request.method == "GET":
            return Response(_estado_clave())

        datos = CambiarClaveAnulacionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)

        # Hay una sola clave para todo el negocio: si todavía no existe, se crea
        registro = ClaveAnulacion.objects.first() or ClaveAnulacion()
        registro.establecer(datos.validated_data["clave"], request.user)
        return Response(_estado_clave())

    # GET boleta: devuelve la boleta de la venta en PDF (80 mm); no disponible para ventas en borrador.
    @action(detail=True, methods=["get"])
    def boleta(self, request, pk=None):
        venta = self.get_object()
        if venta.estado == RegistroDeVenta.Estado.BORRADOR:
            return _error("La venta aún no está confirmada.")
        respuesta = HttpResponse(construir_boleta(venta), content_type="application/pdf")
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre_archivo(venta)}"'
        return respuesta

    # POST solicitar-anulacion: la recepcionista pide anular una venta confirmada; la administradora decide.
    @action(detail=True, methods=["post"], url_path="solicitar-anulacion")
    def solicitar_anulacion(self, request, pk=None):
        if request.user.rol == "ADMIN":
            return _error("La administradora anula las ventas directamente.", 403)

        venta = self.get_object()

        datos = SolicitarAnulacionSerializer(data=request.data)
        datos.is_valid(raise_exception=True)

        if venta.estado != RegistroDeVenta.Estado.CONFIRMADA:
            return _error("Solo se puede pedir la anulación de una venta confirmada.")

        if venta.solicitudes_anulacion.filter(estado=SolicitudAnulacion.Estado.PENDIENTE).exists():
            return _error("Esta venta ya tiene una solicitud de anulación pendiente.")

        try:
            with transaction.atomic():
                solicitud = SolicitudAnulacion.objects.create(
                    venta=venta,
                    solicitante=request.user,
                    motivo=datos.validated_data["motivo"],
                )
        except IntegrityError:
            # Dos pedidos al mismo tiempo: la base de datos deja pasar solo uno
            return _error("Esta venta ya tiene una solicitud de anulación pendiente.")

        solicitud = SolicitudAnulacion.objects.select_related(
            "venta__local", "solicitante", "resuelta_por"
        ).get(pk=solicitud.pk)
        return Response(SolicitudAnulacionSerializer(solicitud).data, status=201)

    # POST exportar: genera un Excel con las ventas indicadas por ids (solo administradora).
    @action(detail=False, methods=["post"])
    def exportar(self, request):
        if request.user.rol != "ADMIN":
            return Response({"detail": "Solo la administradora puede exportar ventas."}, status=403)

        ids = request.data.get("ids")
        if (
            not isinstance(ids, list)
            or not ids
            or len(ids) > LIMITE_EXPORTAR
            or not all(isinstance(i, int) for i in ids)
        ):
            return Response({"detail": "No hay ventas para exportar."}, status=400)

        ventas = (
            self.get_queryset()
            .filter(id__in=ids)
            .exclude(estado="BORRADOR")
            .prefetch_related("detalles__item", "detalles__trabajador")
            .order_by("-fecha")
        )

        respuesta = HttpResponse(
            construir_excel(ventas),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        respuesta["Content-Disposition"] = 'attachment; filename="ventas.xlsx"'
        return respuesta

    # Devuelve el local cuyos precios y stock se muestran: el de la usuaria o, si es administradora, el de ?local=.
    def _local_de_precios(self, request):
        local_id = request.query_params.get("local")
        if request.user.rol == "ADMIN" and local_id and local_id.isdecimal():
            return Local.objects.filter(pk=int(local_id)).first() or request.user.local
        return request.user.local

    # GET servicios: servicios activos con el precio del local.
    @action(detail=False, methods=["get"])
    def servicios(self, request):
        especiales = precios_del_local(self._local_de_precios(request))
        datos = []
        for s in Servicio.objects.filter(activo=True).order_by("nombre"):
            datos.append({
                "id": s.id, "nombre": s.nombre, "duracion": s.duracion, "tipo": s.tipo,
                "precio": especiales.get(s.id, s.precio), "precio_base": s.precio,
            })
        return Response(datos)

    # GET trabajadoras: trabajadoras activas del local (la administradora puede filtrar con ?local=).
    @action(detail=False, methods=["get"])
    def trabajadoras(self, request):
        user = request.user
        qs = Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR, is_active=True)
        if user.rol == "ADMIN":
            local = request.query_params.get("local")
            if local:
                if not local.isdecimal():
                    return _error("El local indicado no es válido.")
                qs = qs.filter(local_id=int(local))
        else:
            qs = qs.filter(local_id=user.local_id)

        datos = [
            {"id": u.id, "nombre": u.get_full_name() or u.email, "local": u.local_id}
            for u in qs.order_by("first_name", "last_name")
        ]
        return Response(datos)

    # GET productos: productos de venta e insumos activos, con el stock del local.
    @action(detail=False, methods=["get"])
    def productos(self, request):
        local = self._local_de_precios(request)
        especiales = precios_del_local(local)
        datos = []
        for p in Producto.objects.filter(activo=True).order_by("nombre"):
            datos.append({
                "id": p.id,
                "nombre": p.nombre,
                "tipo": p.tipo,  # "VENTA" o "INSUMO"
                "precio": 0 if p.tipo == Producto.Tipo.INSUMO else especiales.get(p.id, p.precio),
                "stock": p.stock_en(local) if local else None,
            })
        return Response(datos)


# Solicitudes de anulación: la administradora ve todas y las aprueba o rechaza; la recepcionista ve las suyas.
class SolicitudAnulacionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SolicitudAnulacionSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista]

    def get_permissions(self):
        if self.action in ("aprobar", "rechazar"):
            return [IsAuthenticated(), EsAdministrador()]
        return super().get_permissions()

    def get_queryset(self):
        qs = SolicitudAnulacion.objects.select_related("venta__local", "solicitante", "resuelta_por")
        user = self.request.user

        if user.rol != "ADMIN":
            return qs.filter(solicitante=user)

        estado = self.request.query_params.get("estado")
        if estado:
            qs = qs.filter(estado=estado)

        local = self.request.query_params.get("local")
        if local:
            qs = qs.filter(venta__local_id=local)

        return qs

    # POST aprobar: aprueba una solicitud pendiente, anula la venta y devuelve el stock (solo administradora).
    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        solicitud = self.get_object()

        datos = ResponderSolicitudSerializer(data=request.data)
        datos.is_valid(raise_exception=True)

        try:
            with transaction.atomic():
                bloqueada = SolicitudAnulacion.objects.select_for_update().get(pk=solicitud.pk)
                if bloqueada.estado != SolicitudAnulacion.Estado.PENDIENTE:
                    return _error("Esta solicitud ya fue resuelta.")

                venta = RegistroDeVenta.objects.select_for_update().get(pk=bloqueada.venta_id)
                venta.anular()

                bloqueada.estado = SolicitudAnulacion.Estado.APROBADA
                bloqueada.resuelta_por = request.user
                bloqueada.fecha_resolucion = timezone.now()
                bloqueada.respuesta = datos.validated_data.get("respuesta", "")
                bloqueada.save(update_fields=["estado", "resuelta_por", "fecha_resolucion", "respuesta"])
        except DjangoValidationError as e:
            return _error(" ".join(e.messages))

        solicitud.refresh_from_db()
        return Response(self.get_serializer(solicitud).data)

    # POST rechazar: rechaza una solicitud pendiente; la venta queda sin cambios (solo administradora).
    @action(detail=True, methods=["post"])
    def rechazar(self, request, pk=None):
        solicitud = self.get_object()

        datos = ResponderSolicitudSerializer(data=request.data)
        datos.is_valid(raise_exception=True)

        with transaction.atomic():
            bloqueada = SolicitudAnulacion.objects.select_for_update().get(pk=solicitud.pk)
            if bloqueada.estado != SolicitudAnulacion.Estado.PENDIENTE:
                return _error("Esta solicitud ya fue resuelta.")

            bloqueada.estado = SolicitudAnulacion.Estado.RECHAZADA
            bloqueada.resuelta_por = request.user
            bloqueada.fecha_resolucion = timezone.now()
            bloqueada.respuesta = datos.validated_data.get("respuesta", "")
            bloqueada.save(update_fields=["estado", "resuelta_por", "fecha_resolucion", "respuesta"])

        solicitud.refresh_from_db()
        return Response(self.get_serializer(solicitud).data)