from rest_framework.exceptions import Throttled #3.10: respuesta 429 cuando la cuenta está bloqueada
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated #Valida si es un usuario autenticado, de lo contrario retorna un 401
from rest_framework.response import Response #Devuelve datos desde una vista (diccionario(django) > json(http) > objetos de javascript(react))
from rest_framework.throttling import ScopedRateThrottle #A4: limita cuántas peticiones se aceptan por minuto
from rest_framework.views import APIView #Plantilla para armar vistas
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenObtainSerializer #Serializer que se encarga del Login, obtener un par de tókens
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView #Atiende la petición desde react y se los envía a serializer y desvuelve la respuesta en diccionario

from .bloqueo import esta_bloqueado



def datos_usuario(usuario): #Recibe los datos de un usuario y retorna un diccionario con los datos
    rol = usuario.Rol.ADMINISTRADOR if usuario.es_administrador else usuario.rol #El rol es ADMIN si el usuario.es_administrador de lo contrario, conserva el que tiene.
    return {
        "id": usuario.id,
        "nombre": usuario.first_name,
        "apellido": usuario.last_name,
        "email": usuario.email,
        "rol": rol,
        "local": ( #Si el usuario pertenece a un local, lo agrega, de lo contrario. 
            {"id": usuario.local_id, "nombre": str(usuario.local)}
            if usuario.local_id
            else None
        ),
    }


class LoginSerializer(TokenObtainPairSerializer): #Hereda una plantilla de serializer (validate())
    def validate(self, attrs):
        usuario = attrs.get(self.username_field)
        if esta_bloqueado(usuario):  # 3.10: la cuenta ya tiene 5 fallos seguidos; ni se revisa la clave
            raise Throttled(
                detail="Cuenta bloqueada por 5 intentos fallidos. Intente de nuevo en 15 minutos."
            )
        # Paso 1: valida la contraseña SIN emitir tokens todavía (clave mala -> 401 y bloqueo.py suma el fallo)
        TokenObtainSerializer.validate(self, attrs)

        # Si la cuenta tiene verificación en dos pasos (MFA), no se entregan los tokens aún: se pide el código.
        from mfa import servicio
        if servicio.mfa_activo(self.user):
            return {"mfa_requerido": True, "mfa_token": servicio.firmar_token_mfa(self.user)}

        # Sin segundo factor: inicio de sesión normal.
        refresh = self.get_token(self.user)
        return {
            "refresh": str(refresh),
            "access": str(refresh.access_token),
            "usuario": datos_usuario(self.user),  # arma el diccionario con todos los datos del usuario
        }


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle] #A4: activa el límite de intentos en esta vista
    throttle_scope = "login" #A4: usa el límite llamado "login" (se define en settings.py)


class MeView(APIView):  
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(datos_usuario(request.user))


class LogoutView(APIView):
    """POST /api/logout/ {"refresh": "..."} · invalida el refresh en el servidor (lista negra de SimpleJWT).
    Antes «Cerrar sesión» solo borraba el token del navegador y una copia seguía sirviendo 8 horas (H-10)."""
    permission_classes = [AllowAny]  # también debe funcionar si el access ya venció
    authentication_classes = []

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            pass  # vencido, alterado o ya cerrado: el resultado es el mismo, la sesión no sirve
        return Response(status=status.HTTP_205_RESET_CONTENT)

