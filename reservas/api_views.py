"""API REST de Reservas (2.17 · Edson). Prefijo: /api/reservas/

Sigue el patrón de la app ventas (ViewSet + serializer + permisos por rol y por local).
Autenticación: JWT (Authorization: Bearer <token> de /api/login/), configurado en settings.REST_FRAMEWORK.

Regla RF-22: la recepcionista solo ve y agenda en su local (user.local); la administradora ve todos
y puede filtrar con ?local=<id>. La trabajadora no agenda (403): solo consulta su propio día en mi-agenda/.
"""
from datetime import date

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from catalogo.models import Servicio
from locales.models import Local
from usuarios.models import Usuario

from .agenda import armar_agenda, armar_mi_agenda
from .horarios import TEXTOS as TEXTOS_BLOQUEO, ausencia_del_dia, estado_de_hoy
from .forms_especialistas import reservas_futuras
from .busqueda_clientes import buscar_clientes
from .models import AusenciaEspecialista, Cliente, Reserva
from .permissions import EsAdministrador, EsRecepcionista, EsTrabajador, LecturaRecepcionEscrituraAdmin, MismoLocal
from .serializers import (AusenciaSerializer, CancelarSerializer, ClienteSerializer, EspecialistaSerializer, EstadoSerializer,
                          LocalSerializer, ObservacionSerializer, ReprogramarSerializer, ReservaSerializer, ServicioSerializer,
                          MENSAJE_TELEFONO_CON_LETRAS, MENSAJE_TELEFONO_FORMATO, errores_del_modelo,
                          formas_del_telefono, telefono_con_formato_valido, telefono_tiene_caracteres_invalidos)
from .views_clientes import normalizar_telefono

_FECHA_HORA = serializers.DateTimeField()


# ------------------------------------------------------------------ utilidades
def _leer_fecha(texto, por_defecto=None):
    """AAAA-MM-DD → date. Si viene mal escrita responde 400 (en la API no se adivina la fecha)."""
    if not texto:
        return por_defecto
    try:
        return date.fromisoformat(texto)
    except ValueError:
        raise serializers.ValidationError({"fecha": "Use el formato AAAA-MM-DD."})


def _local_de_la_consulta(request):
    """Local a mostrar: el de la recepcionista; la administradora lo elige con ?local= (o usa el suyo)."""
    user = request.user
    if not user.es_administrador:
        return user.local
    local_id = request.query_params.get("local", "")
    if local_id:
        if not local_id.isdigit():
            raise serializers.ValidationError({"local": "Debe ser el id numérico del local."})
        return get_object_or_404(Local, pk=int(local_id))
    return user.local


# ------------------------------------------------------------------ agenda
class AgendaView(APIView):
    """GET /api/reservas/agenda/?fecha=AAAA-MM-DD[&local=<id>] → bloques de 30 min por especialista."""
    permission_classes = [IsAuthenticated, EsRecepcionista]

    def get(self, request):
        fecha = _leer_fecha(request.query_params.get("fecha"), por_defecto=timezone.localdate())
        local = _local_de_la_consulta(request)
        if local is None:
            return Response({"local": "Indique el local con ?local=<id>."}, status=status.HTTP_400_BAD_REQUEST)

        especialistas, bloques = armar_agenda(local, fecha)
        return Response({
            "fecha": fecha.isoformat(),
            "local": {"id": local.pk, "nombre": local.nombre},
            "especialistas": [
                {"id": e.pk, "nombre": e.get_full_name() or e.email, "activa": e.is_active,
                 # Horario planificado y, solo si la agenda es de hoy, su asistencia del día
                 "horario": e._horario_cache.texto if e._horario_cache else None,
                 "asistencia": estado_de_hoy(e) if fecha == timezone.localdate() else None,
                 # Falta registrada ese día (su columna queda bloqueada como «Ausente»)
                 "ausencia": ({"id": e._ausencias_cache[fecha].pk, "motivo": e._ausencias_cache[fecha].motivo}
                              if fecha in e._ausencias_cache else None)}
                for e in especialistas
            ],
            "bloques": [
                {
                    "hora": timezone.localtime(b["inicio"]).strftime("%H:%M"),
                    "inicio": _FECHA_HORA.to_representation(b["inicio"]),
                    "fin": _FECHA_HORA.to_representation(b["fin"]),
                    "celdas": [
                        {
                            "especialista": esp.pk,
                            # LIBRE, OCUPADO o BLOQUEADO (desayuno, fuera de horario, en colación, se retiró)
                            "estado": "OCUPADO" if r else ("BLOQUEADO" if bloqueo else "LIBRE"),
                            "bloqueo": {"tipo": bloqueo, "texto": TEXTOS_BLOQUEO[bloqueo]} if bloqueo else None,
                            "reserva": None if r is None else {
                                "id": r.pk,
                                "cliente_nombre": r.cliente.nombre,
                                "cliente_telefono": r.cliente.telefono,
                                "cliente_observacion": r.cliente.observacion,
                                "servicio_nombre": r.servicios_nombre,
                                "inicio": _FECHA_HORA.to_representation(r.inicio),
                                "fin": _FECHA_HORA.to_representation(r.fin),
                                "estado": r.estado,
                                "estado_nombre": r.get_estado_display(),
                            },
                        }
                        for esp, r, bloqueo in b["celdas"]
                    ],
                }
                for b in bloques
            ],
            # Reservas de especialistas que faltan ese día: hay que avisar a cada clienta y reprogramar o suspender
            "por_avisar": ReservaSerializer(
                Reserva.objects.filter(local=local, inicio__date=fecha,
                                       especialista__in=[e for e in especialistas if fecha in e._ausencias_cache])
                .exclude(estado__in=Reserva.LIBERAN_HORARIO)
                .select_related("local", "cliente", "especialista", "servicio")
                .prefetch_related("lineas_adicionales__servicio").order_by("inicio"),
                many=True).data,
            # Reservas del día que no ocupan horario (suspendidas, «No llegó» y lista de espera):
            # no van en la grilla porque su horario quedó libre, pero se listan para verlas.
            "sin_horario": ReservaSerializer(
                Reserva.objects.filter(local=local, inicio__date=fecha, estado__in=Reserva.LIBERAN_HORARIO)
                .select_related("local", "cliente", "especialista", "servicio")
                .prefetch_related("lineas_adicionales__servicio"),
                many=True).data,
        })


# ------------------------------------------------------------------ mi agenda (especialista)
def _hhmm(dt):
    return timezone.localtime(dt).strftime("%H:%M")


class MiAgendaView(APIView):
    """GET /api/reservas/mi-agenda/?fecha=AAAA-MM-DD → el día de la especialista que inició sesión.

    Solo lectura y solo sus propias reservas. No incluye el teléfono de las clientas: para
    confirmar o cambiar una reserva está recepción.
    """
    permission_classes = [IsAuthenticated, EsTrabajador]

    def get(self, request):
        fecha = _leer_fecha(request.query_params.get("fecha"), por_defecto=timezone.localdate())
        yo = request.user
        reservas, tramos = armar_mi_agenda(yo, fecha)
        horario = yo._horario_cache
        return Response({
            "fecha": fecha.isoformat(),
            "especialista": {"nombre": yo.get_full_name() or yo.email,
                             "local": yo.local.nombre if yo.local else None},
            "horario": horario.texto if horario else None,
            "asistencia": estado_de_hoy(yo) if fecha == timezone.localdate() else None,
            "ausencia": {"motivo": ausencia.motivo} if (ausencia := ausencia_del_dia(yo, fecha)) else None,
            "resumen": {
                "reservas": len(reservas),
                "desde": _hhmm(reservas[0].inicio) if reservas else None,
                "hasta": _hhmm(max(r.fin for r in reservas)) if reservas else None,
                "minutos": sum(r.duracion_total for r in reservas),
            },
            "tramos": [
                {
                    "tipo": t["tipo"],              # RESERVA, LIBRE, DESAYUNO, FUERA_HORARIO, EN_COLACION, SE_RETIRO
                    "texto": "Libre" if t["tipo"] == "LIBRE" else TEXTOS_BLOQUEO.get(t["tipo"], ""),
                    "inicio": _hhmm(t["inicio"]),
                    "fin": _hhmm(t["fin"]),
                    "reserva": None if t["reserva"] is None else {
                        "id": t["reserva"].pk,
                        "cliente_nombre": t["reserva"].cliente.nombre,
                        "cliente_observacion": t["reserva"].cliente.observacion,
                        "servicio_nombre": t["reserva"].servicios_nombre,
                        "duracion_total": t["reserva"].duracion_total,
                        "estado": t["reserva"].estado,
                        "estado_nombre": t["reserva"].get_estado_display(),
                    },
                }
                for t in tramos
            ],
            # Suspendidas, «No llegó» y lista de espera de ese día: su horario quedó libre
            "sin_horario": [
                {"hora": _hhmm(r.inicio), "cliente_nombre": r.cliente.nombre,
                 "servicio_nombre": r.servicios_nombre, "estado": r.estado, "estado_nombre": r.get_estado_display()}
                for r in Reserva.objects.filter(especialista=yo, inicio__date=fecha, estado__in=Reserva.LIBERAN_HORARIO)
                .select_related("cliente", "servicio").prefetch_related("lineas_adicionales__servicio").order_by("inicio")
            ],
        })


# ------------------------------------------------------------------ reservas
class ReservaViewSet(viewsets.ModelViewSet):
    """
    GET  /api/reservas/reservas/?fecha=&especialista=&estado=&cliente=[&local=]  lista
    POST /api/reservas/reservas/                         nueva (si hay tope: 400 + "sugerencias")
    GET  /api/reservas/reservas/<id>/                    detalle
    POST /api/reservas/reservas/<id>/reprogramar/        {"inicio": "AAAA-MM-DDTHH:MM"}
    POST /api/reservas/reservas/<id>/cancelar/           {"motivo": "..."}
    POST /api/reservas/reservas/<id>/estado/             {"estado": "LLEGO", "motivo": ""}
    Las reservas no se editan ni se borran: se reprograman o se cancelan (queda el registro).
    """
    serializer_class = ReservaSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista, MismoLocal]
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        qs = (Reserva.objects.select_related("local", "cliente", "especialista", "servicio")
              .prefetch_related("lineas_adicionales__servicio"))
        user = self.request.user
        params = self.request.query_params

        if user.es_administrador:
            local = params.get("local", "")
            if local.isdigit():
                qs = qs.filter(local_id=int(local))
        else:
            qs = qs.filter(local=user.local) if user.local_id else qs.none()

        if self.action == "list":
            fecha = _leer_fecha(params.get("fecha"))
            if fecha:
                qs = qs.filter(inicio__date=fecha)
            for campo in ("especialista", "cliente"):
                valor = params.get(campo, "")
                if valor.isdigit():
                    qs = qs.filter(**{f"{campo}_id": int(valor)})
            if params.get("estado") in Reserva.Estado.values:
                qs = qs.filter(estado=params["estado"])
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        if user.es_administrador:
            # La administradora puede indicar el local; si no, se usa el de la especialista.
            local = serializer.validated_data.get("local") or serializer.validated_data["especialista"].local
        else:
            local = user.local      # el local sale de la cuenta, no del JSON (RF-22)
        if local is None:
            raise serializers.ValidationError({"local": "Su cuenta no tiene un local asignado para agendar."})
        serializer.save(local=local)

    @action(detail=True, methods=["post"])
    def reprogramar(self, request, pk=None):
        reserva = self.get_object()
        entrada = ReprogramarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        nuevo_inicio = entrada.validated_data["inicio"]
        try:
            reserva.reprogramar(nuevo_inicio)        # valida topes y estado en el modelo
        except DjangoValidationError as e:
            return Response(errores_del_modelo(e, reserva.especialista, reserva.servicio, nuevo_inicio,
                                               duracion_min=reserva.duracion_total),
                            status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        reserva = self.get_object()
        entrada = CancelarSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            reserva.cancelar(entrada.validated_data["motivo"])   # exige motivo y estado válido
        except DjangoValidationError as e:
            return Response(errores_del_modelo(e), status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(reserva).data)

    @action(detail=True, methods=["post"])
    def estado(self, request, pk=None):
        """POST /reservas/<id>/estado/ {"estado": "LLEGO", "motivo": ""} (menú de clic derecho de la agenda)."""
        reserva = self.get_object()
        entrada = EstadoSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            reserva.cambiar_estado(entrada.validated_data["estado"], entrada.validated_data["motivo"])
        except DjangoValidationError as e:
            return Response(errores_del_modelo(e), status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(reserva).data)


# ------------------------------------------------------------------ clientes
class LimiteConsultasClientes(UserRateThrottle):
    """Tope de consultas de clientas por usuaria. Una recepcionista real busca unas pocas por minuto;
    el tope impide recorrer la base completa con un script (por id o con muchas búsquedas), ley 19.628."""
    scope = "clientes"
    rate = "120/min"


class ClienteViewSet(viewsets.ModelViewSet):
    """
    GET  /api/reservas/clientes/?telefono=+56 9 ...   busca por teléfono (se normaliza igual que en Django)
    POST /api/reservas/clientes/                      {"nombre", "telefono", "consentimiento": true}
    GET  /api/reservas/clientes/<id>/
    GET  /api/reservas/clientes/buscar/?q=...          busca por nombre (parecido) o parte del teléfono, máx. 15
    GET  /api/reservas/clientes/<id>/historial/       sus reservas y un resumen por estado
    POST /api/reservas/clientes/<id>/observacion/     {"observacion": "..."} observación interna (texto libre)
    PATCH /api/reservas/clientes/<id>/                {"nombre", "telefono"} corregir sus datos
    POST /api/reservas/clientes/<id>/eliminar-datos/  solo administradora: borra sus datos (ley 21.719)
    Por protección de datos (ley 19.628) no se lista la base completa de clientes: se busca por teléfono
    o, en la pantalla Clientes, por nombre con un mínimo de letras y un máximo de resultados.
    """
    serializer_class = ClienteSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista]
    throttle_classes = [LimiteConsultasClientes]
    http_method_names = ["get", "post", "patch", "head", "options"]
    queryset = Cliente.objects.all()

    def list(self, request, *args, **kwargs):
        if telefono_tiene_caracteres_invalidos(request.query_params.get("telefono", "")):
            return Response({"telefono": [MENSAJE_TELEFONO_CON_LETRAS]}, status=status.HTTP_400_BAD_REQUEST)
        telefono = normalizar_telefono(request.query_params.get("telefono", ""))
        if not telefono:
            return Response({"telefono": "Indique el teléfono a buscar (?telefono=...)."},
                            status=status.HTTP_400_BAD_REQUEST)
        # Un número que no puede existir (incompleto o con dígitos de más) no se busca: se avisa,
        # en vez de ofrecer registrar una clienta con un teléfono que igual sería rechazado.
        if len(telefono) > 15 or not telefono_con_formato_valido(telefono):
            return Response({"telefono": [MENSAJE_TELEFONO_FORMATO]}, status=status.HTTP_400_BAD_REQUEST)
        # 987654321 encuentra a la clienta guardada como +56987654321 (y al revés).
        clientes = Cliente.objects.filter(telefono__in=formas_del_telefono(telefono))
        return Response(self.get_serializer(clientes, many=True).data)

    @action(detail=False, methods=["get"])
    def buscar(self, request):
        """GET /clientes/buscar/?q=valentina  (o ?q=9876) → hasta 15 clientas parecidas, para la pantalla Clientes.

        No lista la base completa (ley 19.628): pide al menos 3 letras o 4 dígitos y omite datos eliminados.
        """
        try:
            clientes, total = buscar_clientes(request.query_params.get("q", ""))
        except ValueError as e:
            return Response({"q": [str(e)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "total": total,
            "resultados": [{"id": c.id, "nombre": c.nombre, "telefono": c.telefono,
                            "tieneObservacion": bool(c.observacion)} for c in clientes],
        })

    @action(detail=True, methods=["post"])
    def observacion(self, request, pk=None):
        """POST /clientes/<id>/observacion/ {"observacion": "texto"} (vacío = se quita). Guarda quién y cuándo."""
        cliente = self.get_object()
        if cliente.datos_eliminados:
            return Response({"detail": "Los datos de esta clienta fueron eliminados."},
                            status=status.HTTP_400_BAD_REQUEST)
        entrada = ObservacionSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            cliente.anotar(entrada.validated_data["observacion"], request.user)
        except DjangoValidationError as e:
            return Response(errores_del_modelo(e), status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(cliente).data)

    @action(detail=True, methods=["post"], url_path="eliminar-datos",
            permission_classes=[IsAuthenticated, EsAdministrador])
    def eliminar_datos(self, request, pk=None):
        """POST /clientes/<id>/eliminar-datos/ → borra nombre, teléfono y observación (ley 21.719, supresión).

        Solo la administradora. Las reservas pasadas se conservan sin datos personales.
        """
        cliente = self.get_object()
        try:
            cliente.eliminar_datos(request.user)
        except DjangoValidationError as e:
            return Response(errores_del_modelo(e), status=status.HTTP_400_BAD_REQUEST)
        return Response(self.get_serializer(cliente).data)

    @action(detail=True, methods=["get"])
    def historial(self, request, pk=None):
        """GET /clientes/<id>/historial/ → sus reservas, de la más nueva a la más antigua, y un resumen por estado.

        La recepcionista ve solo las de su local (RF-22); la administradora, las de todos.
        """
        cliente = self.get_object()
        reservas = (Reserva.objects.filter(cliente=cliente)
                    .select_related("local", "cliente", "especialista", "servicio")
                    .prefetch_related("lineas_adicionales__servicio").order_by("-inicio"))
        if not request.user.es_administrador:
            reservas = reservas.filter(local=request.user.local) if request.user.local_id else reservas.none()
        conteo = {fila["estado"]: fila["total"] for fila in reservas.order_by().values("estado").annotate(total=Count("id"))}
        return Response({
            "cliente": self.get_serializer(cliente).data,
            "resumen": [{"estado": valor, "estado_nombre": nombre, "total": conteo.get(valor, 0)}
                        for valor, nombre in Reserva.Estado.choices],
            "reservas": ReservaSerializer(reservas, many=True).data,
        })


# ------------------------------------------------------------------ catálogo
class ServicioViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/reservas/servicios/ → servicios vigentes (con duración, para calcular el fin).

    No incluye el servicio «Otro» de las ventas: su nombre y precio se escriben a mano al cobrar,
    así que no se puede agendar."""
    serializer_class = ServicioSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista]
    queryset = (Servicio.objects.filter(activo=True)
                .exclude(nombre__iexact="Otro", tipo=Servicio.Tipo.OTRO)
                .order_by("nombre"))


# ------------------------------------------------------------------ locales
class LocalViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/reservas/locales/ → locales con id y nombre, para los selectores de React.

    Solo lectura: los locales se administran desde /admin/ (app locales del repositorio común).
    """
    serializer_class = LocalSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista]
    queryset = Local.objects.order_by("nombre")


# ------------------------------------------------------------------ faltas de especialistas
class AusenciaViewSet(viewsets.ModelViewSet):
    """
    GET    /api/reservas/ausencias/?fecha=&especialista=   faltas registradas
    POST   /api/reservas/ausencias/   {"especialista": id, "fecha": "AAAA-MM-DD", "motivo": "..."}
           → 201 con la falta y "afectadas": sus reservas de ese día, para avisar a las clientas
    DELETE /api/reservas/ausencias/<id>/   quita la falta (se marcó por error): el día vuelve a quedar libre
    Recepción solo ve y marca faltas de especialistas de su local; la administradora, de todos.
    """
    serializer_class = AusenciaSerializer
    permission_classes = [IsAuthenticated, EsRecepcionista]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        qs = AusenciaEspecialista.objects.select_related("especialista", "registrada_por")
        if not user.es_administrador:
            qs = qs.filter(especialista__local=user.local)
        params = self.request.query_params
        if params.get("fecha"):
            qs = qs.filter(fecha=_leer_fecha(params["fecha"]))
        if params.get("especialista", "").isdigit():
            qs = qs.filter(especialista_id=int(params["especialista"]))
        return qs

    def perform_create(self, serializer):
        serializer.save(registrada_por=self.request.user)

    def create(self, request, *args, **kwargs):
        respuesta = super().create(request, *args, **kwargs)
        falta = AusenciaEspecialista.objects.get(pk=respuesta.data["id"])
        afectadas = (Reserva.objects.filter(especialista=falta.especialista, inicio__date=falta.fecha)
                     .exclude(estado__in=Reserva.LIBERAN_HORARIO)
                     .select_related("local", "cliente", "especialista", "servicio")
                     .prefetch_related("lineas_adicionales__servicio").order_by("inicio"))
        respuesta.data["afectadas"] = ReservaSerializer(afectadas, many=True).data
        return respuesta


# ------------------------------------------------------------------ especialistas
class EspecialistaViewSet(viewsets.ModelViewSet):
    """
    Administradora: CRUD de especialistas de todos los locales (?local=<id> para filtrar).
    Recepcionista: solo lectura de las especialistas ACTIVAS de su local (las que puede agendar).
    POST /api/reservas/especialistas/<id>/desactivar/ y /activar/ (no se borran: conservan su historial).
    """
    serializer_class = EspecialistaSerializer
    permission_classes = [IsAuthenticated, LecturaRecepcionEscrituraAdmin, MismoLocal]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        qs = (Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR)
              .select_related("local", "horario")
              .prefetch_related("servicios_asignados__servicio")
              .annotate(futuras=Count("reservas_asignadas", filter=Q(
                  reservas_asignadas__inicio__gte=timezone.now()) & ~Q(
                  reservas_asignadas__estado__in=Reserva.LIBERAN_HORARIO)))
              .order_by("local__nombre", "-is_active", "first_name"))
        if user.es_administrador:
            local = self.request.query_params.get("local", "")
            return qs.filter(local_id=int(local)) if local.isdigit() else qs
        return qs.filter(local=user.local, is_active=True) if user.local_id else qs.none()

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, EsAdministrador])
    def desactivar(self, request, pk=None):
        especialista = self.get_object()
        futuras = reservas_futuras(especialista).count()
        if futuras:
            return Response(
                {"detail": f"{especialista.get_full_name()} tiene {futuras} reserva(s) futura(s). "
                           "Reprográmelas o cancélelas antes de desactivarla."},
                status=status.HTTP_400_BAD_REQUEST)
        especialista.is_active = False
        especialista.save(update_fields=["is_active"])
        return Response(self.get_serializer(self.get_object()).data)

    @action(detail=True, methods=["post"], permission_classes=[IsAuthenticated, EsAdministrador])
    def activar(self, request, pk=None):
        especialista = self.get_object()
        especialista.is_active = True
        especialista.save(update_fields=["is_active"])
        return Response(self.get_serializer(self.get_object()).data)
