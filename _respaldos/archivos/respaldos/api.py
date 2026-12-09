"""API de respaldos (solo la administradora).

GET   /api/respaldos/              lista los respaldos disponibles
POST  /api/respaldos/              crea un respaldo manual ahora
POST  /api/respaldos/restaurar/    restaura el último respaldo (requiere confirmacion="RESTAURAR")
"""
from rest_framework import status
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import core


class EsAdministradora(BasePermission):
    message = "Solo la administradora puede gestionar los respaldos."

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, "es_administrador", False))


class RespaldosView(APIView):
    permission_classes = [IsAuthenticated, EsAdministradora]

    def get(self, request):
        return Response({"respaldos": [r.como_dict() for r in core.listar()]})

    def post(self, request):
        try:
            respaldo = core.crear("manual")
        except core.ErrorRespaldo as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"detail": "Respaldo creado correctamente.", "respaldo": respaldo.como_dict()},
            status=status.HTTP_201_CREATED,
        )


class RestaurarView(APIView):
    permission_classes = [IsAuthenticated, EsAdministradora]

    def post(self, request):
        confirmacion = str(request.data.get("confirmacion", "")).strip().upper()
        if confirmacion != "RESTAURAR":
            return Response(
                {"detail": "Para restaurar debe confirmar escribiendo RESTAURAR."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            # Sin "nombre" se restaura el último respaldo (manual o automático).
            resultado = core.restaurar(request.data.get("nombre"))
        except core.ErrorRespaldo as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "La base de datos se restauró correctamente.", **resultado})
