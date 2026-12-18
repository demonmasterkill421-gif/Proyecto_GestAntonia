import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import {
  ArrowDown,
  ArrowUp,
  Ban,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  EyeOff,
  FileSpreadsheet,
  FileText,
  Key,
  Receipt,
  Search,
  SlidersHorizontal,
  X,
} from "lucide-react";
import logo from "../assets/logo.png";
import { useDatos } from "../hooks/useDatos";
import {
  obtenerAllVentas,
  obtenerServiciosVenta,
  obtenerProductosVenta,
  exportarVentas,
  anularVenta,
  verificarClaveAnulacion,
  obtenerEstadoClave,
  cambiarClaveAnulacion,
  solicitarAnulacion,
  obtenerSolicitudes,
  descargarBoleta,
} from "../api/ventas.api";
import { guardarBoleta, imprimirBoleta, prepararCarpetaBoletas } from "../utils/boletas";
import { guardarArchivo, prepararCarpeta } from "../utils/carpetas";
import { CarpetaDestino } from "./CarpetaDestino";
import { useSucursales, useSucursalId } from "../hooks/useSucursal";

const clp = (n) =>
  new Intl.NumberFormat("es-CL", { style: "currency", currency: "CLP", maximumFractionDigits: 0 }).format(n);

// Definidas fuera del componente para que useDatos las reconozca como estables.
// (Las ventas se piden dentro del componente porque dependen de los filtros.)
const cargarServicios = () => obtenerServiciosVenta();
const cargarProductos = () => obtenerProductosVenta();
const cargarPendientes = () => obtenerSolicitudes({ estado: "PENDIENTE" });

// Largo máximo de la clave de anulación (el servidor exige lo mismo)
const CLAVE_MAXIMO = 128;
const CLAVE_MINIMO = 6;

const fechaLocal = (fecha) => new Date(fecha).toLocaleDateString("sv-SE"); // aaaa-mm-dd
const fechaCorta = (fecha) =>
  new Date(fecha).toLocaleString("es-CL", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const verFecha = (f) => (f ? f.split("-").reverse().join("-") : "…"); // aaaa-mm-dd → dd-mm-aaaa
const haceDias = (n) => {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return d.toLocaleDateString("sv-SE");
};
const hoy = () => haceDias(0);
const esHoy = (fecha) => fechaLocal(fecha) === hoy();
const inicioMes = () => {
  const d = new Date();
  return new Date(d.getFullYear(), d.getMonth(), 1).toLocaleDateString("sv-SE");
};

// Lunes de esta semana (la semana chilena parte el lunes)
const inicioSemana = () => {
  const d = new Date();
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return d.toLocaleDateString("sv-SE");
};

const PAGOS = { EFECTIVO: "Efectivo", DEBITO: "Débito", CREDITO: "Crédito", TRANSFER: "Transferencia" };
const ESTADOS = {
  CONFIRMADA: { texto: "Confirmada", clase: "bg-emerald-100 text-emerald-700" },
  ANULADA: { texto: "Anulada", clase: "bg-gray-200 text-gray-600" },
};

// Campos por los que se puede ordenar el listado
const opcionesOrden = [
  ["fecha", "Fecha"],
  ["folio", "Folio"],
  ["total", "Total"],
];

// El motivo de la anulación: mínimo y máximo de letras (el servidor exige lo mismo)
const MOTIVO_MINIMO = 5;
const MOTIVO_MAXIMO = 500;

// El motivo con el que se anuló una venta; se busca por nombre porque viene del servidor
const motivoDeAnulacion = (v) => {
  if (v.estado !== "ANULADA") return "";
  if (typeof v.motivo_anulacion === "string") return v.motivo_anulacion.trim();
  const par = Object.entries(v).find(([k, valor]) => /motivo/i.test(k) && typeof valor === "string");
  return par ? par[1].trim() : "";
};

// Saca un texto legible del error que devuelve el servidor
const mensajeError = (err) => {
  // 429: demasiados intentos seguidos (el servidor lo responde en inglés)
  if (err?.response?.status === 429) return "Demasiados intentos. Espera un rato antes de volver a probar.";
  const d = err?.response?.data;
  if (!d) return "No hay conexión con el servidor.";
  if (typeof d === "string") return "No se pudo completar la acción.";
  const t = d.detail ?? d.motivo ?? Object.values(d)[0];
  return Array.isArray(t) ? t.join(" ") : String(t);
};

// Mismo estilo que Registrar venta
const campo =
  "h-12 w-full rounded-lg border border-[#e6b8d4] bg-white px-3 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30";
const etiqueta = "mb-2 block text-base font-semibold text-[#9c2d7b]";

// Etiqueta amarilla que marca las ventas de hoy
function EtiquetaHoy() {
  return (
    <span className="rounded-full bg-yellow-200 px-2.5 py-0.5 text-sm font-bold uppercase text-yellow-900">Hoy</span>
  );
}

// Etiqueta naranja: la venta tiene una solicitud de anulación esperando respuesta
function EtiquetaPendiente() {
  return (
    <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-sm font-semibold text-amber-800">
      Anulación pendiente
    </span>
  );
}

// Botones de opción (como las estrellas del ejemplo): uno solo queda marcado
// deslizable: en el celular los botones van en una sola fila que se desliza con el dedo
function Opciones({ valor, onChange, opciones, deslizable = false }) {
  return (
    <div
      className={
        deslizable
          ? "flex gap-2 overflow-x-auto px-4 pb-1 sm:flex-wrap sm:overflow-visible sm:px-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          : "flex flex-wrap gap-2"
      }
    >
      {opciones.map(([v, nombre]) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          className={`shrink-0 cursor-pointer whitespace-nowrap rounded-full border px-4 py-2 text-base font-semibold ${
            valor === v
              ? "border-[#b5368f] bg-[#b5368f] text-white"
              : "border-[#e6b8d4] bg-white text-[#b5368f] hover:bg-[#fbeef6]"
          }`}
        >
          {nombre}
        </button>
      ))}
    </div>
  );
}

// H-04: el servidor entrega el listado por páginas de 50 ventas
const ventasPorPagina = 50;

// Lo que se le pide al servidor: período, local, estado, método de pago, búsqueda y orden
const armarParametros = (filtros, busqueda, orden, esAdmin) => ({
  desde: filtros.desde || undefined,
  hasta: filtros.hasta || undefined,
  local: esAdmin && filtros.local ? filtros.local : undefined,
  estado: filtros.estado || undefined,
  metodo_pago: filtros.pago || undefined,
  q: busqueda || undefined,
  orden: orden.campo,
  sentido: orden.sentido,
});

// rol: "ADMIN" (ve todos los locales, anula y exporta) o "RECEP" (solo su local y solicita anulación).
// El filtrado por local de la recepcionista lo hace el backend; aquí solo se oculta el filtro.
export function ListaVentas({ rol }) {
  const SUCURSALES = useSucursales(); // locales de la base de datos
  const esAdmin = rol === "ADMIN";

  const sucursalId = useSucursalId();
  const porDefecto = () => ({
    desde: hoy(),
    hasta: hoy(),
    local: "", // vacío = todos los locales
    estado: "",
    pago: "",
  });

  const [filtros, setFiltros] = useState(porDefecto); // filtros aplicados
  const [borrador, setBorrador] = useState(porDefecto); // lo que se edita dentro del panel
  const [texto, setTexto] = useState(""); // búsqueda (lo que se escribe)
  const [busquedaAplicada, setBusquedaAplicada] = useState(""); // la que se envía al servidor, tras una pausa al escribir
  const [panel, setPanel] = useState(false); // panel de filtros
  const [descarga, setDescarga] = useState(false); // panel de descarga (Excel / PDF)
  const [abierta, setAbierta] = useState(null); // id de la venta desplegada
  const [errorDescarga, setErrorDescarga] = useState("");
  const [exportando, setExportando] = useState(false);
  const [exportandoPdf, setExportandoPdf] = useState(false);
  const [periodoElegido, setPeriodoElegido] = useState("Hoy"); // último botón de período que se tocó
  const [periodoPanel, setPeriodoPanel] = useState("Hoy"); // lo mismo, dentro del panel de filtros
  const [orden, setOrden] = useState({ campo: "fecha", sentido: "desc" }); // por defecto: las más recientes primero

  // Página del listado. Si cambian los filtros, la búsqueda o el orden, vuelve sola a la primera.
  const claveFiltros = JSON.stringify([filtros, busquedaAplicada, orden]);
  const [paginaGuardada, setPaginaGuardada] = useState({ clave: claveFiltros, numero: 1 });
  const pagina = paginaGuardada.clave === claveFiltros ? paginaGuardada.numero : 1;
  const irAPagina = (numero) => setPaginaGuardada({ clave: claveFiltros, numero });
  const [resumen, setResumen] = useState({ cantidad: 0, total: 0 }); // cuántas ventas hay y cuánto suman las confirmadas, según el servidor

  // Ventana para anular una venta con la clave de anulación
  const [dialogo, setDialogo] = useState(false); // ventana abierta o cerrada
  const [anulando, setAnulando] = useState(null); // venta de la ventana (se conserva mientras se cierra)
  const [motivo, setMotivo] = useState("");
  const [clave, setClave] = useState("");
  const [verClave, setVerClave] = useState(false); // false: la clave se muestra como puntos
  const [confirmando, setConfirmando] = useState(false); // false: pide motivo y clave; true: pide la confirmación final
  const [enviandoAnulacion, setEnviandoAnulacion] = useState(false);
  const [verificando, setVerificando] = useState(false); // se está comprobando la clave en el servidor
  const [errorMotivo, setErrorMotivo] = useState("");
  const motivoRef = useRef(null);

  // Panel para crear o cambiar la clave de anulación (solo la administradora)
  const [panelClave, setPanelClave] = useState(false);
  const [estadoClave, setEstadoClave] = useState(null); // { existe, fecha_actualizacion, actualizada_por }; null mientras carga
  const [claveNueva, setClaveNueva] = useState("");
  const [claveRepetida, setClaveRepetida] = useState("");
  const [verClaveNueva, setVerClaveNueva] = useState(false);
  const [guardandoClave, setGuardandoClave] = useState(false);
  const [errorClave, setErrorClave] = useState("");

  // Las ventas se piden al servidor por páginas, ya filtradas y ordenadas (H-04), en vez de traer
  // todo el historial. Al cambiar los filtros, el orden o la página, useDatos vuelve a pedirlas.
  const cargarVentas = useCallback(async () => {
    const rangoOk = !filtros.desde || !filtros.hasta || filtros.desde <= filtros.hasta;
    if (!rangoOk) {
      setResumen({ cantidad: 0, total: 0 });
      return { data: [] };
    }
    const parametros = armarParametros(filtros, busquedaAplicada, orden, esAdmin);
    const pedir = (numero) => obtenerAllVentas({ ...parametros, page: numero, page_size: ventasPorPagina });
    let respuesta;
    try {
      respuesta = await pedir(pagina);
    } catch (err) {
      // Si la página ya no existe (por ejemplo, porque bajó la cantidad de ventas), se vuelve a la primera
      if (pagina > 1 && err?.response?.status === 404) {
        setPaginaGuardada({ clave: claveFiltros, numero: 1 });
        respuesta = await pedir(1);
      } else {
        throw err;
      }
    }
    const bruto = respuesta.data ?? respuesta;
    setResumen({ cantidad: bruto.count ?? 0, total: bruto.total_confirmado ?? 0 });
    return respuesta;
  }, [filtros, busquedaAplicada, orden, esAdmin, pagina, claveFiltros]);

  // La búsqueda se envía al servidor medio segundo después de dejar de escribir
  useEffect(() => {
    const id = setTimeout(() => setBusquedaAplicada(texto.trim()), 400);
    return () => clearTimeout(id);
  }, [texto]);

  const { datos: ventas, cargando, error, recargar } = useDatos(cargarVentas, { cadaMs: 30000 });
  const { datos: pendientes, recargar: recargarPendientes } = useDatos(cargarPendientes, { cadaMs: 30000 });
  const { datos: servicios } = useDatos(cargarServicios, { cadaMs: 60000 });
  const { datos: productos } = useDatos(cargarProductos, { cadaMs: 60000 });

  // Ids de las ventas que tienen una solicitud de anulación esperando respuesta
  const idsPendientes = new Set((pendientes ?? []).map((s) => s.venta));

  // Si la administradora cambia la sucursal del encabezado, la lista la sigue (igual que Reportes).
  // Al abrir la pantalla no se aplica, para que parta mostrando todos los locales.
  const sucursalAnterior = useRef(sucursalId);
  useEffect(() => {
    if (sucursalAnterior.current === sucursalId) return;
    sucursalAnterior.current = sucursalId;
    setFiltros((f) => ({ ...f, local: String(sucursalId) }));
  }, [sucursalId]);

  // Con un panel abierto: Escape lo cierra y la página de atrás no se desplaza
  const hayPanel = panel || descarga || dialogo || panelClave;
  useEffect(() => {
    if (!hayPanel) return;
    const tecla = (e) => {
      if (e.key === "Escape") {
        document.activeElement?.blur(); // el foco no puede quedar dentro del panel oculto
        setPanel(false);
        setDescarga(false);
        if (!enviandoAnulacion) setDialogo(false);
        if (!guardandoClave) setPanelClave(false);
      }
    };
    document.addEventListener("keydown", tecla);
    const anterior = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", tecla);
      document.body.style.overflow = anterior;
    };
  }, [hayPanel, enviandoAnulacion, guardandoClave]);

  // Al abrir la ventana de anulación, el cursor queda listo para escribir el motivo
  useEffect(() => {
    if (!dialogo) return;
    const id = setTimeout(() => motivoRef.current?.focus(), 60);
    return () => clearTimeout(id);
  }, [dialogo]);

  const abrirPanel = () => {
    setBorrador(filtros);
    setPeriodoPanel(periodoElegido);
    setPanel(true);
  };
  // Quita el foco antes de ocultar el panel, para que el navegador no avise
  const cerrarPanel = () => {
    document.activeElement?.blur();
    setPanel(false);
  };
  const aplicar = () => {
    setFiltros(borrador);
    setPeriodoElegido(periodoPanel);
    cerrarPanel();
  };
  const abrirDescarga = () => {
    setErrorDescarga("");
    setDescarga(true);
  };
  const cerrarDescarga = () => {
    document.activeElement?.blur();
    setDescarga(false);
  };
  const cambiarBorrador = (nombre) => (valor) => setBorrador({ ...borrador, [nombre]: valor });

  // Orden del listado. La fecha parte con las más recientes primero; el folio y el total, de menor a mayor.
  const sentidoInicial = (campo) => (campo === "fecha" ? "desc" : "asc");
  const elegirCampoOrden = (campo) => setOrden({ campo, sentido: sentidoInicial(campo) });
  const invertirOrden = () => setOrden((o) => ({ ...o, sentido: o.sentido === "asc" ? "desc" : "asc" }));
  // Al tocar el título de una columna: si ya estaba ordenada por ella, se invierte; si no, se ordena por ella
  const tocarEncabezado = (campo) => (orden.campo === campo ? invertirOrden() : elegirCampoOrden(campo));
  const indicadorOrden = (campo) =>
    orden.campo !== campo ? null : orden.sentido === "asc" ? <ArrowUp size={16} /> : <ArrowDown size={16} />;
  const ariaOrden = (campo) =>
    orden.campo !== campo ? "none" : orden.sentido === "asc" ? "ascending" : "descending";

  // ¿Ya existe la clave de anulación? (null mientras se consulta). Si no existe, el botón dice "Crear"
  const [hayClave, setHayClave] = useState(null);
  useEffect(() => {
    if (!esAdmin) return;
    obtenerEstadoClave()
      .then((estado) => setHayClave(estado.existe))
      .catch(() => setHayClave(null));
  }, [esAdmin]);

  // Clave de anulación: abrir el panel (pide el estado al servidor), cerrarlo y guardar
  const abrirPanelClave = () => {
    setClaveNueva("");
    setClaveRepetida("");
    setVerClaveNueva(false);
    setErrorClave("");
    setEstadoClave(null);
    setPanelClave(true);
    obtenerEstadoClave()
      .then((estado) => {
        setEstadoClave(estado);
        setHayClave(estado.existe);
      })
      .catch((err) => setErrorClave(mensajeError(err)));
  };
  const cerrarPanelClave = () => {
    if (guardandoClave) return;
    document.activeElement?.blur();
    setPanelClave(false);
  };
  const guardarClave = async () => {
    if (guardandoClave) return;
    if (claveNueva.length < CLAVE_MINIMO) {
      setErrorClave(`La clave debe tener al menos ${CLAVE_MINIMO} caracteres.`);
      return;
    }
    if (claveNueva !== claveRepetida) {
      setErrorClave("Las claves no coinciden.");
      return;
    }
    setGuardandoClave(true);
    setErrorClave("");
    try {
      const nueva = !estadoClave?.existe;
      const estado = await cambiarClaveAnulacion(claveNueva, claveRepetida);
      setEstadoClave(estado);
      setHayClave(true);
      toast.success(nueva ? "Clave de anulación creada." : "Clave de anulación cambiada.");
      document.activeElement?.blur();
      setPanelClave(false);
    } catch (err) {
      setErrorClave(mensajeError(err));
    } finally {
      setGuardandoClave(false);
    }
  };

  // Anulación: abrir y cerrar la ventana del motivo
  const abrirAnulacion = (venta) => {
    setClave("");
    setVerClave(false);
    setConfirmando(false);
    setAnulando(venta);
    setMotivo("");
    setErrorMotivo("");
    setDialogo(true);
  };
  const cerrarAnulacion = () => {
    if (enviandoAnulacion) return;
    document.activeElement?.blur();
    setDialogo(false);
  };

  const motivoLimpio = motivo.trim();
  const motivoValido = motivoLimpio.length >= MOTIVO_MINIMO;

  // Paso 1: el servidor comprueba la clave; solo si es correcta se pasa a la confirmación
  const continuarAnulacion = async () => {
    if (verificando || enviandoAnulacion || !motivoValido || !clave) return;
    setVerificando(true);
    setErrorMotivo("");
    try {
      await verificarClaveAnulacion(clave);
      setConfirmando(true);
    } catch (err) {
      setErrorMotivo(mensajeError(err));
    } finally {
      setVerificando(false);
    }
  };

  // Paso 2: anula la venta (el servidor vuelve a comprobar la clave)
  const confirmarAnulacion = async () => {
    if (!anulando || enviandoAnulacion || !motivoValido || !clave) return;
    setEnviandoAnulacion(true);
    setErrorMotivo("");
    try {
      await anularVenta(anulando.id, motivoLimpio, clave);
      toast.success(`Venta con folio ${anulando.folio ?? "—"} anulada.`);
      document.activeElement?.blur();
      setDialogo(false);
      await Promise.all([recargar(), recargarPendientes()]);
    } catch (err) {
      setErrorMotivo(mensajeError(err));
      setConfirmando(false);
    } finally {
      setEnviandoAnulacion(false);
    }
  };

  // Atajo de sucursal: cambia el local de la lista al instante, sin abrir los filtros
  const elegirLocal = (valor) => setFiltros((f) => ({ ...f, local: valor }));

  // Cambia el período de la lista al instante, sin abrir los filtros
  const PERIODOS_RAPIDOS = ["Hoy", "Esta semana", "Este mes"];
  const elegirPeriodo = (nombre) => {
    const a = atajos.find((x) => x.nombre === nombre);
    setPeriodoElegido(nombre);
    setFiltros((f) => ({ ...f, desde: a.desde, hasta: a.hasta }));
  };

  const atajos = [
    { nombre: "Hoy", desde: hoy(), hasta: hoy() },
    { nombre: "Esta semana", desde: inicioSemana(), hasta: hoy() },
    { nombre: "Últimos 7 días", desde: haceDias(6), hasta: hoy() },
    { nombre: "Este mes", desde: inicioMes(), hasta: hoy() },
    { nombre: "Todo", desde: "", hasta: "" },
  ];

  // Período que coincide con las fechas aplicadas (para marcar su botón)
  // Si dos botones tienen las mismas fechas (el lunes, "Hoy" y "Esta semana"), queda marcado el que se tocó
  const coincide = (a) => a.desde === filtros.desde && a.hasta === filtros.hasta;
  const periodoRapido = (atajos.find((a) => a.nombre === periodoElegido && coincide(a)) ?? atajos.find(coincide))
    ?.nombre;

  // Lo mismo para el panel de filtros: queda marcado el botón que se tocó dentro del panel
  const coincideBorrador = (a) => a.desde === borrador.desde && a.hasta === borrador.hasta;
  const periodoDelPanel = (atajos.find((a) => a.nombre === periodoPanel && coincideBorrador(a)) ?? atajos.find(coincideBorrador))
    ?.nombre;

  const nombreItem = Object.fromEntries([...servicios, ...productos].map((i) => [i.id, i.nombre]));
  // El nombre viene desde la API en cada detalle (trabajador_nombre)
  const nombreTrabajadora = (d) => d.trabajador_nombre || `Trabajadora #${d.trabajador}`;
  const nombreLocal = (id) => SUCURSALES.find((s) => String(s.id) === String(id))?.nombre ?? `Local #${id}`;
  const trabajadorasDe = (v) =>
    [...new Set(v.detalles.filter((d) => d.trabajador).map((d) => nombreTrabajadora(d)))];
  // Una línea de texto por ítem de la venta; en «Otro» sale el nombre que se escribió
  const lineasDe = (v) =>
    v.detalles.map((d) => `${d.cantidad} x ${d.nombre_manual || (nombreItem[d.item] ?? `Ítem #${d.item}`)}`);
  const estadoDe = (v) => ESTADOS[v.estado] ?? { texto: v.estado, clase: "bg-gray-200 text-gray-600" };

  const rangoValido = !filtros.desde || !filtros.hasta || filtros.desde <= filtros.hasta;
  const borradorValido = !borrador.desde || !borrador.hasta || borrador.desde <= borrador.hasta;

  // Cuántos filtros se salen de lo normal (el número del botón)
  const base = porDefecto();
  const activos =
    (filtros.desde !== base.desde || filtros.hasta !== base.hasta ? 1 : 0) +
    (esAdmin && filtros.local !== base.local ? 1 : 0) +
    (filtros.estado ? 1 : 0) +
    (filtros.pago ? 1 : 0);

  // El servidor ya entrega la página filtrada y ordenada. El total y la cantidad son los de todo el filtro,
  // no solo los de la página. Las anuladas no suman al total.
  const filtradas = ventas.filter((v) => v.estado !== "BORRADOR");
  const total = resumen.total;
  const totalPaginas = Math.max(1, Math.ceil(resumen.cantidad / ventasPorPagina));
  const primeraDePagina = resumen.cantidad === 0 ? 0 : (pagina - 1) * ventasPorPagina + 1;
  const ultimaDePagina = Math.min(pagina * ventasPorPagina, resumen.cantidad);

  const mensajeVacio = cargando ? "Cargando..." : resumen.cantidad === 0 ? "No hay ventas con estos filtros." : "";
  const alternar = (id) => setAbierta(abierta === id ? null : id);

  // Trae todas las páginas del filtro actual (de a 500) para el Excel y el PDF, que deben llevar
  // todas las ventas del filtro y no solo las de la página que se está viendo
  const obtenerTodas = async () => {
    const parametros = armarParametros(filtros, busquedaAplicada, orden, esAdmin);
    const todas = [];
    let numero = 1;
    for (;;) {
      const { data } = await obtenerAllVentas({ ...parametros, page: numero, page_size: 500 });
      todas.push(...(Array.isArray(data) ? data : (data.results ?? [])));
      if (Array.isArray(data) || !data.next) break;
      numero += 1;
    }
    return todas;
  };

  // Descarga en Excel exactamente lo que se ve en la lista (solo la administradora)
  const exportar = async () => {
    setErrorDescarga("");
    setExportando(true);
    try {
      // Carpeta "Reportes Ventas" (si ya se eligió); se pide antes de esperar al servidor
      const carpeta = await prepararCarpeta("ventas", { elegirSiFalta: false });
      const archivo = await exportarVentas((await obtenerTodas()).map((v) => v.id));
      const nombre = `ANTONIA_ventas_${hoy()}.xlsx`;
      const donde = await guardarArchivo(archivo, nombre, carpeta);
      toast.success(donde === "carpeta" ? `Guardado en «Reportes Ventas»: ${nombre}` : `Descargado: ${nombre}`);
      cerrarDescarga();
    } catch {
      setErrorDescarga("No se pudo descargar. Intenta de nuevo.");
    } finally {
      setExportando(false);
    }
  };

  // Descarga en PDF lo mismo que se ve en la lista, con el logo de fondo.
  // La librería del PDF se carga recién aquí, para no hacer más pesada la página.
  const exportarPdf = async () => {
    setErrorDescarga("");
    setExportandoPdf(true);
    try {
      const carpeta = await prepararCarpeta("ventas", { elegirSiFalta: false });
      const { generarPdfVentas } = await import("../utils/ventasPdf");
      const todasLasVentas = await obtenerTodas();
      const { blob, nombre } = await generarPdfVentas({
        ventas: todasLasVentas,
        esAdmin,
        nombreLocal,
        trabajadorasDe,
        lineasDe,
        periodo:
          !filtros.desde && !filtros.hasta
            ? "todo el historial"
            : `${verFecha(filtros.desde)} - ${verFecha(filtros.hasta)}`,
        localTexto: esAdmin ? (filtros.local ? nombreLocal(filtros.local) : "Todos los locales") : null,
        total,
        logo,
      });
      const donde = await guardarArchivo(blob, nombre, carpeta);
      toast.success(donde === "carpeta" ? `Guardado en «Reportes Ventas»: ${nombre}` : `Descargado: ${nombre}`);
      cerrarDescarga();
    } catch (err) {
      console.error(err);
      setErrorDescarga("No se pudo generar el PDF. Intenta de nuevo.");
    } finally {
      setExportandoPdf(false);
    }
  };

  // Boleta en PDF: se guarda en la carpeta "Boletas Ventas" (o se descarga) o se imprime directo
  const [boletaEnCurso, setBoletaEnCurso] = useState(null);
  const boleta = async (v, accion) => {
    if (boletaEnCurso) return;
    setBoletaEnCurso(v.id);
    try {
      // Usa la carpeta elegida en Registrar venta; si no hay, la boleta se descarga
      const carpeta = accion === "guardar" ? await prepararCarpetaBoletas({ elegirSiFalta: false }) : null;
      const { blob, nombre } = await descargarBoleta(v.id);
      if (accion === "imprimir") {
        imprimirBoleta(blob);
      } else {
        const donde = await guardarBoleta(blob, nombre, carpeta);
        toast.success(donde === "carpeta" ? "Boleta guardada en la carpeta de boletas" : "Boleta descargada");
      }
    } catch (err) {
      const sinDetalle = err?.response?.data instanceof Blob;
      toast.error(sinDetalle ? "No se pudo generar la boleta." : mensajeError(err));
    } finally {
      setBoletaEnCurso(null);
    }
  };

  // Detalle de una venta. Es el mismo en el celular y en el computador.
  // Las líneas separan secciones; los ítems van agrupados, sin línea entre ellos.
  const detalle = (v) => (
    <div className="divide-y divide-[#e6b8d4]">
      <div className="grid grid-cols-2 gap-3 pb-3 text-base">
        <div>
          <p className="text-[#9c2d7b]">Trabajadora</p>
          <p className="font-semibold text-[#1f1218]">{trabajadorasDe(v).join(", ") || "—"}</p>
        </div>
        <div>
          <p className="text-[#9c2d7b]">Pago</p>
          <p className="font-semibold text-[#1f1218]">{PAGOS[v.metodo_pago] ?? v.metodo_pago}</p>
        </div>
      </div>

      <ul className="flex flex-col gap-2 py-3">
        {v.detalles.map((d, i) => (
          <li key={i} className="flex items-start justify-between gap-3 text-base">
            <span className="min-w-0">
              {d.cantidad} ×{" "}
              <span className="font-semibold">{d.nombre_manual || (nombreItem[d.item] ?? `Ítem #${d.item}`)}</span>
              {d.es_precio_manual && (
                <span className="ml-2 rounded-full bg-amber-100 px-2 py-0.5 text-sm font-semibold text-amber-800">
                  Precio manual
                </span>
              )}
              {d.trabajador && <span className="block text-[#9c2d7b]">{nombreTrabajadora(d)}</span>}
            </span>
            <span className="shrink-0 font-semibold">{clp(d.subtotal)}</span>
          </li>
        ))}
      </ul>

      {Number(v.descuento) > 0 && (
        <div className="flex items-center justify-between gap-3 py-3 text-base font-medium text-[#9c2d7b]">
          <span>Descuento aplicado</span>
          <span className="font-semibold">
            {v.descuento_monto > 0 ? `- ${clp(v.descuento_monto)}` : `${Number(v.descuento)}%`}
          </span>
        </div>
      )}

      {v.descripcion && (
        <div className="py-3">
          <p className="text-base text-[#9c2d7b]">Descripción</p>
          <p className="break-words text-base text-[#1f1218]">{v.descripcion}</p>
        </div>
      )}

      {motivoDeAnulacion(v) && (
        <div className="py-3">
          <p className="flex items-center gap-2 text-base text-[#9c2d7b]">
            <Ban size={18} className="shrink-0" />
            Motivo de la anulación
          </p>
          <p className="break-words text-base font-semibold text-[#1f1218]">{motivoDeAnulacion(v)}</p>
        </div>
      )}

      {v.estado !== "BORRADOR" && (
        <div className="grid gap-2 py-3 sm:grid-cols-2">
          <button
            type="button"
            onClick={() => boleta(v, "guardar")}
            disabled={boletaEnCurso === v.id}
            className="flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#b5368f] px-4 text-base font-semibold text-white hover:bg-[#9c2d7b] disabled:opacity-60"
          >
            <Download size={18} /> Descargar boleta
          </button>
          <button
            type="button"
            onClick={() => boleta(v, "imprimir")}
            disabled={boletaEnCurso === v.id}
            className="flex h-11 cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#b5368f] bg-white px-4 text-base font-semibold text-[#b5368f] hover:bg-[#f7e3f1] disabled:opacity-60"
          >
            <Receipt size={18} /> Imprimir boleta
          </button>
        </div>
      )}

      {v.estado === "CONFIRMADA" && (
        <div className="pt-3">
          {idsPendientes.has(v.id) && (
            <p className="mb-3 rounded-lg bg-amber-100 px-3 py-2 text-base font-semibold text-amber-800">
              Hay una solicitud de anulación pendiente para esta venta.
            </p>
          )}

          <button
            type="button"
            onClick={() => abrirAnulacion(v)}
            className="h-11 w-full cursor-pointer rounded-lg border border-[#b5368f] bg-white px-4 text-base font-semibold text-[#b5368f] hover:bg-[#f7e3f1]"
          >
            Anular venta
          </button>
        </div>
      )}
    </div>
  );

  return (
    <section className="flex min-h-[calc(100vh-12rem)] flex-col rounded-3xl border border-[#e6b8d4] bg-[#f7e3f1] shadow-lg shadow-[#b5368f]/15">
      {/* Encabezado */}
      <div className="flex items-center gap-3 p-4 sm:gap-4 sm:p-6">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#b5368f] text-white shadow-md shadow-[#b5368f]/30">
          <Receipt size={22} />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-bold text-[#1f1218] sm:text-2xl">Listado de ventas</h2>
          <p className="text-base font-medium text-[#9c2d7b]">
            {resumen.cantidad} {resumen.cantidad === 1 ? "venta" : "ventas"} · {clp(total)}
          </p>
        </div>
        {esAdmin && (
          <button
            type="button"
            onClick={abrirPanelClave}
            aria-haspopup="dialog"
            aria-label={hayClave === false ? "Crear clave de anulación" : "Cambiar clave de anulación"}
            title={hayClave === false ? "Crear clave de anulación" : "Cambiar clave de anulación"}
            className={`flex h-11 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-lg border border-[#b5368f] px-3 text-base font-semibold sm:px-5 ${
              hayClave === false
                ? "bg-[#b5368f] text-white hover:bg-[#9c2d7b]"
                : "bg-white text-[#b5368f] hover:bg-[#fbeef6]"
            }`}
          >
            <Key size={20} />
            <span className="hidden sm:inline">{hayClave === false ? "Crear clave de anulación" : "Cambiar clave de anulación"}</span>
          </button>
        )}
        {/* Solo la administradora descarga. En celular solo se ve el ícono */}
        {esAdmin && (
          <button
            type="button"
            onClick={abrirDescarga}
            disabled={resumen.cantidad === 0}
            aria-haspopup="dialog"
            aria-label="Descargar"
            title="Descargar"
            className="flex h-11 shrink-0 cursor-pointer items-center justify-center gap-2 rounded-lg bg-[#b5368f] px-3 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50 sm:px-5"
          >
            <Download size={20} />
            <span className="hidden sm:inline">Descargar</span>
          </button>
        )}
      </div>

      {error && <p className="px-4 pb-3 text-base font-medium text-[#b5368f] sm:px-6">{error}</p>}

      {esAdmin && hayClave === false && (
        <div role="status" className="mx-4 mb-3 flex flex-wrap items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-base text-amber-900 sm:mx-6">
          <Key size={20} className="shrink-0" />
          <span className="min-w-0 flex-1">Aún no hay clave de anulación: mientras no la crees, nadie podrá anular ventas.</span>
          <button type="button" onClick={abrirPanelClave}
            className="h-10 cursor-pointer rounded-lg bg-[#b5368f] px-4 font-semibold text-white hover:bg-[#9c2d7b]">
            Crear clave
          </button>
        </div>
      )}

      {/* Buscador + botón de filtros */}
      <div className="flex gap-3 px-4 pb-3 sm:px-6">
        <div className="relative min-w-0 flex-1">
          <Search
            size={20}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#b5368f]"
          />
          <input
            type="text"
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            placeholder="Buscar por folio o trabajadora..."
            className={`${campo} pl-10`}
          />
        </div>
        <button
          type="button"
          onClick={abrirPanel}
          aria-haspopup="dialog"
          className="flex h-12 shrink-0 cursor-pointer items-center gap-2 rounded-lg border border-[#b5368f] bg-white px-4 text-base font-semibold text-[#b5368f] hover:bg-[#fbeef6]"
        >
          <SlidersHorizontal size={20} />
          Filtros
          {activos > 0 && (
            <span className="flex h-6 min-w-6 items-center justify-center rounded-full bg-[#b5368f] px-1.5 text-sm font-bold text-white">
              {activos}
            </span>
          )}
        </button>
      </div>

      {/* Atajos de sucursal (solo la administradora): cambian la lista al instante */}
      {esAdmin && (
        <div role="group" aria-label="Sucursal" className="pb-3 sm:px-6">
          <p className="mb-1 px-4 text-sm font-semibold text-[#9c2d7b] sm:hidden">Local</p>
          <Opciones
            deslizable
            valor={filtros.local}
            onChange={elegirLocal}
            opciones={[["", "Todos"], ...SUCURSALES.map((s) => [String(s.id), s.nombre])]}
          />
        </div>
      )}

      {/* Atajos de período: Hoy, Esta semana y Este mes. Queda marcado el que coincide con las fechas aplicadas */}
      <div role="group" aria-label="Período" className="pb-3 sm:px-6">
        <p className="mb-1 px-4 text-sm font-semibold text-[#9c2d7b] sm:hidden">Período</p>
        <Opciones
          deslizable
          valor={periodoRapido}
          onChange={elegirPeriodo}
          opciones={PERIODOS_RAPIDOS.map((nombre) => [nombre, nombre])}
        />
      </div>

      {/* Orden del listado: campo y sentido (ascendente o descendente) */}
      <div role="group" aria-label="Orden" className="flex flex-wrap items-center gap-3 px-4 pb-3 sm:px-6">
        <span className="text-base font-semibold text-[#9c2d7b]">Ordenar por</span>
        <select
          value={orden.campo}
          onChange={(e) => elegirCampoOrden(e.target.value)}
          className="h-11 cursor-pointer rounded-lg border border-[#e6b8d4] bg-white px-3 text-base font-semibold text-[#b5368f] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30"
        >
          {opcionesOrden.map(([valor, nombre]) => (
            <option key={valor} value={valor}>
              {nombre}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={invertirOrden}
          aria-label={orden.sentido === "asc" ? "Orden ascendente. Cambiar a descendente" : "Orden descendente. Cambiar a ascendente"}
          className="flex h-11 cursor-pointer items-center gap-2 rounded-lg border border-[#b5368f] bg-white px-4 text-base font-semibold text-[#b5368f] hover:bg-[#fbeef6]"
        >
          {orden.sentido === "asc" ? <ArrowUp size={18} /> : <ArrowDown size={18} />}
          {orden.sentido === "asc" ? "Ascendente" : "Descendente"}
        </button>
      </div>

      {/* En el celular, si hay un botón de período marcado, ya dice las fechas y esta línea se esconde */}
      <p
        className={`px-4 pb-4 text-base font-medium text-[#9c2d7b] sm:px-6 ${
          PERIODOS_RAPIDOS.includes(periodoRapido) ? "hidden sm:block" : ""
        }`}
      >
        Período: {verFecha(filtros.desde)} – {verFecha(filtros.hasta)}
        {!filtros.desde && !filtros.hasta && " (todo el historial)"}
      </p>
      {!rangoValido && (
        <p className="px-4 pb-4 text-base font-medium text-[#b5368f] sm:px-6">
          La fecha «Desde» no puede ser posterior a «Hasta».
        </p>
      )}

      {/* Listado: tarjetas en celular, tabla desde pantallas medianas */}
      <div className="flex flex-1 px-4 pb-6 sm:px-6">
        <div className="w-full md:rounded-2xl md:border md:border-[#e6b8d4] md:bg-white md:p-5 md:shadow-sm md:shadow-[#b5368f]/10">
          {/* Celular: tarjetas con lo mínimo; el resto aparece al abrirlas */}
          <div className="md:hidden">
            {mensajeVacio && <p className="py-2 text-base font-medium text-[#9c2d7b]">{mensajeVacio}</p>}
            <ul className="flex flex-col gap-3">
              {filtradas.map((v) => {
                const estado = estadoDe(v);
                const desplegada = abierta === v.id;
                return (
                  <li
                    key={v.id}
                    className={`rounded-2xl border bg-white shadow-sm shadow-[#b5368f]/10 ${
                      desplegada ? "border-[#b5368f]" : "border-[#e6b8d4]"
                    } ${v.estado === "ANULADA" ? "opacity-70" : ""}`}
                  >
                    <button
                      type="button"
                      onClick={() => alternar(v.id)}
                      aria-expanded={desplegada}
                      className="flex w-full cursor-pointer items-center gap-3 p-4 text-left"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-lg font-bold text-[#b5368f]">Folio {v.folio ?? "—"}</span>
                          {esHoy(v.fecha) && <EtiquetaHoy />}
                          {v.estado === "CONFIRMADA" && idsPendientes.has(v.id) && <EtiquetaPendiente />}
                          {v.estado === "ANULADA" && (
                            <span className={`rounded-full px-3 py-0.5 text-base font-semibold ${estado.clase}`}>
                              {estado.texto}
                            </span>
                          )}
                        </div>
                        <p className="text-base text-[#9c2d7b]">
                          {fechaCorta(v.fecha)}
                          {esAdmin && ` · ${nombreLocal(v.local)}`}
                        </p>
                      </div>
                      <span
                        className={`text-xl font-bold text-[#1f1218] ${
                          v.estado === "ANULADA" ? "line-through" : ""
                        }`}
                      >
                        {clp(v.monto_total)}
                      </span>
                      <ChevronDown
                        size={22}
                        className={`shrink-0 text-[#b5368f] transition-transform ${desplegada ? "rotate-180" : ""}`}
                      />
                    </button>
                    {desplegada && <div className="border-t border-[#e6b8d4] px-4 py-3">{detalle(v)}</div>}
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Pantallas medianas y grandes */}
          <div className="hidden overflow-x-auto md:block">
            <table className="w-full min-w-[46rem] text-left text-base text-[#1f1218]">
              <thead>
                <tr className="border-b border-[#e6b8d4] text-base text-[#9c2d7b]">
                  <th className="py-2 pr-3 font-semibold" aria-sort={ariaOrden("folio")}>
                    <button
                      type="button"
                      onClick={() => tocarEncabezado("folio")}
                      className="flex cursor-pointer items-center gap-1 font-semibold hover:underline"
                    >
                      Folio {indicadorOrden("folio")}
                    </button>
                  </th>
                  <th className="py-2 pr-3 font-semibold" aria-sort={ariaOrden("fecha")}>
                    <button
                      type="button"
                      onClick={() => tocarEncabezado("fecha")}
                      className="flex cursor-pointer items-center gap-1 font-semibold hover:underline"
                    >
                      Fecha {indicadorOrden("fecha")}
                    </button>
                  </th>
                  {esAdmin && <th className="py-2 pr-3 font-semibold">Local</th>}
                  <th className="py-2 pr-3 font-semibold">Trabajadora</th>
                  <th className="py-2 pr-3 font-semibold">Pago</th>
                  <th className="py-2 pr-3 font-semibold" aria-sort={ariaOrden("total")}>
                    <button
                      type="button"
                      onClick={() => tocarEncabezado("total")}
                      className="flex cursor-pointer items-center gap-1 font-semibold hover:underline"
                    >
                      Total {indicadorOrden("total")}
                    </button>
                  </th>
                  <th className="py-2 pr-3 font-semibold">Estado</th>
                  <th className="w-8" />
                </tr>
              </thead>
              <tbody>
                {mensajeVacio && (
                  <tr>
                    <td colSpan={8} className="py-4 font-medium text-[#9c2d7b]">
                      {mensajeVacio}
                    </td>
                  </tr>
                )}

                {filtradas.map((v) => {
                  const estado = estadoDe(v);
                  const desplegada = abierta === v.id;
                  return (
                    <Fragment key={v.id}>
                      <tr
                        onClick={() => alternar(v.id)}
                        className={`cursor-pointer border-b border-[#f7e3f1] hover:bg-[#fbeef6] ${
                          v.estado === "ANULADA" ? "text-gray-500" : ""
                        }`}
                      >
                        <td className="py-3 pr-3 font-bold text-[#b5368f]">{v.folio ?? "—"}</td>
                        <td className="py-3 pr-3">
                          <div className="flex flex-wrap items-center gap-2">
                            {fechaCorta(v.fecha)}
                            {esHoy(v.fecha) && <EtiquetaHoy />}
                          </div>
                        </td>
                        {esAdmin && <td className="py-3 pr-3">{nombreLocal(v.local)}</td>}
                        <td className="py-3 pr-3">{trabajadorasDe(v).join(", ") || "—"}</td>
                        <td className="py-3 pr-3">{PAGOS[v.metodo_pago] ?? v.metodo_pago}</td>
                        <td className={`py-3 pr-3 font-bold ${v.estado === "ANULADA" ? "line-through" : ""}`}>
                          {clp(v.monto_total)}
                        </td>
                        <td className="py-3 pr-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className={`rounded-full px-3 py-1 text-base font-semibold ${estado.clase}`}>
                              {estado.texto}
                            </span>
                            {v.estado === "CONFIRMADA" && idsPendientes.has(v.id) && <EtiquetaPendiente />}
                          </div>
                        </td>
                        <td className="py-3">
                          <ChevronDown
                            size={20}
                            className={`text-[#b5368f] transition-transform ${desplegada ? "rotate-180" : ""}`}
                          />
                        </td>
                      </tr>

                      {desplegada && (
                        <tr className="border-b border-[#f7e3f1] bg-[#fbeef6]">
                          <td colSpan={8} className="px-4 py-4">
                            {/* Misma tarjeta que en el celular, ocupando todo el ancho */}
                            <div className="w-full rounded-2xl border border-[#e6b8d4] bg-white px-4 py-3 shadow-sm shadow-[#b5368f]/10">
                              {detalle(v)}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Páginas: el servidor entrega 50 ventas por vez */}
          {totalPaginas > 1 && (
            <nav
              aria-label="Páginas del listado"
              className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-[#f0cfe3] pt-4"
            >
              <p className="text-base font-medium text-[#9c2d7b]">
                Mostrando {primeraDePagina}–{ultimaDePagina} de {resumen.cantidad}
              </p>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => irAPagina(pagina - 1)}
                  disabled={pagina <= 1}
                  aria-label="Página anterior"
                  className="flex h-11 cursor-pointer items-center gap-1 rounded-lg border border-[#b5368f] bg-white px-3 text-base font-semibold text-[#b5368f] hover:bg-[#fbeef6] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <ChevronLeft size={18} />
                  Anterior
                </button>
                <span className="px-2 text-base font-semibold text-[#1f1218]">
                  Página {pagina} de {totalPaginas}
                </span>
                <button
                  type="button"
                  onClick={() => irAPagina(pagina + 1)}
                  disabled={pagina >= totalPaginas}
                  aria-label="Página siguiente"
                  className="flex h-11 cursor-pointer items-center gap-1 rounded-lg border border-[#b5368f] bg-white px-3 text-base font-semibold text-[#b5368f] hover:bg-[#fbeef6] disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Siguiente
                  <ChevronRight size={18} />
                </button>
              </div>
            </nav>
          )}
        </div>
      </div>

      {/* Panel de filtros, siempre montado para poder animarlo:
          celular → sube desde abajo; computador → aparece con fundido y un leve zoom */}
      <div
        inert={!panel}
        aria-hidden={!panel}
        className={`fixed inset-0 z-[60] flex items-end justify-center transition-all duration-300 sm:items-center sm:p-6 ${
          panel ? "visible bg-black/40" : "invisible bg-black/0"
        }`}
        onClick={cerrarPanel}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Filtros"
          onClick={(e) => e.stopPropagation()}
          className={`flex max-h-[90vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl transition-all duration-300 ease-out sm:max-w-xl sm:rounded-3xl ${
            panel
              ? "translate-y-0 opacity-100 sm:scale-100"
              : "translate-y-full opacity-0 sm:translate-y-4 sm:scale-95"
          }`}
        >
          <div className="flex items-center gap-3 border-b border-[#f0cfe3] px-6 py-5">
            <h3 className="text-2xl font-bold text-[#1f1218]">Filtros</h3>
            {activos > 0 && (
              <span className="flex h-7 min-w-7 items-center justify-center rounded-full bg-[#f7e3f1] px-2 text-base font-bold text-[#b5368f]">
                {activos}
              </span>
            )}
            <button
              type="button"
              onClick={cerrarPanel}
              aria-label="Cerrar filtros"
              className="ml-auto cursor-pointer rounded-full p-2 text-[#1f1218] hover:bg-[#f7e3f1] hover:text-[#b5368f]"
            >
              <X size={24} />
            </button>
          </div>

          <div className="flex flex-col gap-6 overflow-y-auto px-6 py-5">
            <div>
              <label className={etiqueta}>Período</label>
              <div className="mb-3">
                <Opciones
                  valor={periodoDelPanel}
                  onChange={(nombre) => {
                    const a = atajos.find((x) => x.nombre === nombre);
                    setPeriodoPanel(nombre);
                    setBorrador({ ...borrador, desde: a.desde, hasta: a.hasta });
                  }}
                  opciones={atajos.map((a) => [a.nombre, a.nombre])}
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <span className="mb-1 block text-base text-[#9c2d7b]">Desde</span>
                  <input
                    type="date"
                    value={borrador.desde}
                    onChange={(e) => setBorrador({ ...borrador, desde: e.target.value })}
                    className={campo}
                  />
                </div>
                <div>
                  <span className="mb-1 block text-base text-[#9c2d7b]">Hasta</span>
                  <input
                    type="date"
                    value={borrador.hasta}
                    onChange={(e) => setBorrador({ ...borrador, hasta: e.target.value })}
                    className={campo}
                  />
                </div>
              </div>
              {!borradorValido && (
                <p className="mt-2 text-base font-medium text-[#b5368f]">
                  La fecha «Desde» no puede ser posterior a «Hasta».
                </p>
              )}
            </div>

            {esAdmin && (
              <div>
                <label className={etiqueta}>Local</label>
                <Opciones
                  valor={borrador.local}
                  onChange={cambiarBorrador("local")}
                  opciones={[["", "Todos"], ...SUCURSALES.map((s) => [String(s.id), s.nombre])]}
                />
              </div>
            )}

            <div>
              <label className={etiqueta}>Estado</label>
              <Opciones
                valor={borrador.estado}
                onChange={cambiarBorrador("estado")}
                opciones={[
                  ["", "Todos"],
                  ["CONFIRMADA", "Confirmada"],
                  ["ANULADA", "Anulada"],
                ]}
              />
            </div>

            <div>
              <label className={etiqueta}>Método de pago</label>
              <Opciones
                valor={borrador.pago}
                onChange={cambiarBorrador("pago")}
                opciones={[["", "Todos"], ...Object.entries(PAGOS)]}
              />
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 border-t border-[#f0cfe3] px-6 py-4">
            <button
              type="button"
              onClick={() => {
                setBorrador(porDefecto());
                setPeriodoPanel("Hoy");
              }}
              className="cursor-pointer text-base font-semibold text-[#b5368f] hover:underline"
            >
              Restablecer filtros
            </button>
            <button
              type="button"
              onClick={aplicar}
              disabled={!borradorValido}
              className="h-12 cursor-pointer rounded-lg bg-[#b5368f] px-6 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50"
            >
              Aplicar filtros
            </button>
          </div>
        </div>
      </div>

      {/* Panel de descarga (solo ADMIN), con la misma animación que el de filtros */}
      {esAdmin && (
        <div
          inert={!descarga}
          aria-hidden={!descarga}
          className={`fixed inset-0 z-[60] flex items-end justify-center transition-all duration-300 sm:items-center sm:p-6 ${
            descarga ? "visible bg-black/40" : "invisible bg-black/0"
          }`}
          onClick={cerrarDescarga}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Descargar ventas"
            onClick={(e) => e.stopPropagation()}
            className={`flex max-h-[90vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl transition-all duration-300 ease-out sm:max-w-md sm:rounded-3xl ${
              descarga
                ? "translate-y-0 opacity-100 sm:scale-100"
                : "translate-y-full opacity-0 sm:translate-y-4 sm:scale-95"
            }`}
          >
            <div className="flex items-start gap-3 border-b border-[#f0cfe3] px-6 py-5">
              <div className="min-w-0 flex-1">
                <h3 className="text-2xl font-bold text-[#1f1218]">Descargar ventas</h3>
                <p className="text-base font-medium text-[#9c2d7b]">
                  {resumen.cantidad} {resumen.cantidad === 1 ? "venta" : "ventas"} según los filtros actuales
                </p>
              </div>
              <button
                type="button"
                onClick={cerrarDescarga}
                aria-label="Cerrar"
                className="cursor-pointer rounded-full p-2 text-[#1f1218] hover:bg-[#f7e3f1] hover:text-[#b5368f]"
              >
                <X size={24} />
              </button>
            </div>

            <div className="flex flex-col gap-4 px-6 py-6">
              <button
                type="button"
                onClick={exportar}
                disabled={exportando || exportandoPdf || resumen.cantidad === 0}
                className="flex h-24 w-full cursor-pointer items-center justify-center gap-4 rounded-2xl bg-[#b5368f] px-6 text-xl font-bold text-white shadow-md shadow-[#b5368f]/30 hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <FileSpreadsheet size={32} />
                {exportando ? "Descargando..." : "Descargar en Excel"}
              </button>

              <button
                type="button"
                onClick={exportarPdf}
                disabled={exportando || exportandoPdf || resumen.cantidad === 0}
                className="flex h-24 w-full cursor-pointer items-center justify-center gap-4 rounded-2xl border-2 border-[#b5368f] bg-white px-6 text-xl font-bold text-[#b5368f] hover:bg-[#fbeef6] disabled:cursor-not-allowed disabled:opacity-50"
              >
                <FileText size={32} />
                {exportandoPdf ? "Generando PDF..." : "Descargar en PDF"}
              </button>

              {errorDescarga && <p className="text-base font-medium text-[#b5368f]">{errorDescarga}</p>}
              <CarpetaDestino tipo="ventas" />
            </div>
          </div>
        </div>
      )}

      {/* Panel de la clave de anulación (solo ADMIN), con la misma animación que los otros */}
      {esAdmin && (
        <div
          inert={!panelClave}
          aria-hidden={!panelClave}
          className={`fixed inset-0 z-[60] flex items-end justify-center transition-all duration-300 sm:items-center sm:p-6 ${
            panelClave ? "visible bg-black/40" : "invisible bg-black/0"
          }`}
          onClick={cerrarPanelClave}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Clave de anulación"
            onClick={(e) => e.stopPropagation()}
            className={`flex max-h-[90vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl transition-all duration-300 ease-out sm:max-w-md sm:rounded-3xl ${
              panelClave
                ? "translate-y-0 opacity-100 sm:scale-100"
                : "translate-y-full opacity-0 sm:translate-y-4 sm:scale-95"
            }`}
          >
            <div className="flex items-center gap-3 border-b border-[#f0cfe3] px-6 py-5">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#f7e3f1] text-[#b5368f]">
                <Key size={22} />
              </span>
              <h3 className="text-2xl font-bold text-[#1f1218]">
                {estadoClave && !estadoClave.existe ? "Crear clave de anulación" : "Clave de anulación"}
              </h3>
              <button
                type="button"
                onClick={cerrarPanelClave}
                disabled={guardandoClave}
                aria-label="Cerrar"
                className="ml-auto cursor-pointer rounded-full p-2 text-[#1f1218] hover:bg-[#f7e3f1] hover:text-[#b5368f] disabled:opacity-50"
              >
                <X size={24} />
              </button>
            </div>

            <div className="flex flex-col gap-4 overflow-y-auto px-6 py-5">
              <p className="text-base font-medium text-[#9c2d7b]">
                {estadoClave === null
                  ? "Cargando..."
                  : !estadoClave.existe
                    ? "Aún no hay una clave. Créala aquí: mientras no exista, nadie podrá anular ventas."
                    : `Última actualización: ${fechaCorta(estadoClave.fecha_actualizacion)}${
                        estadoClave.actualizada_por ? ` · por ${estadoClave.actualizada_por}` : ""
                      }`}
              </p>
              <p className="text-base text-[#1f1218]">
                Esta clave la usan la administradora y las recepcionistas para anular ventas. Al cambiarla, la anterior
                deja de servir.
              </p>

              <div>
                <label htmlFor="clave-nueva" className={etiqueta}>
                  Clave nueva
                </label>
                <div className="relative">
                  <input
                    id="clave-nueva"
                    type={verClaveNueva ? "text" : "password"}
                    autoComplete="new-password"
                    value={claveNueva}
                    maxLength={CLAVE_MAXIMO}
                    onChange={(e) => {
                      setClaveNueva(e.target.value);
                      setErrorClave("");
                    }}
                    placeholder={`Mínimo ${CLAVE_MINIMO} caracteres`}
                    className={`${campo} pr-12`}
                  />
                  <button
                    type="button"
                    onClick={() => setVerClaveNueva((v) => !v)}
                    aria-label={verClaveNueva ? "Ocultar clave" : "Mostrar clave"}
                    className="absolute right-3 top-1/2 -translate-y-1/2 cursor-pointer text-[#b5368f]"
                  >
                    {verClaveNueva ? <Eye size={20} /> : <EyeOff size={20} />}
                  </button>
                </div>
              </div>

              <div>
                <label htmlFor="clave-repetida" className={etiqueta}>
                  Repetir clave
                </label>
                <input
                  id="clave-repetida"
                  type={verClaveNueva ? "text" : "password"}
                  autoComplete="new-password"
                  value={claveRepetida}
                  maxLength={CLAVE_MAXIMO}
                  onChange={(e) => {
                    setClaveRepetida(e.target.value);
                    setErrorClave("");
                  }}
                  placeholder="Escríbela otra vez"
                  className={campo}
                />
              </div>

              {errorClave && <p className="text-base font-medium text-[#b5368f]">{errorClave}</p>}
            </div>

            <div className="flex items-center justify-end gap-3 border-t border-[#f0cfe3] px-6 py-4">
              <button
                type="button"
                onClick={cerrarPanelClave}
                disabled={guardandoClave}
                className="h-12 cursor-pointer rounded-lg border border-gray-300 bg-white px-5 text-base font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50"
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={guardarClave}
                disabled={guardandoClave || claveNueva.length < CLAVE_MINIMO || !claveRepetida}
                className="h-12 cursor-pointer rounded-lg bg-[#b5368f] px-6 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50"
              >
                {guardandoClave ? "Guardando..." : estadoClave && !estadoClave.existe ? "Crear clave" : "Guardar clave"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Ventana de anulación (administradora y recepcionista, con la clave).
          Siempre montada para poder animarla, igual que los otros paneles */}
      <div
        inert={!dialogo}
        aria-hidden={!dialogo}
        className={`fixed inset-0 z-[60] flex items-end justify-center transition-all duration-300 sm:items-center sm:p-6 ${
          dialogo ? "visible bg-black/40" : "invisible bg-black/0"
        }`}
        onClick={cerrarAnulacion}
      >
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Anular venta"
          onClick={(e) => e.stopPropagation()}
          className={`flex max-h-[90vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl transition-all duration-300 ease-out sm:max-w-md sm:rounded-3xl ${
            dialogo
              ? "translate-y-0 opacity-100 sm:scale-100"
              : "translate-y-full opacity-0 sm:translate-y-4 sm:scale-95"
          }`}
        >
          <div className="flex items-center gap-3 border-b border-[#f0cfe3] px-6 py-5">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-[#f7e3f1] text-[#b5368f]">
              <Ban size={22} />
            </span>
            <h3 className="text-2xl font-bold text-[#1f1218]">Anular venta</h3>
            <button
              type="button"
              onClick={cerrarAnulacion}
              disabled={enviandoAnulacion}
              aria-label="Cerrar"
              className="ml-auto cursor-pointer rounded-full p-2 text-[#1f1218] hover:bg-[#f7e3f1] hover:text-[#b5368f] disabled:opacity-50"
            >
              <X size={24} />
            </button>
          </div>

          <div className="flex flex-col gap-4 overflow-y-auto px-6 py-5">
            <p className="text-base text-[#1f1218]">
              Venta con folio <span className="font-bold text-[#b5368f]">{anulando?.folio ?? "—"}</span>
              {anulando && <> | {clp(anulando.monto_total)}</>}
            </p>

            {!confirmando ? (
              <>
                <p className="text-base text-[#9c2d7b]">
                  La venta quedará anulada y se devolverá el stock de los productos. Esta acción no se puede deshacer.
                </p>

                <div>
                  <label htmlFor="motivo-anulacion" className={etiqueta}>
                    Motivo
                  </label>
                  <textarea
                    id="motivo-anulacion"
                    ref={motivoRef}
                    rows={3}
                    maxLength={MOTIVO_MAXIMO}
                    value={motivo}
                    onChange={(e) => setMotivo(e.target.value)}
                    placeholder="Ej: La clienta se arrepintió del servicio"
                    className="w-full cursor-text resize-none rounded-lg border border-[#e6b8d4] bg-white px-3 py-2 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30"
                  />
                  <div className="flex justify-between gap-3 text-sm font-medium text-[#9c2d7b]">
                    <span>{!motivoValido && `Escribe al menos ${MOTIVO_MINIMO} letras.`}</span>
                    <span>
                      {motivo.length}/{MOTIVO_MAXIMO}
                    </span>
                  </div>
                </div>

                <div>
                  <label htmlFor="clave-anulacion" className={etiqueta}>
                    Clave de anulación
                  </label>
                  <div className="relative">
                    <input
                      id="clave-anulacion"
                      type={verClave ? "text" : "password"}
                      autoComplete="off"
                      value={clave}
                      maxLength={CLAVE_MAXIMO}
                      onChange={(e) => {
                        setClave(e.target.value);
                        setErrorMotivo("");
                      }}
                      placeholder="Escribe la clave"
                      className={`${campo} pr-12`}
                    />
                    <button
                      type="button"
                      onClick={() => setVerClave((v) => !v)}
                      aria-label={verClave ? "Ocultar clave" : "Mostrar clave"}
                      className="absolute right-3 top-1/2 -translate-y-1/2 cursor-pointer text-[#b5368f]"
                    >
                      {verClave ? <Eye size={20} /> : <EyeOff size={20} />}
                    </button>
                  </div>
                </div>

                {errorMotivo && <p className="text-base font-medium text-[#b5368f]">{errorMotivo}</p>}
              </>
            ) : (
              <p className="rounded-lg bg-amber-100 px-4 py-3 text-base font-semibold text-amber-800">
                ¿Seguro que quieres anular la venta con folio {anulando?.folio ?? "—"}? Esta acción no se puede
                deshacer.
              </p>
            )}
          </div>

          <div className="flex items-center justify-end gap-3 border-t border-[#f0cfe3] px-6 py-4">
            <button
              type="button"
              onClick={confirmando ? () => setConfirmando(false) : cerrarAnulacion}
              disabled={enviandoAnulacion || verificando}
              className="h-12 cursor-pointer rounded-lg border border-gray-300 bg-white px-5 text-base font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50"
            >
              Volver
            </button>
            <button
              type="button"
              onClick={confirmando ? confirmarAnulacion : continuarAnulacion}
              disabled={enviandoAnulacion || verificando || !motivoValido || !clave}
              className="h-12 cursor-pointer rounded-lg bg-[#b5368f] px-6 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {confirmando
                ? enviandoAnulacion
                  ? "Anulando..."
                  : "Sí, anular venta"
                : verificando
                  ? "Verificando..."
                  : "Continuar"}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}