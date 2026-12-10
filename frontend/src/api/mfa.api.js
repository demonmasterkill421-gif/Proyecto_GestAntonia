import api from "./client";

// Estado del segundo factor del usuario actual.
export const estadoMfa = () => api.get("/api/mfa/estado/");

// Inicia el alta: devuelve { secreto, uri } para armar el QR.
export const configurarMfa = () => api.post("/api/mfa/configurar/");

// Confirma el alta con un código; devuelve { codigos_respaldo }.
export const activarMfa = (codigo) => api.post("/api/mfa/activar/", { codigo });

// Apaga el segundo factor (pide un código válido).
export const desactivarMfa = (codigo) => api.post("/api/mfa/desactivar/", { codigo });

// Segundo paso del login: cambia el token temporal + el código por los tokens JWT.
export const verificarMfa = (mfa_token, codigo) =>
  api.post("/api/mfa/verificar/", { mfa_token, codigo });
