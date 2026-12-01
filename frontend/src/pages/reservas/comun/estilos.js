// Clases de Tailwind compartidas por las pantallas de Reservas, con el mismo esquema de colores
// que los demás módulos de la Solución 1 (Inventario, Ventas, Asistencia): títulos magenta,
// secciones rosadas con tarjetas blancas, etiquetas en #9c2d7b y campos con borde rosado.
export const TITULO_PAGINA = "text-3xl font-bold text-[#a8238f]";
export const SUBTITULO_PAGINA = "text-base text-gray-600";

// Sección rosada que envuelve el contenido (como «Listado de inventario»)
export const SECCION = "rounded-3xl border border-[#e6b8d4] bg-[#f7e3f1] p-4 shadow-lg shadow-[#b5368f]/15 sm:p-6";
// Tarjeta blanca dentro de la sección
export const TARJETA = "rounded-2xl border border-[#e6b8d4] bg-white p-5 shadow-sm shadow-[#b5368f]/10";

export const ETIQUETA = "mb-1 block text-base font-semibold text-[#9c2d7b]";
export const CAMPO =
  "h-12 w-full rounded-lg border border-[#e6b8d4] bg-white px-3 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30 disabled:bg-[#fbeef6] disabled:text-[#9c2d7b]";
export const CAMPO_TEXTO =
  "w-full rounded-lg border border-[#e6b8d4] bg-white px-3 py-2 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30";
// Dato que no se edita (por ejemplo, la clienta ya elegida)
export const CAMPO_FIJO = "flex min-h-12 items-center rounded-lg border border-[#e6b8d4] bg-[#fbeef6] px-3 text-base text-[#9c2d7b]";

export const BOTON_PRIMARIO =
  "inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#b5368f] px-5 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 transition hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50";
export const BOTON_SECUNDARIO =
  "inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#b5368f] bg-white px-5 text-base font-semibold text-[#b5368f] transition hover:bg-[#f7e3f1] disabled:cursor-not-allowed disabled:opacity-50";
// Botón principal de la página (como «Registrar producto» en Inventario)
export const BOTON_DESTACADO =
  "inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-[#d61f9a] to-[#a8238f] px-5 text-base font-semibold text-white shadow-md shadow-[#d61f9a]/30 transition hover:brightness-110";
export const BOTON_PELIGRO =
  "inline-flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg bg-red-700 px-5 text-base font-semibold text-white transition hover:bg-red-800 disabled:opacity-60";

export const ENCABEZADO_TABLA = "bg-[#fbeef6] text-[#9c2d7b]";
export const PILDORA = "cursor-pointer rounded-full border px-4 py-2 text-base font-semibold transition";
export const PILDORA_ACTIVA = "border-[#b5368f] bg-[#b5368f] text-white shadow-md shadow-[#b5368f]/30";
export const PILDORA_INACTIVA = "border-[#e6b8d4] bg-white text-[#9c2d7b] hover:bg-[#fbeef6]";

export const MENSAJE_OK = "rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-base text-green-800";
export const MENSAJE_ERROR = "rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-base text-red-800";
export const TEXTO_ERROR = "mt-1 text-sm text-red-700";
