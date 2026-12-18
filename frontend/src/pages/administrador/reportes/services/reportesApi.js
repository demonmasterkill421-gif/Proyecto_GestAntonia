// ESTUDIO: puente entre React y Django. Axios usa el cliente global (JWT).
import api from '../../../../api/client.js';
import { guardarArchivo, prepararCarpeta } from '../../../../utils/carpetas.js';

// Ítem 2: si Django no responde a tiempo, se corta la espera y se avisa (antes quedaba cargando).
const ESPERA_RESUMEN_MS = 20000;
const ESPERA_DESCARGA_MS = 60000;

// Endpoint protegido con JWT; el interceptor global agrega el token automáticamente.
export async function obtenerReporte({ sucursal, desde, hasta }) {
  // GET con query params: ID del local y fechas. Recibe JSON.
  const { data } = await api.get('/api/reportes/resumen/', {
    params: { local_id: sucursal, desde, hasta },
    timeout: ESPERA_RESUMEN_MS,
  });
  return data;
}

// Ítem 2: mensajes de error iguales en la consulta y en las descargas, según lo que pasó.
export function mensajeDeError(err, detalle) {
  if (err?.code === 'ECONNABORTED') {
    return 'El reporte está tardando más de lo normal. Prueba con un período más corto o intenta de nuevo en unos minutos.';
  }
  if (!err?.response) return 'No hay conexión con el servidor. Revisa tu conexión e intenta nuevamente.';
  const estado = err.response.status;
  if (estado === 429) return 'Se hicieron demasiadas solicitudes seguidas. Espera un minuto e intenta nuevamente.';
  if (detalle) return detalle;
  if (estado >= 500) return 'No se pudo generar el reporte. Intenta nuevamente en unos minutos.';
  return 'No se pudo consultar el reporte. Intenta nuevamente.';
}

// Formato chileno para pesos: no cambia el valor original del backend.
export function formatoCLP(cantidad) {
  return new Intl.NumberFormat('es-CL', {
    style: 'currency', currency: 'CLP', maximumFractionDigits: 0,
  }).format(cantidad ?? 0);
}

export function formatoFecha(fechaISO) {
  if (!fechaISO) return '—';
  const [year, month, day] = fechaISO.split('-');
  return `${day}/${month}/${year}`;
}

// Descarga el reporte ya filtrado en Excel ("excel") o PDF ("pdf"), generado por Django, y lo guarda en la
// carpeta "Reportes Ventas" si ya se eligió (si no, se descarga). Devuelve el texto para avisar dónde quedó.
export async function descargarReporte(tipo, { sucursal, desde, hasta }) {
  // La carpeta se pide antes de esperar al servidor (el permiso del navegador necesita el clic reciente)
  const carpeta = await prepararCarpeta('ventas', { elegirSiFalta: false });
  const respuesta = await api.get(`/api/reportes/${tipo}/`, {
    params: { local_id: sucursal, desde, hasta },
    // Blob: archivo binario, no un objeto JSON.
    responseType: 'blob',
    timeout: ESPERA_DESCARGA_MS,
  });
  const extension = tipo === 'excel' ? 'xlsx' : 'pdf';
  const coincide = /filename="?([^";]+)"?/i.exec(respuesta.headers['content-disposition'] ?? '');
  const nombre = coincide ? coincide[1] : `GestAntonia_Reporte_${desde}_${hasta}.${extension}`;
  const donde = await guardarArchivo(respuesta.data, nombre, carpeta);
  return donde === 'carpeta' ? `Guardado en «Reportes Ventas»: ${nombre}` : `Descargado: ${nombre}`;
}

// Los errores de una descarga llegan como Blob: se leen para mostrar el mensaje de Django.
export async function mensajeDeDescarga(err) {
  const datos = err?.response?.data;
  let detalle;
  if (datos instanceof Blob) {
    try {
      detalle = JSON.parse(await datos.text()).detail;
    } catch {
      detalle = undefined;
    }
  }
  return mensajeDeError(err, detalle);
}


// Consultas individuales con los mismos filtros aplicados en el Dashboard.
export async function obtenerTrabajador(id, { sucursal, desde, hasta }, signal) {
  const { data } = await api.get(`/api/reportes/trabajadores/${id}/`, {
    params: { local_id: sucursal, desde, hasta }, signal,
  });
  return data;
}

export async function descargarTrabajadorPDF(id, { sucursal, desde, hasta }) {
  const carpeta = await prepararCarpeta('ventas', { elegirSiFalta: false });
  const respuesta = await api.get(`/api/reportes/trabajadores/${id}/pdf/`, {
    params: { local_id: sucursal, desde, hasta }, responseType: 'blob',
  });
  const coincide = /filename="?([^";]+)"?/i.exec(respuesta.headers['content-disposition'] ?? '');
  const nombre = coincide ? coincide[1] : `Reporte_Trabajador_${id}_${desde}_${hasta}.pdf`;
  const donde = await guardarArchivo(respuesta.data, nombre, carpeta);
  return donde === 'carpeta' ? `Guardado en «Reportes Ventas»: ${nombre}` : `Descargado: ${nombre}`;
}
