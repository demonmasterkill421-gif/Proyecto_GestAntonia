import { useState, useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import toast from "react-hot-toast";
import { Clock, Coffee, Plus, TriangleAlert, UserX } from "lucide-react";
import { cambiarEstado, marcarFalta, obtenerAgenda, quitarFalta } from "../../../api/reservas.api";
import { useAuth } from "../../../auth/AuthContext";
import { useTitulo } from "../../../hooks/useTitulo";
import { Sidebar } from "../../../components/Sidebar";
import { useSucursales } from "../../../hooks/useSucursal";
import { BotonWhatsApp } from "../comun/BotonWhatsApp";
import { MENSAJES } from "../comun/whatsapp";
import { ESTADOS, estadoDe } from "../comun/estados";
import {
  BOTON_DESTACADO, BOTON_PELIGRO, BOTON_SECUNDARIO, CAMPO, CAMPO_TEXTO, ETIQUETA, MENSAJE_ERROR, SECCION,
  SUBTITULO_PAGINA, TITULO_PAGINA,
} from "../comun/estilos";
import { ModalAgendar } from "./ModalAgendar";
import { ModalReservas } from "../comun/ModalReservas";
import { PanelDetalleReserva } from "../reserva/DetalleReserva";

// Cuántas especialistas se ven a la vez. Desde la 5.ª aparece la barra para deslizar hacia el lado,
// así las columnas no se achican hasta cortar los nombres cuando el local tiene muchas especialistas.
const VISIBLES = 4;
const ANCHO_HORA = "5rem";

// Bloques donde no se puede agendar: por una falta, por su horario (desayuno, fuera de horario) o, hoy, por su asistencia
const ESTILO_BLOQUEO = {
  AUSENTE: "bg-rose-50 border-rose-400 text-rose-800",
  DESAYUNO: "bg-amber-50 border-amber-300 text-amber-800",
  FUERA_HORARIO: "bg-gray-100 border-gray-300 text-gray-500",
  EN_COLACION: "bg-orange-50 border-orange-400 text-orange-800",
  SE_RETIRO: "bg-gray-100 border-gray-400 text-gray-600",
};
// Color del estado de asistencia de hoy, bajo el nombre de la especialista
const ESTILO_ASISTENCIA = {
  EN_JORNADA: "bg-green-100 text-green-800",
  EN_COLACION: "bg-orange-100 text-orange-800",
  SE_RETIRO: "bg-gray-200 text-gray-700",
  SIN_ENTRADA: "bg-slate-100 text-slate-600",
};

// ¿El bloque ya pasó? Se puede agendar desde el bloque de 30 minutos en curso (la API revisa lo mismo).
function yaPaso(inicioBloque) {
  const ahora = new Date();
  ahora.setMinutes(ahora.getMinutes() < 30 ? 0 : 30, 0, 0);
  return new Date(inicioBloque) < ahora;
}

// Primer mensaje de error de la API (detail, inicio, motivo…)
function mensajeDeError(err) {
  const data = err.response?.data;
  if (!data || typeof data !== "object") return "No se pudo cambiar el estado.";
  const primero = Object.entries(data).find(([campo]) => campo !== "sugerencias")?.[1];
  return Array.isArray(primero) ? primero[0] : String(primero ?? "No se pudo cambiar el estado.");
}

export default function Agenda() {
  useTitulo("Agenda del día");
  const { usuario } = useAuth();

  const [searchParams, setSearchParams] = useSearchParams();
  // Fecha de hoy en hora de Chile. toISOString() usa UTC: después de las 21:00 daba el día siguiente.
  const fechaHoy = new Date().toLocaleDateString("en-CA", { timeZone: "America/Santiago" }); // AAAA-MM-DD
  const fechaUrl = searchParams.get("fecha") || fechaHoy;

  const [agenda, setAgenda] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);
  const localActual = useRef("");

  // Menú de clic derecho (como en Reservo) y ventana para el motivo al suspender
  const [menu, setMenu] = useState(null); // { x, y, reserva }
  const [suspender, setSuspender] = useState(null); // reserva
  const [motivo, setMotivo] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [filtro, setFiltro] = useState(""); // "" = todas las especialistas, o el id de una
  // Falta de una especialista: ventana para confirmarla (con motivo opcional)
  const [falta, setFalta] = useState(null); // { esp, reservas }
  const [motivoFalta, setMotivoFalta] = useState("");
  // Ventana «Agendar» sobre la agenda: { especialista, nombreEspecialista, inicio }
  const [agendar, setAgendar] = useState(null);
  // Ventana con el detalle de una reserva (id), también sobre la agenda
  const [detalle, setDetalle] = useState(null);

  const cargarDatos = async (fecha, idLocal) => {
    localActual.current = idLocal;
    setCargando(true);
    setError(null);
    try {
      const respuesta = await obtenerAgenda(fecha, idLocal);
      setAgenda(respuesta.data);
    } catch (err) {
      if (err.response?.status === 400 && err.response.data?.local) {
        setError("Por favor, selecciona un local en el menú superior para ver la agenda.");
      } else {
        setError("Error al cargar la agenda. Intenta de nuevo.");
      }
    }
    setCargando(false);
  };

  // Locales del selector del encabezado (la misma lista y el mismo orden que muestra el selector)
  const sucursales = useSucursales();
  const primerLocal = sucursales[0]?.id ?? "";

  useEffect(() => {
    // La administradora usa el local del selector del encabezado. Si todavía no ha elegido uno,
    // se usa el primero de la lista, que es el que el selector muestra (antes se usaba el id 1 y la
    // agenda podía mostrar un local distinto al del selector).
    let idLocal = "";
    if (usuario?.rol === "ADMIN") {
      try { idLocal = localStorage.getItem("sucursal") || ""; } catch { idLocal = ""; }
      idLocal = idLocal || String(primerLocal);
      if (!idLocal) return;                       // espera la lista de locales
    }
    cargarDatos(fechaUrl, idLocal);

    const alCambiarLocal = (evento) => cargarDatos(fechaUrl, evento.detail.id);
    window.addEventListener("gestantonia:sucursal-cambiada", alCambiarLocal);

    return () => window.removeEventListener("gestantonia:sucursal-cambiada", alCambiarLocal);
  }, [fechaUrl, usuario, primerLocal]);

  // El menú se cierra al hacer clic en otro lado, al hacer scroll o con Escape
  useEffect(() => {
    if (!menu) return;
    const cerrar = () => setMenu(null);
    const conTecla = (e) => e.key === "Escape" && setMenu(null);
    window.addEventListener("click", cerrar);
    window.addEventListener("scroll", cerrar, true);
    window.addEventListener("keydown", conTecla);
    return () => {
      window.removeEventListener("click", cerrar);
      window.removeEventListener("scroll", cerrar, true);
      window.removeEventListener("keydown", conTecla);
    };
  }, [menu]);

  const manejarCambioFecha = (evento) => {
    setSearchParams({ fecha: evento.target.value });
  };

  const abrirMenu = (evento, reserva) => {
    evento.preventDefault();
    const ancho = 220;
    const alto = 360;
    setMenu({
      x: Math.min(evento.clientX, window.innerWidth - ancho - 8),
      y: Math.min(evento.clientY, window.innerHeight - alto - 8),
      reserva,
    });
  };

  const aplicarEstado = async (reserva, estado, motivoSuspension = "") => {
    setGuardando(true);
    try {
      await cambiarEstado(reserva.id, estado, motivoSuspension);
      toast.success(`${reserva.cliente_nombre}: ${estadoDe(estado).nombre}`);
      setSuspender(null);
      await cargarDatos(fechaUrl, localActual.current);
    } catch (err) {
      toast.error(mensajeDeError(err));
    } finally {
      setGuardando(false);
    }
  };

  const elegirEstado = (estado) => {
    const reserva = menu.reserva;
    setMenu(null);
    if (estado === reserva.estado) return;
    if (estado === "CANCELADA") {
      setMotivo("");
      setSuspender(reserva); // pide el motivo antes de suspender
      return;
    }
    aplicarEstado(reserva, estado);
  };

  const guardarFalta = async (e) => {
    e.preventDefault();
    setGuardando(true);
    try {
      const { data } = await marcarFalta(falta.esp.id, fechaUrl, motivoFalta.trim());
      const n = data.afectadas.length;
      toast.success(n ? `Falta registrada. Avisa a ${n} ${n === 1 ? "clienta" : "clientas"} (lista bajo la agenda).` : "Falta registrada.");
      setFalta(null);
      await cargarDatos(fechaUrl, localActual.current);
    } catch (err) {
      toast.error(mensajeDeError(err));
    } finally {
      setGuardando(false);
    }
  };

  const eliminarFalta = async (esp) => {
    setGuardando(true);
    try {
      await quitarFalta(esp.ausencia.id);
      toast.success(`${esp.nombre} vuelve a estar disponible ese día.`);
      await cargarDatos(fechaUrl, localActual.current);
    } catch (err) {
      toast.error(mensajeDeError(err));
    } finally {
      setGuardando(false);
    }
  };

  // Al guardar en la ventana «Agendar»: se cierra y la agenda se recarga (o va al día de la reserva)
  const alCrearReserva = async (reserva) => {
    toast.success(`Reserva agendada: ${reserva.cliente_nombre ?? "clienta"}`);
    setAgendar(null);
    const fecha = reserva.inicio.slice(0, 10);
    if (fecha !== fechaUrl) setSearchParams({ fecha });
    else await cargarDatos(fechaUrl, localActual.current);
  };

  if (cargando && !agenda) return <Sidebar><p className="text-base font-medium text-[#9c2d7b]">Cargando agenda…</p></Sidebar>;
  if (error) return <Sidebar><div className={MENSAJE_ERROR} role="alert">{error}</div></Sidebar>;
  if (!agenda) return null;

  // Columnas a mostrar (todas o la especialista elegida). Las celdas vienen en el mismo orden.
  const columnas = agenda.especialistas
    .map((esp, indice) => ({ esp, indice }))
    .filter(({ esp }) => !filtro || String(esp.id) === filtro);
  const cantidad = columnas.length;
  // Hasta 4 columnas ocupan todo el ancho; con más, la tabla crece y se desliza (cada columna = 1/4).
  const estiloTabla = {
    width: cantidad <= VISIBLES ? "100%" : `calc(${ANCHO_HORA} + ${cantidad} * (100% - ${ANCHO_HORA}) / ${VISIBLES})`,
    minWidth: `calc(${ANCHO_HORA} + ${cantidad} * 11rem)`, // en celular, mínimo 11rem por columna
  };

  return (
    <Sidebar>
      <div className="mx-auto max-w-7xl text-[#1f1218]">

        <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className={TITULO_PAGINA}>Agenda del día</h1>
            <p className={SUBTITULO_PAGINA}>{agenda.local.nombre}</p>
          </div>
          <button
            type="button"
            onClick={() => setAgendar({ especialista: filtro, nombreEspecialista: "", inicio: "" })}
            className={BOTON_DESTACADO}
          >
            <Plus size={20} aria-hidden="true" /> Nueva reserva
          </button>
        </div>

        <section className={`${SECCION} mb-6`}>
          <div className="flex flex-wrap items-end gap-4">
            <div className="w-full max-w-xs">
              <label htmlFor="fecha-agenda" className={ETIQUETA}>Fecha</label>
              <input
                id="fecha-agenda"
                type="date"
                value={fechaUrl}
                onChange={manejarCambioFecha}
                className={CAMPO}
              />
            </div>
            {agenda.especialistas.length > 1 && (
              <div className="w-full max-w-xs">
                <label htmlFor="filtro-especialista" className={ETIQUETA}>Especialista</label>
                <select
                  id="filtro-especialista"
                  value={filtro}
                  onChange={(e) => setFiltro(e.target.value)}
                  className={CAMPO}
                >
                  <option value="">Todas ({agenda.especialistas.length})</option>
                  {agenda.especialistas.map((esp) => (
                    <option key={esp.id} value={esp.id}>{esp.nombre}</option>
                  ))}
                </select>
              </div>
            )}
          </div>

          {/* Leyenda de colores */}
          <div className="mt-5 flex flex-wrap items-center gap-2 text-xs">
            <span className="font-semibold text-[#9c2d7b]">Estados:</span>
            {ESTADOS.map((e) => (
              <span key={e.valor} className={`rounded-full px-2 py-1 font-semibold ${e.chip}`}>{e.nombre}</span>
            ))}
            <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-1 font-semibold text-amber-800">Desayuno</span>
            <span className="rounded-full border border-gray-300 bg-gray-100 px-2 py-1 font-semibold text-gray-500">Fuera de horario</span>
            <span className="rounded-full border border-rose-400 bg-rose-50 px-2 py-1 font-semibold text-rose-800">Ausente</span>
            <span className="text-[#9c2d7b]">· Clic derecho sobre una reserva para cambiar su estado.</span>
          </div>
        </section>

        {agenda.especialistas.length === 0 ? (
          <div className="rounded-2xl border border-[#e6b8d4] bg-white p-8 text-center shadow-sm shadow-[#b5368f]/10">
            <p className="text-base text-[#9c2d7b]">Este local todavía no tiene especialistas activas.</p>
          </div>
        ) : (
          <>
          {cantidad > VISIBLES && (
            <p className="mb-2 text-sm text-[#9c2d7b]">
              {cantidad} especialistas · desliza la tabla hacia el lado para ver a todas →
            </p>
          )}
          {/* La tabla se desliza hacia el lado y hacia abajo; la columna Hora y los nombres quedan fijos */}
          <div className="max-h-[75vh] overflow-auto rounded-2xl border border-[#e6b8d4] bg-white shadow-lg shadow-[#b5368f]/15">
            <table className="table-fixed text-center border-separate border-spacing-0" style={estiloTabla}>
              <thead>
                <tr>
                  <th
                    style={{ width: ANCHO_HORA }}
                    className="sticky left-0 top-0 z-30 bg-[#fbeef6] py-3 px-2 border-r border-b border-[#f0cfe3] font-semibold text-[#9c2d7b]"
                  >
                    Hora
                  </th>
                  {columnas.map(({ esp, indice }) => (
                    <th
                      key={esp.id}
                      title={esp.nombre}
                      className="sticky top-0 z-20 bg-[#fbeef6] py-3 px-3 font-semibold text-[#1f1218] border-r border-b border-[#f0cfe3] last:border-r-0 truncate"
                    >
                      {esp.nombre} {!esp.activa && <span className="text-xs text-red-500 font-normal">(inactiva)</span>}
                      {esp.horario && (
                        <span className="mt-1 flex items-center justify-center gap-1 text-xs font-normal text-[#9c2d7b]" title={esp.horario}>
                          <Clock size={12} aria-hidden="true" /> <span className="truncate">{esp.horario}</span>
                        </span>
                      )}
                      {esp.asistencia && !esp.ausencia && (
                        <span className={`mt-1 inline-block rounded-full px-2 py-0.5 text-xs font-medium ${ESTILO_ASISTENCIA[esp.asistencia.tipo] ?? ""}`}>
                          {esp.asistencia.texto}
                        </span>
                      )}
                      {/* Falta: se marca para hoy o un día futuro; si fue un error, se quita */}
                      {esp.ausencia ? (
                        <span className="mt-1 flex flex-wrap items-center justify-center gap-1 text-xs font-normal">
                          <span className="rounded-full bg-rose-100 px-2 py-0.5 font-semibold text-rose-800" title={esp.ausencia.motivo}>
                            Ausente{esp.ausencia.motivo ? `: ${esp.ausencia.motivo}` : ""}
                          </span>
                          <button type="button" disabled={guardando} onClick={() => eliminarFalta(esp)}
                            className="cursor-pointer text-gray-500 underline hover:text-[#b5368f]">
                            Quitar falta
                          </button>
                        </span>
                      ) : esp.activa && fechaUrl >= fechaHoy && (
                        <button
                          type="button"
                          onClick={() => {
                            setMotivoFalta("");
                            const ids = new Set(agenda.bloques.map((b) => b.celdas[indice]?.reserva?.id).filter(Boolean));
                            setFalta({ esp, reservas: ids.size });
                          }}
                          className="mt-1 inline-flex cursor-pointer items-center gap-1 text-xs font-normal text-gray-500 hover:text-rose-700"
                        >
                          <UserX size={12} aria-hidden="true" /> Marcar falta
                        </button>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {agenda.bloques.map((bloque, indexFila) => (
                  <tr key={indexFila}>
                    <td className="sticky left-0 z-10 bg-white py-4 px-2 border-r border-b border-[#f0cfe3] font-semibold text-[#9c2d7b] align-top">
                      {bloque.hora}
                    </td>

                    {columnas.map(({ indice }) => bloque.celdas[indice]).map((celda, indexCelda) => {
                      if (celda.estado === "BLOQUEADO") {
                        const tipo = celda.bloqueo.tipo;
                        return (
                          <td key={indexCelda} className="border-r border-b border-[#f0cfe3] last:border-r-0 p-2 align-top">
                            <div className={`h-full border-l-4 p-3 rounded text-left ${ESTILO_BLOQUEO[tipo] ?? ESTILO_BLOQUEO.FUERA_HORARIO}`}>
                              <p className="flex items-center gap-1 text-sm font-semibold">
                                {(tipo === "DESAYUNO" || tipo === "EN_COLACION") && <Coffee size={14} aria-hidden="true" />}
                                {tipo === "AUSENTE" && <UserX size={14} aria-hidden="true" />}
                                {celda.bloqueo.texto}
                              </p>
                              <p className="mt-1 text-xs opacity-80">No se puede agendar</p>
                            </div>
                          </td>
                        );
                      }
                      if (celda.estado !== "OCUPADO") {
                        return (
                          <td key={indexCelda} className="border-r border-b border-[#f0cfe3] last:border-r-0 p-2 align-top">
                            {yaPaso(bloque.inicio) ? (
                              <div className="h-full rounded border-l-4 border-gray-200 bg-gray-50 p-3 text-left">
                                <p className="text-sm font-semibold text-gray-400">Hora pasada</p>
                              </div>
                            ) : (
                              <div className="h-full bg-[#fdf6fa] border-l-4 border-[#e6b8d4] p-3 rounded text-left flex flex-col justify-between">
                                <p className="font-bold text-[#9c2d7b] text-sm mb-2">Libre</p>
                                <button
                                  type="button"
                                  onClick={() => setAgendar({
                                    especialista: celda.especialista,
                                    nombreEspecialista: agenda.especialistas.find((e) => e.id === celda.especialista)?.nombre ?? "",
                                    inicio: bloque.inicio.slice(0, 16),
                                  })}
                                  className="inline-flex min-h-[32px] cursor-pointer items-center justify-center rounded-lg bg-[#b5368f] text-xs font-semibold text-white shadow-sm shadow-[#b5368f]/30 transition hover:bg-[#9c2d7b]"
                                >
                                  Agendar
                                </button>
                              </div>
                            )}
                          </td>
                        );
                      }
                      const est = estadoDe(celda.reserva.estado);
                      return (
                        <td key={indexCelda} className="border-r border-b border-[#f0cfe3] last:border-r-0 p-2 align-top">
                          <div
                            onContextMenu={(e) => abrirMenu(e, celda.reserva)}
                            title="Clic derecho para cambiar el estado"
                            className={`h-full border-l-4 p-3 rounded text-left ${est.bloque}`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className={`font-bold text-sm mb-1 ${est.texto}`}>{est.nombre}</p>
                                <button
                                  type="button"
                                  onClick={() => setDetalle(celda.reserva.id)}
                                  className="block cursor-pointer text-left text-xs text-gray-700 hover:text-[#b5368f] hover:underline"
                                >
                                  {celda.reserva.cliente_observacion && (
                                    <TriangleAlert size={14} className="mr-1 inline text-amber-600" aria-label="Tiene observación" />
                                  )}
                                  {celda.reserva.cliente_nombre} · {celda.reserva.servicio_nombre}
                                </button>
                                {celda.reserva.cliente_observacion && (
                                  <p className="mt-1 line-clamp-2 text-xs text-amber-800" title={celda.reserva.cliente_observacion}>
                                    {celda.reserva.cliente_observacion}
                                  </p>
                                )}
                              </div>
                              <BotonWhatsApp
                                compacto
                                telefono={celda.reserva.cliente_telefono}
                                texto={MENSAJES.confirmar.etiqueta}
                                mensaje={MENSAJES.confirmar.texto({ ...celda.reserva, local_nombre: agenda.local.nombre })}
                              />
                            </div>
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}

        {/* Clientas de especialistas que faltan: avisar por WhatsApp y reprogramar o suspender cada reserva */}
        {agenda.por_avisar?.length > 0 && (
          <div className="mt-6 rounded-xl border border-rose-300 bg-rose-50 p-6 shadow-sm">
            <h2 className="mb-1 flex items-center gap-2 text-lg font-semibold text-rose-900">
              <UserX size={20} aria-hidden="true" /> Clientas por avisar: su especialista falta
            </h2>
            <p className="mb-4 text-sm text-rose-800">
              Avísale a cada una por WhatsApp. Según lo que responda, reprograma la reserva para otro día o suspéndela (si prefiere otra especialista ese mismo día, suspéndela y agéndale una reserva nueva).
            </p>
            <ul className="divide-y divide-rose-200">
              {agenda.por_avisar.map((r) => {
                const est = estadoDe(r.estado);
                return (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
                    <span className="w-14 font-medium text-gray-700">{r.inicio.slice(11, 16)}</span>
                    <span className={`rounded-full px-2 py-1 text-xs font-semibold ${est.chip}`}>{est.nombre}</span>
                    <span className="font-medium">{r.cliente_nombre}</span>
                    <span className="text-sm text-gray-600">{r.servicio_nombre} · {r.especialista_nombre}</span>
                    <span className="ml-auto flex items-center gap-2">
                      <BotonWhatsApp
                        compacto
                        telefono={r.cliente_telefono}
                        texto={MENSAJES.ausencia.etiqueta}
                        mensaje={MENSAJES.ausencia.texto(r)}
                      />
                      <button type="button" onClick={() => setDetalle(r.id)}
                        className="inline-flex min-h-[36px] cursor-pointer items-center rounded-lg border border-rose-400 bg-white px-3 text-sm font-medium text-rose-800 hover:bg-rose-100">
                        Reprogramar o suspender
                      </button>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {/* Reservas del día que no ocupan horario: su espacio quedó libre, pero se pueden revisar */}
        {agenda.sin_horario?.length > 0 && (
          <div className="mt-6 rounded-2xl border border-[#e6b8d4] bg-white p-6 shadow-sm shadow-[#b5368f]/10">
            <h2 className="mb-1 text-lg font-bold text-[#1f1218]">Reservas que liberaron su horario</h2>
            <p className="mb-4 text-sm text-[#9c2d7b]">Suspendidas, de clientas que no llegaron o en lista de espera.</p>
            <ul className="divide-y divide-[#f0cfe3]">
              {agenda.sin_horario.map((r) => {
                const est = estadoDe(r.estado);
                return (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
                    <span className="w-14 font-medium text-gray-600">{r.inicio.slice(11, 16)}</span>
                    <span className={`rounded-full px-2 py-1 text-xs font-semibold ${est.chip}`}>{est.nombre}</span>
                    <button type="button" onClick={() => setDetalle(r.id)} className="cursor-pointer text-[#b5368f] hover:underline">
                      {r.cliente_nombre}
                    </button>
                    <span className="text-sm text-gray-600">{r.servicio_nombre} · {r.especialista_nombre}</span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>

      {/* Menú de clic derecho */}
      {menu && (
        <div
          role="menu"
          style={{ top: menu.y, left: menu.x }}
          onClick={(e) => e.stopPropagation()}
          className="fixed z-50 w-[220px] rounded-2xl border border-[#e6b8d4] bg-white py-1 shadow-xl shadow-[#b5368f]/20"
        >
          <p className="truncate px-3 py-2 text-xs font-semibold text-[#9c2d7b]">{menu.reserva.cliente_nombre}</p>
          {ESTADOS.map((e) => (
            <button
              key={e.valor}
              type="button"
              role="menuitem"
              disabled={guardando}
              onClick={() => elegirEstado(e.valor)}
              className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-[#fbeef6] ${e.valor === menu.reserva.estado ? "font-bold" : ""}`}
            >
              <span className={`h-3 w-3 rounded-full border-2 ${e.bloque}`} aria-hidden="true" />
              {e.nombre}
              {e.valor === menu.reserva.estado && <span className="ml-auto text-xs text-gray-400">actual</span>}
            </button>
          ))}
          <button
            type="button"
            onClick={() => { setDetalle(menu.reserva.id); setMenu(null); }}
            className="block w-full cursor-pointer border-t border-[#f0cfe3] px-3 py-2 text-left text-sm font-semibold text-[#b5368f] hover:bg-[#fbeef6]"
          >
            Ver detalle e histórico
          </button>
        </div>
      )}

      {/* Confirmar la falta de una especialista */}
      {falta && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm" role="dialog" aria-modal="true">
          <form onSubmit={guardarFalta} className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <h2 className="mb-1 text-2xl font-bold">Marcar falta</h2>
            <p className="mb-3 text-gray-600">
              {falta.esp.nombre} no viene el {fechaUrl.split("-").reverse().join("/")}. Su día completo quedará bloqueado.
              {falta.reservas > 0 && (
                <> Tiene <b>{falta.reservas} {falta.reservas === 1 ? "reserva" : "reservas"}</b>: seguirán en la agenda para avisar a cada clienta.</>
              )}
            </p>
            <label htmlFor="motivo-falta" className={ETIQUETA}>Motivo (opcional)</label>
            <input
              id="motivo-falta"
              maxLength={200}
              autoFocus
              value={motivoFalta}
              onChange={(e) => setMotivoFalta(e.target.value)}
              placeholder="Ej.: licencia médica"
              className={`${CAMPO} mb-4`}
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setFalta(null)} className={BOTON_SECUNDARIO}>
                Cancelar
              </button>
              <button type="submit" disabled={guardando} className={BOTON_PELIGRO}>
                {guardando ? "Guardando…" : "Marcar falta"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Motivo obligatorio para suspender */}
      {suspender && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm" role="dialog" aria-modal="true">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!motivo.trim()) {
                toast.error("Indica el motivo de la suspensión.");
                return;
              }
              aplicarEstado(suspender, "CANCELADA", motivo.trim());
            }}
            className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl"
          >
            <h2 className="mb-1 text-2xl font-bold">Suspender reserva</h2>
            <p className="mb-3 text-gray-600">
              {suspender.cliente_nombre} · {suspender.servicio_nombre} · {suspender.inicio.slice(11, 16)}. El horario quedará libre.
            </p>
            <label htmlFor="motivo-suspension" className={ETIQUETA}>Motivo (obligatorio)</label>
            <textarea
              id="motivo-suspension"
              rows={3}
              maxLength={200}
              autoFocus
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
              placeholder="Ej.: la clienta avisó que no puede asistir"
              className={`${CAMPO_TEXTO} mb-4`}
            />
            <div className="flex flex-wrap gap-3">
              <button type="submit" disabled={guardando} className={BOTON_PELIGRO}>
                {guardando ? "Suspendiendo…" : "Suspender"}
              </button>
              <button type="button" onClick={() => setSuspender(null)} className={BOTON_SECUNDARIO}>
                Volver
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Detalle de la reserva sobre la agenda; si cambia (estado, horario, suspensión), la agenda se recarga */}
      {detalle && (
        <ModalReservas titulo="Detalle de reserva" ancho="max-w-3xl" onCerrar={() => setDetalle(null)}>
          <PanelDetalleReserva
            key={detalle}
            id={detalle}
            embebido
            onCambio={() => cargarDatos(fechaUrl, localActual.current)}
            onAbrirReserva={setDetalle}
          />
        </ModalReservas>
      )}

      {/* Ventana «Agendar»: buscar o registrar a la clienta y completar la reserva sin salir de la agenda */}
      {agendar && (
        <ModalAgendar
          especialista={agendar.especialista}
          nombreEspecialista={agendar.nombreEspecialista}
          inicio={agendar.inicio}
          onCerrar={() => setAgendar(null)}
          onCreada={alCrearReserva}
        />
      )}
    </Sidebar>
  );
}
