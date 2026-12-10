"""Lógica del segundo factor (TOTP): secreto, código del teléfono, códigos de respaldo y el
token temporal que une el paso 1 (contraseña) con el paso 2 (código) del inicio de sesión."""
import secrets

import pyotp
from django.contrib.auth.hashers import check_password, make_password
from django.core import signing
from django.utils import timezone

from .models import CodigoRespaldoMFA, ConfiguracionMFA

EMISOR = "GestAntonia"
CANTIDAD_CODIGOS_RESPALDO = 8
VIGENCIA_TOKEN_MFA = 300  # segundos que dura el token temporal entre el paso 1 y el paso 2
_SAL_TOKEN = "mfa-login"


# --- Estado -----------------------------------------------------------------
def config_de(usuario):
    return ConfiguracionMFA.objects.filter(usuario=usuario).first()


def mfa_activo(usuario):
    cfg = config_de(usuario)
    return bool(cfg and cfg.activado)


# --- Alta (enrolamiento) ----------------------------------------------------
def iniciar_configuracion(usuario):
    """Crea (o reinicia, si aún no estaba activo) el secreto y devuelve la configuración."""
    cfg = config_de(usuario)
    if cfg and cfg.activado:
        return cfg, False  # ya está activo; no se toca el secreto
    if cfg is None:
        cfg = ConfiguracionMFA(usuario=usuario)
    cfg.secreto = pyotp.random_base32()
    cfg.activado = False
    cfg.save()
    return cfg, True


def uri_aprovisionamiento(usuario, cfg):
    """URI otpauth:// que la app del teléfono lee desde el código QR."""
    return pyotp.totp.TOTP(cfg.secreto).provisioning_uri(name=usuario.email, issuer_name=EMISOR)


def activar(usuario, codigo):
    """Confirma el alta: el código debe ser válido. Devuelve los códigos de respaldo (una sola vez)."""
    cfg = config_de(usuario)
    if cfg is None:
        return None
    if not _codigo_totp_valido(cfg, codigo):
        return None
    cfg.activado = True
    cfg.activado_en = timezone.now()
    cfg.save()
    return _generar_codigos_respaldo(cfg)


def desactivar(usuario):
    ConfiguracionMFA.objects.filter(usuario=usuario).delete()


# --- Verificación ------------------------------------------------------------
def verificar(usuario, codigo):
    """Acepta un código TOTP del teléfono o un código de respaldo de un solo uso."""
    cfg = config_de(usuario)
    if cfg is None or not cfg.activado:
        return False
    if _codigo_totp_valido(cfg, codigo):
        return True
    return _consumir_codigo_respaldo(cfg, codigo)


def _codigo_totp_valido(cfg, codigo):
    codigo = (codigo or "").strip().replace(" ", "")
    if not codigo.isdigit():
        return False
    # valid_window=1: tolera 30 s de desfase entre el reloj del teléfono y el del servidor.
    return pyotp.TOTP(cfg.secreto).verify(codigo, valid_window=1)


# --- Códigos de respaldo -----------------------------------------------------
def _generar_codigos_respaldo(cfg):
    cfg.codigos_respaldo.all().delete()
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sin caracteres ambiguos (0/O, 1/I)
    codigos = []
    for _ in range(CANTIDAD_CODIGOS_RESPALDO):
        bruto = "".join(secrets.choice(alfabeto) for _ in range(8))
        codigo = f"{bruto[:4]}-{bruto[4:]}"
        codigos.append(codigo)
        CodigoRespaldoMFA.objects.create(configuracion=cfg, hash=make_password(codigo))
    return codigos


def _consumir_codigo_respaldo(cfg, codigo):
    codigo = (codigo or "").strip().upper()
    for registro in cfg.codigos_respaldo.filter(usado=False):
        if check_password(codigo, registro.hash):
            registro.usado = True
            registro.save(update_fields=["usado"])
            return True
    return False


def codigos_respaldo_restantes(usuario):
    cfg = config_de(usuario)
    return cfg.codigos_respaldo.filter(usado=False).count() if cfg else 0


# --- Token temporal entre el paso 1 y el paso 2 del login --------------------
def firmar_token_mfa(usuario):
    return signing.TimestampSigner(salt=_SAL_TOKEN).sign(str(usuario.pk))


def usuario_de_token_mfa(token):
    """Devuelve el pk del usuario si el token es válido y no venció; None en caso contrario."""
    try:
        valor = signing.TimestampSigner(salt=_SAL_TOKEN).unsign(token, max_age=VIGENCIA_TOKEN_MFA)
    except (signing.BadSignature, signing.SignatureExpired):
        return None
    return valor
