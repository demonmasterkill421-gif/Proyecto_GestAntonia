import api from "./client";

// Copias de seguridad de la base de datos. Solo la administradora.
export const estadoRespaldos = () => api.get("/api/respaldos/");
export const crearRespaldo = () => api.post("/api/respaldos/");
// nombre opcional: sin él se restaura la última copia manual o automática
export const restaurarRespaldo = (clave, nombre) =>
  api.post("/api/respaldos/restaurar/", { clave, confirmacion: "RESTAURAR", ...(nombre ? { nombre } : {}) });
export const descargarRespaldo = (nombre) =>
  api.get(`/api/respaldos/${encodeURIComponent(nombre)}/descargar/`, { responseType: "blob" });
