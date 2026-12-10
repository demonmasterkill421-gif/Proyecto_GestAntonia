"""API de la verificación en dos pasos (MFA).

Alta y gestión (requieren sesión de administradora):
  GET  /api/mfa/estado/       ¿está activo? ¿cuántos códigos de respaldo quedan?
  POST /api/mfa/configurar/   genera el secreto y el QR (aún sin activar)
  POST /api/mfa/activar/      confirma con un código; devuelve los códigos de respaldo
  POST /api/mfa/desactivar/   apaga el segundo factor (pide un código válido)

Segundo paso del inicio de sesión (sin sesión todavía):
  POST /api/mfa/verificar/    {mfa_token, codigo} -> entrega los tokens JWT
"""
from rest_framework import status
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from usuarios.api import datos_usuario
from usuarios.models import Usuario

from . import servicio


class PuedeGestionarMFA(BasePermission):
    """La administradora y la recepcionista pueden gestionar su propio segundo factor."""
    message = "No tiene permiso para gestionar la verificación en dos pasos."

    def has_permission(self, request, view):
        u = request.user
        if not (u and u.is_authenticated):
            return False
        return getattr(u, "es_administrador", False) or getattr(u, "rol", None) == Usuario.Rol.RECEPCIONISTA


class EstadoMFAView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({
            "activado": servicio.mfa_activo(request.user),
            "codigos_respaldo_restantes": servicio.codigos_respaldo_restantes(request.user),
        })


class ConfigurarMFAView(APIView):
    permission_classes = [IsAuthenticated, PuedeGestionarMFA]

    def post(self, request):
        cfg, _ = servicio.iniciar_configuracion(request.user)
        if cfg.activado:
            return Response(
                {"detail": "La verificación en dos pasos ya está activa."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({
            "secreto": cfg.secreto,
            "uri": servicio.uri_aprovisionamiento(request.user, cfg),
        })


class ActivarMFAView(APIView):
    permission_classes = [IsAuthenticated, PuedeGestionarMFA]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    def post(self, request):
        codigos = servicio.activar(request.user, request.data.get("codigo"))
        if codigos is None:
            return Response(
                {"detail": "El código no es válido. Revise la hora de su teléfono e intente de nuevo."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response({
            "detail": "Verificación en dos pasos activada.",
            "codigos_respaldo": codigos,
        })


class DesactivarMFAView(APIView):
    permission_classes = [IsAuthenticated, PuedeGestionarMFA]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    def post(self, request):
        if not servicio.mfa_activo(request.user):
            return Response({"detail": "La verificación en dos pasos no está activa."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not servicio.verificar(request.user, request.data.get("codigo")):
            return Response(
                {"detail": "Para desactivarla debe ingresar un código válido."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        servicio.desactivar(request.user)
        return Response({"detail": "Verificación en dos pasos desactivada."})


class VerificarMFAView(APIView):
    """Segundo paso del login: cambia el token temporal + el código por los tokens JWT reales."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "mfa"

    def post(self, request):
        pk = servicio.usuario_de_token_mfa(request.data.get("mfa_token", ""))
        usuario = Usuario.objects.filter(pk=pk).first() if pk else None
        if usuario is None:
            return Response(
                {"detail": "La sesión de verificación venció. Inicie sesión de nuevo."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        if not servicio.verificar(usuario, request.data.get("codigo")):
            return Response({"detail": "Código incorrecto."}, status=status.HTTP_401_UNAUTHORIZED)
        refresh = RefreshToken.for_user(usuario)
        return Response({
            "access": str(refresh.access_token),
            "refresh": str(refresh),
            "usuario": datos_usuario(usuario),
        })
