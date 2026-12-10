"""Serializers de la API de Reservas (2.17 · Edson).

Regla del módulo: la lógica de negocio vive en el modelo y en los formularios que ya existen.
Aquí solo se traducen datos JSON ↔ objetos y se llama a esa lógica:
  - Reserva nueva: Reserva.full_clean() → Reserva.clean() (cero topes y especialista del local).
  - Horarios sugeridos ante un tope: disponibilidad.horarios_libres_cercanos().
  - Cliente: normalizar_telefono() de views_clientes (conserva el + inicial) y consentimiento obligatorio.
  - Especialista: EspecialistaForm (clave segura, local obligatorio, no cambiar de local con reservas futuras).
  - Reserva con varios servicios: servicios_adicionales (misma especialista, seguidos; dura la suma).
  - Horario de la especialista: HorarioEspecialista (inicio, término y desayuno), anidado en Especialista.
"""
import re

from django.core.exceptions import NON_FIELD_ERRORS
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from catalogo.models import Servicio
from locales.models import Local
from usuarios.models import Usuario

from .disponibilidad import horarios_libres_cercanos
from .forms_especialistas import EspecialistaForm
from .models import AusenciaEspecialista, Cliente, EspecialistaServicio, HorarioEspecialista, Reserva
from .views_clientes import normalizar_telefono

_FECHA_HORA = serializers.DateTimeField()


# ------------------------------------------------------------------ utilidades
def errores_del_modelo(error, especialista=None, servicio=None, inicio=None, duracion_min=None):
    """Pasa un ValidationError de Django al formato de DRF.

    Si el error es un tope de horario (marca el campo «inicio»), agrega los horarios libres
    más cercanos del mismo día, igual que la pantalla de nueva reserva (HU-03, CA-2).
    """
    if hasattr(error, "error_dict"):
        datos = {("detail" if campo == NON_FIELD_ERRORS else campo): mensajes
                 for campo, mensajes in error.message_dict.items()}
    else:
        datos = {"detail": error.messages}
    if "inicio" in datos and especialista and servicio and inicio:
        datos["sugerencias"] = [_FECHA_HORA.to_representation(h)
                                for h in horarios_libres_cercanos(especialista, servicio, inicio,
                                                                  duracion_min=duracion_min)]
    return datos


# Lo único que se permite escribir en un teléfono: números, espacios, guiones, puntos, paréntesis
# y un + al inicio. Una letra («9123a5678») es un error de tipeo y se avisa, en vez de borrarla en silencio.
_TELEFONO_PERMITIDO = re.compile(r"^\s*\+?[\d\s().-]*$")
MENSAJE_TELEFONO_CON_LETRAS = "El teléfono solo puede tener números (además de espacios, guiones y un + al inicio)."
MENSAJE_TELEFONO_FORMATO = ("Ingrese un número chileno de 9 dígitos (por ejemplo, 9 1234 5678 o +56 9 1234 5678) "
                            "o uno extranjero con + y el código de su país.")


def telefono_tiene_caracteres_invalidos(valor):
    return not _TELEFONO_PERMITIDO.match(str(valor or ""))


def _nacional_chileno(limpio):
    """Los 9 dígitos nacionales si el teléfono (ya normalizado) es chileno; None si es extranjero o no calza.

    Chile: 9 dígitos después del 56 (celulares 9XXXXXXXX y fijos con código de área), escrito
    como 9XXXXXXXX, 56XXXXXXXXX o +56XXXXXXXXX.
    """
    digitos = limpio.lstrip("+")
    if limpio.startswith("+56") or (not limpio.startswith("+") and len(digitos) == 11 and digitos.startswith("56")):
        nacional = digitos[2:]
    elif limpio.startswith("+"):
        return None
    else:
        nacional = digitos
    return nacional if len(nacional) == 9 and nacional[0] in "23456789" else None


def telefono_con_formato_valido(limpio):
    """¿El teléfono ya normalizado (solo dígitos, con un + inicial opcional) tiene un formato real?
    Chileno (ver _nacional_chileno) o extranjero: + y entre 8 y 15 dígitos (E.164)."""
    if _nacional_chileno(limpio):
        return True
    return limpio.startswith("+") and not limpio.startswith("+56") and 8 <= len(limpio) - 1 <= 15


def telefono_para_guardar(limpio):
    """Un número chileno se guarda siempre igual (+56 y sus 9 dígitos), lo escriba como lo escriba la recepcionista."""
    nacional = _nacional_chileno(limpio)
    return f"+56{nacional}" if nacional else limpio


def error_de_nombre(valor):
    """Un nombre de persona: letras (con tilde o ñ), espacios, guion, apóstrofo o punto.
    Rechaza números, símbolos, emojis o código, que son errores de digitación. Devuelve el mensaje o None."""
    if any(c.isdigit() for c in valor):
        return "El nombre no puede tener números."
    if not any(c.isalpha() for c in valor) or not all(c.isalpha() or c in " '’-." for c in valor):
        return "El nombre solo puede tener letras, espacios, guion, apóstrofo o punto."
    return None


def formas_del_telefono(limpio):
    """Cómo puede estar guardado un mismo número. Las clientas anteriores quedaron como se escribieron
    (987654321 o +56987654321), así que la búsqueda y el control de repetidos revisan todas las formas."""
    nacional = _nacional_chileno(limpio)
    return [f"+56{nacional}", f"56{nacional}", nacional] if nacional else [limpio]


# ------------------------------------------------------------------ catálogo
class ServicioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Servicio
        fields = ["id", "nombre", "precio", "duracion", "tipo"]


# ------------------------------------------------------------------ locales
class LocalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Local
        fields = ["id", "nombre", "ubicacion", "estado"]


# ------------------------------------------------------------------ clientes
class ClienteSerializer(serializers.ModelSerializer):
    # Se acepta el teléfono con espacios o guiones; se guarda limpio (máximo 15 caracteres).
    telefono = serializers.CharField(max_length=30)
    observacion_por_nombre = serializers.SerializerMethodField()

    def get_observacion_por_nombre(self, obj):
        u = obj.observacion_por
        return (u.get_full_name() or u.email) if u else None

    class Meta:
        model = Cliente
        fields = ["id", "nombre", "telefono", "consentimiento",
                  "observacion", "observacion_actualizada", "observacion_por_nombre", "datos_eliminados"]
        read_only_fields = ["observacion", "observacion_actualizada", "datos_eliminados"]
        # Obligatorio al registrar (leyes 19.628 y 21.719): sin este campo la clienta quedaba sin consentimiento.
        extra_kwargs = {"consentimiento": {"required": True}}

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("Ingrese el nombre.")
        error = error_de_nombre(valor)
        if error:
            raise serializers.ValidationError(error)
        return valor

    def validate(self, attrs):
        if self.instance is not None and self.instance.datos_eliminados:
            raise serializers.ValidationError({"detail": "Los datos de esta clienta fueron eliminados."})
        return attrs

    def validate_telefono(self, valor):
        if telefono_tiene_caracteres_invalidos(valor):
            raise serializers.ValidationError(MENSAJE_TELEFONO_CON_LETRAS)
        limpio = normalizar_telefono(valor)
        if not limpio or limpio == "+":
            raise serializers.ValidationError("Ingrese un teléfono válido.")
        if len(limpio) > 15:
            raise serializers.ValidationError("El teléfono no puede tener más de 15 caracteres.")
        if not telefono_con_formato_valido(limpio):
            raise serializers.ValidationError(MENSAJE_TELEFONO_FORMATO)
        formas = formas_del_telefono(limpio)
        # Al corregir solo el nombre, el teléfono llega igual al que ya tiene la clienta: se deja tal cual,
        # sin revisar repetidos. Así se puede guardar aunque existan clientas antiguas registradas
        # con el mismo número escrito de otra forma (antes del arreglo del 01/12).
        if self.instance is not None and self.instance.telefono in formas:
            return self.instance.telefono
        repetido = Cliente.objects.filter(telefono__in=formas)
        if self.instance:
            repetido = repetido.exclude(pk=self.instance.pk)
        if repetido.exists():
            raise serializers.ValidationError("Ese teléfono ya está registrado en el sistema.")
        return telefono_para_guardar(limpio)

    def validate_consentimiento(self, valor):
        # Leyes 19.628 y 21.719: sin consentimiento no se registran datos personales.
        if not valor:
            raise serializers.ValidationError("Debe aceptar el consentimiento para cumplir la ley de datos.")
        return valor


# ------------------------------------------------------------------ reservas
class ReservaSerializer(serializers.ModelSerializer):
    local_nombre = serializers.CharField(source="local.nombre", read_only=True)
    cliente_nombre = serializers.CharField(source="cliente.nombre", read_only=True)
    cliente_telefono = serializers.CharField(source="cliente.telefono", read_only=True)
    cliente_observacion = serializers.CharField(source="cliente.observacion", read_only=True)
    especialista_nombre = serializers.SerializerMethodField()
    # Con varios servicios: «Manicura + Esmaltado permanente» (así se ve igual en la agenda y el detalle)
    servicio_nombre = serializers.CharField(source="servicios_nombre", read_only=True)
    servicios = serializers.SerializerMethodField()
    duracion_total = serializers.IntegerField(read_only=True)
    estado_nombre = serializers.CharField(source="get_estado_display", read_only=True)
    ocupa_horario = serializers.BooleanField(read_only=True)
    # Al agendar solo se ofrecen especialistas activas y servicios vigentes (igual que ReservaForm).
    especialista = serializers.PrimaryKeyRelatedField(
        queryset=Usuario.objects.filter(rol=Usuario.Rol.TRABAJADOR, is_active=True))
    servicio = serializers.PrimaryKeyRelatedField(queryset=Servicio.objects.filter(activo=True))
    servicios_adicionales = serializers.PrimaryKeyRelatedField(
        queryset=Servicio.objects.filter(activo=True), many=True, required=False)

    class Meta:
        model = Reserva
        fields = ["id", "local", "local_nombre", "cliente", "cliente_nombre", "cliente_telefono", "cliente_observacion",
                  "especialista", "especialista_nombre", "servicio", "servicio_nombre",
                  "servicios_adicionales", "servicios", "duracion_total",
                  "inicio", "fin", "estado", "estado_nombre", "ocupa_horario", "motivo_cancelacion"]
        read_only_fields = ["fin", "estado", "motivo_cancelacion"]
        extra_kwargs = {"local": {"required": False}}

    def get_especialista_nombre(self, obj):
        return obj.especialista.get_full_name() or obj.especialista.email

    def get_servicios(self, obj):
        return [{"id": s.pk, "nombre": s.nombre, "duracion": s.duracion} for s in obj.servicios_lista()]

    @transaction.atomic
    def create(self, validated_data):
        adicionales = validated_data.pop("servicios_adicionales", [])
        reserva = Reserva(**validated_data)
        reserva._adicionales = adicionales   # Reserva.clean() los usa para la duración y las reglas
        try:
            reserva.full_clean()          # cero topes, especialista del local, sus servicios y su horario
        except DjangoValidationError as e:
            raise serializers.ValidationError(
                errores_del_modelo(e, reserva.especialista, reserva.servicio, reserva.inicio,
                                   duracion_min=reserva.duracion_total))
        reserva.save()
        reserva.guardar_adicionales(adicionales)
        del reserva._adicionales
        return reserva


class AusenciaSerializer(serializers.ModelSerializer):
    """Falta de una especialista en un día (la marcan recepción o administración)."""
    especialista_nombre = serializers.SerializerMethodField()
    registrada_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = AusenciaEspecialista
        fields = ["id", "especialista", "especialista_nombre", "fecha", "motivo", "registrada_por_nombre", "creada"]
        read_only_fields = ["creada"]
        # La regla «una falta por día» se valida abajo con un mensaje claro
        validators = []

    def get_especialista_nombre(self, obj):
        return obj.especialista.get_full_name() or obj.especialista.email

    def get_registrada_por_nombre(self, obj):
        u = obj.registrada_por
        return (u.get_full_name() or u.email) if u else None

    def validate_especialista(self, especialista):
        if especialista.rol != Usuario.Rol.TRABAJADOR:
            raise serializers.ValidationError("Elige una especialista.")
        user = self.context["request"].user
        if not user.es_administrador and especialista.local_id != user.local_id:
            raise serializers.ValidationError("La especialista es de otro local.")
        return especialista

    def validate_fecha(self, fecha):
        if fecha < timezone.localdate():
            raise serializers.ValidationError("No se puede marcar una falta en un día que ya pasó.")
        return fecha

    def validate(self, attrs):
        if AusenciaEspecialista.objects.filter(especialista=attrs["especialista"], fecha=attrs["fecha"]).exists():
            raise serializers.ValidationError({"fecha": "Ya tiene una falta registrada ese día."})
        return attrs


class ReprogramarSerializer(serializers.Serializer):
    inicio = serializers.DateTimeField()


class CancelarSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=200, allow_blank=True)


class ObservacionSerializer(serializers.Serializer):
    observacion = serializers.CharField(max_length=500, allow_blank=True)


class EstadoSerializer(serializers.Serializer):
    estado = serializers.ChoiceField(choices=Reserva.Estado.choices)
    motivo = serializers.CharField(max_length=200, allow_blank=True, required=False, default="")


# ------------------------------------------------------------------ especialistas
class ServicioAsignadoSerializer(serializers.ModelSerializer):
    """Un servicio que realiza la especialista y su % de comisión en ese servicio."""
    servicio = serializers.PrimaryKeyRelatedField(queryset=Servicio.objects.filter(activo=True))
    servicio_nombre = serializers.CharField(source="servicio.nombre", read_only=True)

    class Meta:
        model = EspecialistaServicio
        fields = ["servicio", "servicio_nombre", "porcentaje_comision"]


class HorarioSerializer(serializers.ModelSerializer):
    """Horario de trabajo de la especialista (igual todos los días). Las reglas están en HorarioEspecialista.clean()."""
    texto = serializers.CharField(read_only=True)

    class Meta:
        model = HorarioEspecialista
        fields = ["hora_inicio", "hora_termino", "desayuno_inicio", "desayuno_fin", "texto"]
        extra_kwargs = {"desayuno_inicio": {"required": False, "allow_null": True},
                        "desayuno_fin": {"required": False, "allow_null": True}}

    def validate(self, attrs):
        try:
            HorarioEspecialista(**attrs).clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict)
        return attrs


class EspecialistaSerializer(serializers.ModelSerializer):
    """Especialista = Usuario con rol Trabajador. La validación y el guardado los hace EspecialistaForm."""
    nombre = serializers.CharField(source="first_name", required=False)
    apellido = serializers.CharField(source="last_name", required=False)
    local_nombre = serializers.CharField(source="local.nombre", read_only=True, default=None)
    activa = serializers.BooleanField(source="is_active", read_only=True)
    reservas_futuras = serializers.IntegerField(source="futuras", read_only=True, default=None)
    clave = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})
    # Servicios que realiza y su comisión en cada uno: [{"servicio": 3, "porcentaje_comision": "12"}, ...]
    servicios = ServicioAsignadoSerializer(source="servicios_asignados", many=True, required=False)
    # Horario de trabajo: {"hora_inicio": "09:00", "hora_termino": "18:00", "desayuno_inicio": "11:00", ...}
    # null = sin horario (se puede agendar en todo el horario del local).
    horario = HorarioSerializer(required=False, allow_null=True)

    # Nombres de la API ↔ nombres de EspecialistaForm, para devolver los errores con el nombre correcto.
    _A_FORM = {"nombre": "first_name", "apellido": "last_name", "email": "email", "local": "local",
               "cargo": "cargo", "porcentaje_comision": "porcentaje_comision", "clave": "clave"}

    class Meta:
        model = Usuario
        fields = ["id", "nombre", "apellido", "email", "local", "local_nombre", "cargo",
                  "porcentaje_comision", "servicios", "horario", "activa", "reservas_futuras", "clave"]
        extra_kwargs = {"email": {"validators": []}}   # lo valida el formulario (correo único)

    def validate(self, attrs):
        self._horario = attrs.pop("horario", "no-viene")   # None = quitar el horario
        servicios = attrs.pop("servicios_asignados", None)
        errores_servicios = self._revisar_servicios(servicios)
        datos = {}
        if self.instance is not None:      # en PATCH se completan los campos que no vienen
            for campo in ("first_name", "last_name", "email", "cargo", "porcentaje_comision"):
                datos[campo] = getattr(self.instance, campo)
            datos["local"] = self.instance.local_id
        for campo, valor in attrs.items():
            datos[campo] = valor.pk if campo == "local" and valor is not None else valor

        form = EspecialistaForm(data=datos, instance=self.instance)
        errores = {}
        if not form.is_valid():
            del_form = {v: k for k, v in self._A_FORM.items()}
            errores = {del_form.get(campo, "detail" if campo == NON_FIELD_ERRORS else campo): mensajes
                       for campo, mensajes in form.errors.items()}
        if errores_servicios:
            errores["servicios"] = errores_servicios
        if errores:
            raise serializers.ValidationError(errores)
        self._form = form
        self._servicios = servicios
        return attrs

    def validate_email(self, valor):
        # El correo también es el nombre de usuario, que admite hasta 150 caracteres: más largo daba un error 500.
        if len(valor) > 150:
            raise serializers.ValidationError("El correo no puede tener más de 150 caracteres.")
        return valor

    def _revisar_servicios(self, servicios):
        """Al crear: al menos un servicio. Al editar: no repetir ni quitar uno con reservas futuras."""
        if servicios is None:
            return ["Asigna al menos un servicio que realice la especialista."] if self.instance is None else []
        if not servicios:
            return ["La especialista debe realizar al menos un servicio."]
        ids = [s["servicio"].pk for s in servicios]
        if len(ids) != len(set(ids)):
            return ["Un servicio aparece repetido."]
        if self.instance is not None:
            quitados = set(self.instance.servicios_asignados.values_list("servicio_id", flat=True)) - set(ids)
            ocupados = (Reserva.objects.filter(especialista=self.instance, servicio_id__in=quitados,
                                               inicio__gte=timezone.now())
                        .exclude(estado__in=Reserva.LIBERAN_HORARIO).order_by()
                        .values_list("servicio__nombre", flat=True).distinct())
            if ocupados:
                return [f"No se puede quitar {', '.join(sorted(ocupados))}: tiene reservas futuras de ese servicio. "
                        "Reprográmalas o suspéndelas primero."]
        return []

    def _guardar_servicios(self, especialista):
        if self._servicios is None:
            return
        nuevos = {s["servicio"].pk: s["porcentaje_comision"] for s in self._servicios}
        especialista.servicios_asignados.exclude(servicio_id__in=nuevos).delete()
        for servicio_id, porcentaje in nuevos.items():
            EspecialistaServicio.objects.update_or_create(
                especialista=especialista, servicio_id=servicio_id, defaults={"porcentaje_comision": porcentaje})

    def _guardar_horario(self, especialista):
        if self._horario == "no-viene":
            return
        if self._horario is None:
            HorarioEspecialista.objects.filter(especialista=especialista).delete()
        else:
            HorarioEspecialista.objects.update_or_create(especialista=especialista, defaults=self._horario)
        especialista.refresh_from_db()

    @transaction.atomic
    def create(self, validated_data):
        especialista = self._form.save()
        self._guardar_servicios(especialista)
        self._guardar_horario(especialista)
        return especialista

    @transaction.atomic
    def update(self, instance, validated_data):
        especialista = self._form.save()
        self._guardar_servicios(especialista)
        self._guardar_horario(especialista)
        return especialista

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request and not request.user.es_administrador:   # la recepcionista ve qué servicios hace, no cuánto gana
            for servicio in data["servicios"]:
                servicio.pop("porcentaje_comision", None)
        return data
