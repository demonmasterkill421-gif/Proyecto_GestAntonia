"""Verificación en dos pasos (MFA) por aplicación autenticadora (TOTP).

Diseño:
- ConfiguracionMFA guarda el secreto TOTP de un usuario y si el segundo factor está activo.
  El secreto es la semilla que comparte el servidor con la app del teléfono (Google Authenticator,
  Authy, etc.) para generar el código de 6 dígitos que cambia cada 30 segundos.
- CodigoRespaldoMFA guarda códigos de un solo uso (con hash, nunca en texto plano) para entrar si
  se pierde el teléfono.
"""
from django.conf import settings
from django.db import models


class ConfiguracionMFA(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mfa",
    )
    secreto = models.CharField(max_length=64)  # base32; semilla TOTP
    activado = models.BooleanField(default=False)
    creado = models.DateTimeField(auto_now_add=True)
    activado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "configuración MFA"
        verbose_name_plural = "configuraciones MFA"

    def __str__(self):
        estado = "activo" if self.activado else "pendiente"
        return f"MFA de {self.usuario} ({estado})"


class CodigoRespaldoMFA(models.Model):
    configuracion = models.ForeignKey(
        ConfiguracionMFA, on_delete=models.CASCADE, related_name="codigos_respaldo",
    )
    hash = models.CharField(max_length=128)  # hash del código (como una contraseña)
    usado = models.BooleanField(default=False)

    class Meta:
        verbose_name = "código de respaldo MFA"
        verbose_name_plural = "códigos de respaldo MFA"
