from django.contrib import admin

from .models import AusenciaEspecialista, Cliente, EspecialistaServicio, HorarioEspecialista, Reserva, ServicioAdicional


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("nombre", "telefono", "consentimiento", "observacion", "datos_eliminados")
    search_fields = ("nombre", "telefono")


class ServicioAdicionalInline(admin.TabularInline):
    model = ServicioAdicional
    extra = 0


@admin.register(Reserva)
class ReservaAdmin(admin.ModelAdmin):
    list_display = ("inicio", "local", "especialista", "cliente", "servicio", "estado")
    inlines = [ServicioAdicionalInline]
    list_filter = ("local", "estado")
    readonly_fields = ("fin",)


@admin.register(EspecialistaServicio)
class EspecialistaServicioAdmin(admin.ModelAdmin):
    list_display = ("especialista", "servicio", "porcentaje_comision")
    list_filter = ("servicio",)
    search_fields = ("especialista__first_name", "especialista__last_name", "especialista__email")


@admin.register(HorarioEspecialista)
class HorarioEspecialistaAdmin(admin.ModelAdmin):
    list_display = ("especialista", "hora_inicio", "hora_termino", "desayuno_inicio", "desayuno_fin")


@admin.register(AusenciaEspecialista)
class AusenciaEspecialistaAdmin(admin.ModelAdmin):
    list_display = ("especialista", "fecha", "motivo", "registrada_por")
    list_filter = ("fecha",)
    search_fields = ("especialista__first_name", "especialista__last_name", "motivo")
