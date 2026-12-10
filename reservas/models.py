"""
Módulo «Reservas» del Equipo 4 

Versión inicial: dos tablas, Clienta y Reserva, conectadas con modelos que ya existen
en el repositorio común (Local, Servicio y Usuario con rol Trabajador).
"""
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

# Hasta cuántos días hacia adelante se puede agendar (fechas como el año 2100 son un error de digitación).
MAX_DIAS_ADELANTE = 365


class Cliente(models.Model):
    """Persona que pide la hora. No usa el sistema: la recepcionista la registra."""
    nombre = models.CharField(max_length=100)
    telefono = models.CharField("teléfono", max_length=15, unique=True)
    consentimiento = models.BooleanField(default=False, help_text="Autorizó el uso de sus datos.")
    # Observación interna (pedido del local, en texto libre mientras el profesor indica cómo debe quedar).
    # Debe describir hechos (por ejemplo, «3 inasistencias sin aviso»), no opiniones sobre la persona.
    observacion = models.CharField("observación", max_length=500, blank=True)
    observacion_actualizada = models.DateTimeField("observación actualizada", null=True, blank=True)
    observacion_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                        related_name="observaciones_de_clientes", verbose_name="observación escrita por")
    # Ley 21.719 (derecho de supresión): si la clienta pide borrar sus datos, se borran nombre, teléfono y
    # observación, pero sus reservas pasadas se conservan (las ventas y comisiones dependen de ellas).
    datos_eliminados = models.DateTimeField("datos eliminados el", null=True, blank=True)
    datos_eliminados_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                             blank=True, related_name="clientes_con_datos_eliminados",
                                             verbose_name="datos eliminados por")

    class Meta:
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.telefono})"

    def anotar(self, texto, usuario):
        """Guarda la observación con quién y cuándo la escribió (vacía = se quita)."""
        self.observacion = (texto or "").strip()
        self.observacion_actualizada = timezone.now()
        self.observacion_por = usuario
        self.full_clean(exclude=["telefono"])   # largo máximo; el teléfono no cambia aquí
        self.save(update_fields=["observacion", "observacion_actualizada", "observacion_por"])

    def eliminar_datos(self, usuario):
        """Borra los datos personales a pedido de la clienta (ley 21.719). Las reservas pasadas se conservan.

        No se puede si tiene reservas futuras que ocupan horario: primero hay que suspenderlas.
        """
        if self.datos_eliminados:
            raise ValidationError("Los datos de esta clienta ya fueron eliminados.")
        futuras = (self.reservas.filter(inicio__gte=timezone.now())
                   .exclude(estado__in=Reserva.LIBERAN_HORARIO).exists())
        if futuras:
            raise ValidationError("Tiene reservas futuras. Suspéndelas antes de eliminar sus datos.")
        self.nombre = "Datos eliminados"
        self.telefono = f"X{self.pk}"          # único y no es un teléfono real, así ninguna búsqueda la encuentra
        self.consentimiento = False
        self.observacion, self.observacion_actualizada, self.observacion_por = "", None, None
        self.datos_eliminados, self.datos_eliminados_por = timezone.now(), usuario
        self.save()


class Reserva(models.Model):
    class Estado(models.TextChoices):
        # Nombres del sistema que ya usaba el local (Reservo), para que les resulten familiares.
        # Los valores guardados AGENDADA y CANCELADA se mantienen para no migrar datos ni romper código.
        AGENDADA = "AGENDADA", "No confirmado"        # estado inicial de toda reserva
        CONFIRMADA = "CONFIRMADA", "Confirmado"
        LLEGO = "LLEGO", "Llegó"
        EN_ATENCION = "ATENCION", "En atención"
        ATENDIDA = "ATENDIDA", "Atendido"
        NO_LLEGO = "NO_LLEGO", "No llegó"             # faltó sin avisar
        CANCELADA = "CANCELADA", "Suspendió"          # canceló con aviso (exige motivo)
        ESPERA = "ESPERA", "Lista de espera"

    # Estados que dejan libre el horario para otra clienta (la reserva no se borra: queda en el histórico).
    LIBERAN_HORARIO = (Estado.CANCELADA, Estado.NO_LLEGO, Estado.ESPERA)

    local = models.ForeignKey("locales.Local", on_delete=models.PROTECT, related_name="reservas")
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="reservas")
    especialista = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     related_name="reservas_asignadas", limit_choices_to={"rol": "TRAB"})
    servicio = models.ForeignKey("catalogo.Servicio", on_delete=models.PROTECT, related_name="reservas")
    # Servicios que se hacen seguidos, con la misma especialista (por ejemplo, Manicura + Esmaltado).
    # «servicio» es el primero; la reserva dura la suma de todos.
    servicios_adicionales = models.ManyToManyField("catalogo.Servicio", blank=True, through="ServicioAdicional",
                                                   related_name="reservas_adicionales",
                                                   verbose_name="servicios adicionales")
    inicio = models.DateTimeField()
    fin = models.DateTimeField(blank=True, help_text="Se calcula con la duración de los servicios.")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.AGENDADA)
    motivo_cancelacion = models.CharField("motivo de cancelación", max_length=200, blank=True)

    class Meta:
        verbose_name = "reserva"
        verbose_name_plural = "reservas"
        ordering = ["inicio"]

    def __str__(self):
        return f"{timezone.localtime(self.inicio):%d-%m-%Y %H:%M} · {self.cliente.nombre}"

    @property
    def ocupa_horario(self):
        return self.estado not in self.LIBERAN_HORARIO

    def adicionales(self):
        """Servicios adicionales: los que se están por guardar (_adicionales) o los ya guardados."""
        if hasattr(self, "_adicionales"):
            return list(self._adicionales)
        return [x.servicio for x in self.lineas_adicionales.all()] if self.pk else []

    def guardar_adicionales(self, servicios):
        """Guarda los servicios adicionales en el orden en que se eligieron."""
        self.lineas_adicionales.all().delete()
        ServicioAdicional.objects.bulk_create(
            ServicioAdicional(reserva=self, servicio=s, orden=i) for i, s in enumerate(servicios, start=1))

    def servicios_lista(self):
        """Todos los servicios de la reserva, en orden: el principal y luego los adicionales."""
        return [self.servicio] + self.adicionales() if self.servicio_id else self.adicionales()

    @property
    def servicios_nombre(self):
        """Para mostrar: «Manicura + Esmaltado permanente»."""
        return " + ".join(s.nombre for s in self.servicios_lista())

    @property
    def duracion_total(self):
        """Minutos que dura la reserva: la suma de todos sus servicios."""
        return sum(s.duracion for s in self.servicios_lista())

    def calcular_fin(self):
        """La hora de término sale de la duración de todos los servicios (en minutos)."""
        return self.inicio + timedelta(minutes=self.duracion_total)

    def _horario_cambio(self):
        """¿Es nueva o cambió de hora (reprogramar)? Solo entonces se revisan horario y asistencia,
        para que un horario creado después no impida cambiar el estado de reservas antiguas."""
        if self._state.adding or not self.pk:
            return True
        anterior = Reserva.objects.filter(pk=self.pk).values("inicio", "fin").first()
        return anterior is None or anterior["inicio"] != self.inicio or anterior["fin"] != self.fin

    def clean(self):
        """Reglas que revisan el admin y los formularios antes de guardar."""
        if self.inicio and self.servicio_id:
            self.fin = self.calcular_fin()
        if self.especialista_id and self.local_id and self.especialista.local_id != self.local_id:
            raise ValidationError({"especialista": "La especialista no pertenece a este local."})
        if self._state.adding and self.cliente_id and self.cliente.datos_eliminados:
            raise ValidationError({"cliente": "Los datos de esta clienta fueron eliminados: regístrela de nuevo."})
        # La especialista solo trabaja en los servicios que se le asignaron (se revisa al agendar).
        # Las especialistas antiguas que aún no tienen servicios asignados pueden hacer cualquiera.
        if self._state.adding and self.especialista_id and self.servicio_id:
            asignados = EspecialistaServicio.objects.filter(especialista_id=self.especialista_id)
            if asignados.exists() and not asignados.filter(servicio_id=self.servicio_id).exists():
                raise ValidationError({"servicio": "La especialista no realiza este servicio. "
                                                   "Asígnaselo en Especialistas si corresponde."})
        # Servicios adicionales: sin repetir y solo los que realiza la especialista.
        if self._state.adding and hasattr(self, "_adicionales") and self.servicio_id:
            ids = [s.pk for s in self._adicionales]
            if self.servicio_id in ids or len(ids) != len(set(ids)):
                raise ValidationError({"servicios_adicionales": "Un servicio aparece repetido en la reserva."})
            asignados = set(EspecialistaServicio.objects.filter(especialista_id=self.especialista_id)
                            .values_list("servicio_id", flat=True))
            ajenos = [s.nombre for s in self._adicionales if asignados and s.pk not in asignados]
            if ajenos:
                raise ValidationError({"servicios_adicionales":
                                       f"La especialista no realiza: {', '.join(ajenos)}."})
        # Fechas posibles: no se agenda ni se reprograma a una hora que ya pasó (se acepta el bloque
        # de 30 minutos en curso, para atender a quien llega sin hora) ni a más de un año.
        # _permitir_pasado: solo para cargar los datos de prueba del día, que empiezan a las 10:00.
        if self.inicio and self._horario_cambio() and not getattr(self, "_permitir_pasado", False):
            ahora = timezone.localtime()
            bloque_actual = ahora.replace(minute=0 if ahora.minute < 30 else 30, second=0, microsecond=0)
            if self.inicio < bloque_actual:
                raise ValidationError({"inicio": "No se puede agendar en una fecha u hora que ya pasó."})
            if self.inicio > ahora + timedelta(days=MAX_DIAS_ADELANTE):
                raise ValidationError({"inicio": "Solo se puede agendar hasta un año hacia adelante."})
        # Horario de la especialista (inicio, término y desayuno) y su asistencia de hoy.
        if self.especialista_id and self.inicio and self.fin and self.ocupa_horario and self._horario_cambio():
            from .horarios import motivo_bloqueo        # import local: horarios usa este modelo
            # _sin_asistencia: solo para cargar los datos de prueba sin depender de las marcas del día
            motivo = motivo_bloqueo(self.especialista, self.inicio, self.fin,
                                    con_asistencia=not getattr(self, "_sin_asistencia", False))
            if motivo:
                raise ValidationError({"inicio": motivo})
        # Cero topes: no puede haber otra reserva que ocupe el horario de la misma especialista.
        # Una reserva suspendida, de una clienta que no llegó o en lista de espera no ocupa el horario.
        if self.especialista_id and self.inicio and self.fin and self.ocupa_horario:
            choques = (Reserva.objects
                       .filter(especialista_id=self.especialista_id, inicio__lt=self.fin, fin__gt=self.inicio)
                       .exclude(estado__in=self.LIBERAN_HORARIO)
                       .exclude(pk=self.pk))
            if choques.exists():
                raise ValidationError({"inicio": "La especialista ya tiene una reserva en ese horario."})

    def save(self, *args, **kwargs):
        if not self.fin:
            self.fin = self.calcular_fin()
        super().save(*args, **kwargs)

    def reprogramar(self, nuevo_inicio):
        """Mueve la reserva a otra hora (tarea 2.1).

        El bloque anterior queda libre solo: el bloque ES el par inicio–fin de esta fila,
        así que al cambiar esas dos horas el hueco viejo deja de estar ocupado.
        Si el nuevo horario no es válido, la reserva vuelve a sus horas originales.
        """
        if self.estado == self.Estado.CANCELADA:
            raise ValidationError("No se puede reprogramar una reserva cancelada.")
        if self.estado == self.Estado.ATENDIDA:
            raise ValidationError("No se puede reprogramar una reserva ya atendida.")

        inicio_anterior, fin_anterior = self.inicio, self.fin
        self.inicio = nuevo_inicio
        self.fin = self.calcular_fin()
        try:
            self.full_clean()  # vuelve a validar topes (clean() ignora a la propia reserva)
        except ValidationError:
            self.inicio, self.fin = inicio_anterior, fin_anterior
            raise
        self.save()

    def cancelar(self, motivo):
        """Cancela con motivo. La reserva no se borra: queda el registro y el bloque se libera."""
        if self.estado == self.Estado.CANCELADA:
            raise ValidationError("La reserva ya está cancelada.")
        if self.estado == self.Estado.ATENDIDA:
            raise ValidationError("No se puede cancelar una reserva ya atendida.")
        if not (motivo or "").strip():
            raise ValidationError("Indique el motivo de la cancelación.")
        self.estado = self.Estado.CANCELADA
        self.motivo_cancelacion = motivo.strip()
        self.save()

    def cambiar_estado(self, nuevo, motivo=""):
        """Cambia el estado desde la agenda o el detalle (menú de clic derecho, como en Reservo).

        - «Suspendió» usa cancelar(): exige motivo.
        - Si la reserva vuelve a ocupar el horario (por ejemplo, de «No llegó» a «Llegó»), se revisa
          que el horario siga libre; si otra clienta ya lo tomó, no se cambia y se avisa.
        """
        if nuevo not in self.Estado.values:
            raise ValidationError({"estado": "Estado no válido."})
        if nuevo == self.estado:
            return
        if nuevo == self.Estado.CANCELADA:
            self.cancelar(motivo)
            return

        anterior, motivo_anterior = self.estado, self.motivo_cancelacion
        self.estado = nuevo
        if anterior == self.Estado.CANCELADA:
            self.motivo_cancelacion = ""   # vuelve a estar vigente
        try:
            self.full_clean()
        except ValidationError:
            self.estado, self.motivo_cancelacion = anterior, motivo_anterior
            raise
        self.save()


class EspecialistaServicio(models.Model):
    """Servicios que realiza cada especialista y su % de comisión en cada uno.

    La comisión no es del servicio ni solo de la especialista: la dueña la define para cada par
    (por ejemplo, Fernanda cobra 5 % en Manicura y 12 % en Depilación). Se asignan al crear la
    especialista y después se pueden agregar, quitar o cambiar. Solo servicios (los productos son de Ventas).
    """
    especialista = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                     related_name="servicios_asignados", limit_choices_to={"rol": "TRAB"})
    servicio = models.ForeignKey("catalogo.Servicio", on_delete=models.PROTECT, related_name="especialistas_asignadas")
    porcentaje_comision = models.DecimalField(
        "% de comisión", max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)])

    class Meta:
        verbose_name = "servicio de la especialista"
        verbose_name_plural = "servicios de las especialistas"
        ordering = ["servicio__nombre"]
        constraints = [models.UniqueConstraint(fields=["especialista", "servicio"],
                                               name="servicio_unico_por_especialista")]

    def __str__(self):
        return f"{self.especialista} · {self.servicio} ({self.porcentaje_comision} %)"


class ServicioAdicional(models.Model):
    """Servicio adicional de una reserva, con su orden (se hacen seguidos, con la misma especialista)."""
    reserva = models.ForeignKey(Reserva, on_delete=models.CASCADE, related_name="lineas_adicionales")
    servicio = models.ForeignKey("catalogo.Servicio", on_delete=models.PROTECT)
    orden = models.PositiveSmallIntegerField(default=1)

    class Meta:
        verbose_name = "servicio adicional"
        verbose_name_plural = "servicios adicionales"
        ordering = ["orden"]
        constraints = [models.UniqueConstraint(fields=["reserva", "servicio"], name="servicio_adicional_unico")]

    def __str__(self):
        return f"{self.reserva} + {self.servicio}"


class HorarioEspecialista(models.Model):
    """Horario de trabajo de una especialista, igual todos los días: inicio, término y desayuno.

    La agenda no deja agendar fuera de ese horario ni durante el desayuno. Si una especialista
    no tiene horario, se usa el horario de atención del local (como antes).
    """
    especialista = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                        related_name="horario", limit_choices_to={"rol": "TRAB"})
    hora_inicio = models.TimeField("hora de inicio")
    hora_termino = models.TimeField("hora de término")
    desayuno_inicio = models.TimeField("inicio del desayuno", null=True, blank=True)
    desayuno_fin = models.TimeField("fin del desayuno", null=True, blank=True)

    class Meta:
        verbose_name = "horario de la especialista"
        verbose_name_plural = "horarios de las especialistas"

    def __str__(self):
        return f"{self.especialista} · {self.texto}"

    @property
    def texto(self):
        t = f"{self.hora_inicio:%H:%M} a {self.hora_termino:%H:%M}"
        if self.desayuno_inicio and self.desayuno_fin:
            t += f" · desayuno {self.desayuno_inicio:%H:%M} a {self.desayuno_fin:%H:%M}"
        return t

    def clean(self):
        errores = {}
        if self.hora_inicio and self.hora_termino and self.hora_inicio >= self.hora_termino:
            errores["hora_termino"] = "La hora de término debe ser posterior a la de inicio."
        if (self.desayuno_inicio is None) != (self.desayuno_fin is None):
            errores["desayuno_fin"] = "Indica el inicio y el fin del desayuno, o deja ambos vacíos."
        elif self.desayuno_inicio and self.desayuno_fin:
            if self.desayuno_inicio >= self.desayuno_fin:
                errores["desayuno_fin"] = "El fin del desayuno debe ser posterior a su inicio."
            elif self.hora_inicio and self.hora_termino and not (
                    self.hora_inicio <= self.desayuno_inicio and self.desayuno_fin <= self.hora_termino):
                errores["desayuno_inicio"] = "El desayuno debe quedar dentro del horario de trabajo."
        if errores:
            raise ValidationError(errores)



class AusenciaEspecialista(models.Model):
    """Día en que la especialista falta (Edson). Bloquea su agenda todo ese día.

    La marcan recepción o la administradora, también por adelantado. Sus reservas de ese día no
    se borran ni se suspenden solas: quedan en la agenda para avisar a cada clienta por WhatsApp y
    reprogramarla o suspenderla. Si se marcó por error, se quita y el día vuelve a quedar disponible.
    """
    especialista = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="ausencias",
                                     limit_choices_to={"rol": "TRAB"}, verbose_name="especialista")
    fecha = models.DateField("fecha")
    motivo = models.CharField("motivo", max_length=200, blank=True, help_text="Ej.: licencia médica, avisó que no viene.")
    registrada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                       related_name="ausencias_registradas", verbose_name="registrada por")
    creada = models.DateTimeField("registrada el", auto_now_add=True)

    class Meta:
        verbose_name = "falta de especialista"
        verbose_name_plural = "faltas de especialistas"
        ordering = ["-fecha"]
        constraints = [models.UniqueConstraint(fields=["especialista", "fecha"], name="una_falta_por_dia")]

    def __str__(self):
        return f"{self.especialista} · falta el {self.fecha:%d/%m/%Y}"
