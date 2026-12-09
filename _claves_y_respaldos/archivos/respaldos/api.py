"""API de respaldos (solo la administradora).

GET  /api/respaldos/                         lista de copias y estado de la copia automática
POST /api/respaldos/                         crea una copia ahora (manual)
POST /api/respaldos/restaurar/               {clave, confirmacion: "RESTAURAR", nombre?} → vuelve a esa copia
                                             (sin nombre: la última manual o automática)
GET  /api/respaldos/<nombre>/descargar/      baja el archivo para guardarlo fuera del servidor
"""
from django.contrib.auth import authenticate
from django.http import FileResponse
from rest_framework import status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from usuarios.bloqueo import esta_bloqueado
from usuarios.gestion import EsAdministradora

from . import servicio

PALABRA_CONFIRMACION = "RESTAURAR"


class _Base(APIView):
    permission_classes = [EsAdministradora]
    throttle_scope = "respaldos"

    def get_throttles(self):
        # Leer la lista no se limita; crear, restaurar y descargar sí (son operaciones pesadas).
        return [] if self.request.method == "GET" and not self.kwargs.get("nombre") else [ScopedRateThrottle()]


def _error(e):
    return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT if "en curso" in str(e)
                    else status.HTTP_503_SERVICE_UNAVAILABLE)


class RespaldosView(_Base):
    def get(self, request):
        return Response(servicio.estado())

    def post(self, request):
        try:
            return Response(servicio.crear("manual", request.user), status=status.HTTP_201_CREATED)
        except servicio.ErrorRespaldo as e:
            return _error(e)


class RestaurarView(_Base):
    def post(self, request):
        clave = request.data.get("clave") or ""
        if (request.data.get("confirmacion") or "").strip().upper() != PALABRA_CONFIRMACION:
            return Response({"confirmacion": [f"Escribe {PALABRA_CONFIRMACION} para confirmar."]},
                            status=status.HTTP_400_BAD_REQUEST)
        # Se vuelve a pedir la contraseña: con una sesión abierta y olvidada nadie puede borrar los datos.
        # Pasa por el mismo bloqueo del login (5 intentos fallidos → 15 minutos).
        if esta_bloqueado(request.user.email):
            return Response({"clave": ["Demasiados intentos fallidos. Espera 15 minutos."]},
                            status=status.HTTP_403_FORBIDDEN)
        if authenticate(request, username=request.user.email, password=clave) is None:
            return Response({"clave": ["La contraseña no es correcta."]}, status=status.HTTP_403_FORBIDDEN)
        try:
            resultado = servicio.restaurar(request.data.get("nombre") or None, request.user)
        except servicio.ErrorRespaldo as e:
            return _error(e)
        return Response(resultado)


class DescargarView(_Base):
    def get(self, request, nombre):
        ruta = servicio.buscar(nombre)
        if ruta is None:
            return Response({"detail": "No existe esa copia."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(open(ruta, "rb"), as_attachment=True, filename=ruta.name,
                            content_type="application/octet-stream")
