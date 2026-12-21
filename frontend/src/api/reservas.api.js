import api from "./client";

const R = "/api/reservas";

// Agenda
export const obtenerAgenda = (fecha, local) => api.get(`${R}/agenda/`, { params: { fecha, local } });
// Mi agenda: el día de la especialista que inició sesión (solo lectura)
export const obtenerMiAgenda = (fecha) => api.get(`${R}/mi-agenda/`, { params: { fecha } });

// Reservas
export const listarReservas = (filtros) => api.get(`${R}/reservas/`, { params: filtros });
export const obtenerReserva = (id) => api.get(`${R}/reservas/${id}/`);
export const crearReserva = (datos) => api.post(`${R}/reservas/`, datos);
export const reprogramarReserva = (id, inicio) => api.post(`${R}/reservas/${id}/reprogramar/`, { inicio });
export const cancelarReserva = (id, motivo) => api.post(`${R}/reservas/${id}/cancelar/`, { motivo });
export const cambiarEstado = (id, estado, motivo = "") => api.post(`${R}/reservas/${id}/estado/`, { estado, motivo });

// Clientes
export const buscarCliente = (telefono) => api.get(`${R}/clientes/`, { params: { telefono } });
// Pantalla Clientes: por nombre (parecido, sin tildes) o parte del teléfono. Mínimo 3 letras o 4 dígitos.
export const buscarClientes = (q) => api.get(`${R}/clientes/buscar/`, { params: { q } });
export const obtenerCliente = (id) => api.get(`${R}/clientes/${id}/`);
export const crearCliente = (datos) => api.post(`${R}/clientes/`, datos);
export const editarCliente = (id, datos) => api.patch(`${R}/clientes/${id}/`, datos);
export const eliminarDatosCliente = (id) => api.post(`${R}/clientes/${id}/eliminar-datos/`);
export const obtenerHistorial = (id) => api.get(`${R}/clientes/${id}/historial/`);
export const guardarObservacion = (id, observacion) => api.post(`${R}/clientes/${id}/observacion/`, { observacion });

// Servicios
export const listarServicios = () => api.get(`${R}/servicios/`);

// Especialistas
export const listarEspecialistas = (local) => api.get(`${R}/especialistas/`, { params: { local } });
export const obtenerEspecialista = (id) => api.get(`${R}/especialistas/${id}/`);
export const crearEspecialista = (datos) => api.post(`${R}/especialistas/`, datos);
export const editarEspecialista = (id, datos) => api.patch(`${R}/especialistas/${id}/`, datos);
export const desactivarEspecialista = (id) => api.post(`${R}/especialistas/${id}/desactivar/`);
export const activarEspecialista = (id) => api.post(`${R}/especialistas/${id}/activar/`);

// Faltas de especialistas (bloquean su día completo)
export const marcarFalta = (especialista, fecha, motivo) => api.post(`${R}/ausencias/`, { especialista, fecha, motivo });
export const quitarFalta = (id) => api.delete(`${R}/ausencias/${id}/`);

// Comisiones (P-07 · solo ADMIN): filtros { desde, hasta, local } (local vacío = todos los locales)
export const obtenerComisiones = (filtros) => api.get(`${R}/comisiones/`, { params: filtros });
// Mismo contenido en Excel: devuelve el archivo (blob), igual que exportarAsistencias
export const descargarComisiones = async (filtros) => {
  const { data } = await api.get(`${R}/comisiones/excel/`, { params: filtros, responseType: "blob" });
  return data;
};

// Aviso en Registrar venta (Ventas): % de comisión de cada especialista para un servicio.
// configurado=false → no tiene % para ese servicio y se usará su comisión base. Solo informa, no bloquea.
export const obtenerPorcentajesServicio = (servicio) =>
  api.get(`${R}/comisiones/porcentajes/`, { params: { servicio } });
