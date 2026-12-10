import api from "./client.js";

// Lista los respaldos disponibles (el más reciente primero).
export async function listarRespaldos() {
  const { data } = await api.get("/api/respaldos/");
  return data.respaldos ?? [];
}

// Crea un respaldo manual ahora mismo.
export async function crearRespaldo() {
  const { data } = await api.post("/api/respaldos/", {});
  return data;
}

// Restaura el último respaldo (manual o automático). Requiere la confirmación explícita.
export async function restaurarUltimo() {
  const { data } = await api.post("/api/respaldos/restaurar/", { confirmacion: "RESTAURAR" });
  return data;
}
