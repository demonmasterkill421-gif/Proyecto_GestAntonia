import { useState, useEffect, useRef } from "react";
import { Link, useSearchParams } from "react-router-dom";
import toast from "react-hot-toast";
import { Clock, Coffee, TriangleAlert, UserX } from "lucide-react";
import { cambiarEstado, marcarFalta, obtenerAgenda, quitarFalta } from "../../../api/reservas.api";
import { useAuth } from "../../../auth/AuthContext";
import { useTitulo } from "../../../hooks/useTitulo";
import { Sidebar } from "../../../components/Sidebar";
import { BotonWhatsApp } from "../comun/BotonWhatsApp";
import { MENSAJES } from "../comun/whatsapp";
import { ESTADOS, estadoDe } from "../comun/estados";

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

  useEffect(() => {
    // La administradora usa el local del selector del encabezado. Si todavía no ha elegido uno,
    // se usa la primera sucursal (id 1), que es la que el selector muestra por defecto.
    const idLocal = usuario?.rol === "ADMIN" ? (localStorage.getItem("sucursal") || "1") : "";
    cargarDatos(fechaUrl, idLocal);

    const alCambiarLocal = (evento) => cargarDatos(fechaUrl, evento.detail.id);
    window.addEventListener("gestantonia:sucursal-cambiada", alCambiarLocal);

    return () => window.removeEventListener("gestantonia:sucursal-cambiada", alCambiarLocal);
  }, [fechaUrl, usuario]);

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

  if (cargando && !agenda) return <Sidebar><div className="p-6 text-gray-500">Cargando agenda...</div></Sidebar>;
  if (error) return <Sidebar><div className="p-6 text-red-700 bg-red-50 rounded-xl m-6">{error}</div></Sidebar>;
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
      <div className="p-6 max-w-7xl mx-auto text-[#1f1218]">

        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 mb-6">
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-1">Agenda del día</h2>
          <h1 className="text-3xl font-bold text-[#b5368f] mb-6">{agenda.local.nombre}</h1>

          <div className="flex flex-wrap items-end gap-4">
            <div className="w-full max-w-xs">
              <label htmlFor="fecha-agenda" className="block text-sm font-medium text-gray-700 mb-1">Fecha</label>
              <input
                id="fecha-agenda"
                type="date"
                value={fechaUrl}
                onChange={manejarCambioFecha}
                className="w-full min-h-[44px] rounded-lg border-gray-300 border px-3 focus:border-[#b5368f] focus:ring-[#b5368f]"
              />
            </div>
            {agenda.especialistas.length > 1 && (
              <div className="w-full max-w-xs">
                <label htmlFor="filtro-especialista" className="block text-sm font-medium text-gray-700 mb-1">Especialista</label>
                <select
                  id="filtro-especialista"
                  value={filtro}
                  onChange={(e) => setFiltro(e.target.value)}
                  className="w-full min-h-[44px] rounded-lg border-gray-300 border bg-white px-3 focus:border-[#b5368f] focus:ring-[#b5368f]"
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
            <span className="text-gray-500">Estados:</span>
            {ESTADOS.map((e) => (
              <span key={e.valor} className={`rounded-full px-2 py-1 font-semibold ${e.chip}`}>{e.nombre}</span>
            ))}
            <span className="rounded-full border border-amber-300 bg-amber-50 px-2 py-1 font-semibold text-amber-800">Desayuno</span>
            <span className="rounded-full border border-gray-300 bg-gray-100 px-2 py-1 font-semibold text-gray-500">Fuera de horario</span>
            <span className="rounded-full border border-rose-400 bg-rose-50 px-2 py-1 font-semibold text-rose-800">Ausente</span>
            <span className="text-gray-500">· Clic derecho sobre una reserva para cambiar su estado.</span>
          </div>
        </div>

        {agenda.especialistas.length === 0 ? (
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-8 text-center">
            <p className="text-gray-500 mb-4">Este local todavía no tiene especialistas activas.</p>
            <Link to={`/agenda/clientes`} className="inline-flex min-h-[44px] items-center justify-center rounded-lg bg-[#b5368f] px-6 text-white hover:bg-[#9c2d7b]">
              Nueva reserva
            </Link>
          </div>
        ) : (
          <>
          {cantidad > VISIBLES && (
            <p className="mb-2 text-sm text-gray-500">
              {cantidad} especialistas · desliza la tabla hacia el lado para ver a todas →
            </p>
          )}
          {/* La tabla se desliza hacia el lado y hacia abajo; la columna Hora y los nombres quedan fijos */}
          <div className="bg-white rounded-xl shadow-sm border border-gray-200 overflow-auto max-h-[75vh]">
            <table className="table-fixed text-center border-separate border-spacing-0" style={estiloTabla}>
              <thead>
                <tr>
                  <th
                    style={{ width: ANCHO_HORA }}
                    className="sticky left-0 top-0 z-30 bg-[#faf9f7] py-3 px-2 border-r border-b border-gray-200 font-semibold text-gray-600"
                  >
                    Hora
                  </th>
                  {columnas.map(({ esp, indice }) => (
                    <th
                      key={esp.id}
                      title={esp.nombre}
                      className="sticky top-0 z-20 bg-[#faf9f7] py-3 px-3 font-semibold text-gray-600 border-r border-b border-gray-200 last:border-r-0 truncate"
                    >
                      {esp.nombre} {!esp.activa && <span className="text-xs text-red-500 font-normal">(inactiva)</span>}
                      {esp.horario && (
                        <span className="mt-1 flex items-center justify-center gap-1 text-xs font-normal text-gray-500" title={esp.horario}>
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
                    <td className="sticky left-0 z-10 bg-white py-4 px-2 border-r border-b border-gray-200 font-medium text-gray-500 align-top">
                      {bloque.hora}
                    </td>

                    {columnas.map(({ indice }) => bloque.celdas[indice]).map((celda, indexCelda) => {
                      if (celda.estado === "BLOQUEADO") {
                        const tipo = celda.bloqueo.tipo;
                        return (
                          <td key={indexCelda} className="border-r border-b border-gray-200 last:border-r-0 p-2 align-top">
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
                          <td key={indexCelda} className="border-r border-b border-gray-200 last:border-r-0 p-2 align-top">
                            <div className="h-full bg-green-50 border-l-4 border-green-600 p-3 rounded text-left flex flex-col justify-between">
                              <p className="font-bold text-green-700 text-sm mb-2">Libre</p>
                              <Link
                                to={`/agenda/clientes?especialista=${celda.especialista}&inicio=${bloque.inicio.slice(0,16)}`}
                                className="inline-flex min-h-[32px] items-center justify-center rounded border border-green-600 text-green-700 text-xs font-medium hover:bg-green-100 transition-colors"
                              >
                                Agendar
                              </Link>
                            </div>
                          </td>
                        );
                      }
                      const est = estadoDe(celda.reserva.estado);
                      return (
                        <td key={indexCelda} className="border-r border-b border-gray-200 last:border-r-0 p-2 align-top">
                          <div
                            onContextMenu={(e) => abrirMenu(e, celda.reserva)}
                            title="Clic derecho para cambiar el estado"
                            className={`h-full border-l-4 p-3 rounded text-left ${est.bloque}`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="min-w-0">
                                <p className={`font-bold text-sm mb-1 ${est.texto}`}>{est.nombre}</p>
                                <Link to={`/agenda/reservas/${celda.reserva.id}`} className="text-xs text-gray-700 hover:text-[#b5368f] hover:underline block">
                                  {celda.reserva.cliente_observacion && (
                                    <TriangleAlert size={14} className="mr-1 inline text-amber-600" aria-label="Tiene observación" />
                                  )}
                                  {celda.reserva.cliente_nombre} · {celda.reserva.servicio_nombre}
                                </Link>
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
                      <Link to={`/agenda/reservas/${r.id}`}
                        className="inline-flex min-h-[36px] items-center rounded-lg border border-rose-400 bg-white px-3 text-sm font-medium text-rose-800 hover:bg-rose-100">
                        Reprogramar o suspender
                      </Link>
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {/* Reservas del día que no ocupan horario: su espacio quedó libre, pero se pueden revisar */}
        {agenda.sin_horario?.length > 0 && (
          <div className="mt-6 bg-white rounded-xl shadow-sm border border-gray-200 p-6">
            <h2 className="text-lg font-semibold mb-1">Reservas que liberaron su horario</h2>
            <p className="text-sm text-gray-500 mb-4">Suspendidas, de clientas que no llegaron o en lista de espera.</p>
            <ul className="divide-y divide-gray-100">
              {agenda.sin_horario.map((r) => {
                const est = estadoDe(r.estado);
                return (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 py-2">
                    <span className="w-14 font-medium text-gray-600">{r.inicio.slice(11, 16)}</span>
                    <span className={`rounded-full px-2 py-1 text-xs font-semibold ${est.chip}`}>{est.nombre}</span>
                    <Link to={`/agenda/reservas/${r.id}`} className="text-[#b5368f] hover:underline">
                      {r.cliente_nombre}
                    </Link>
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
          className="fixed z-50 w-[220px] rounded-lg border border-gray-200 bg-white py-1 shadow-xl"
        >
          <p className="truncate px-3 py-2 text-xs font-semibold text-gray-500">{menu.reserva.cliente_nombre}</p>
          {ESTADOS.map((e) => (
            <button
              key={e.valor}
              type="button"
              role="menuitem"
              disabled={guardando}
              onClick={() => elegirEstado(e.valor)}
              className={`flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-gray-50 ${e.valor === menu.reserva.estado ? "font-bold" : ""}`}
            >
              <span className={`h-3 w-3 rounded-full border-2 ${e.bloque}`} aria-hidden="true" />
              {e.nombre}
              {e.valor === menu.reserva.estado && <span className="ml-auto text-xs text-gray-400">actual</span>}
            </button>
          ))}
          <Link
            to={`/agenda/reservas/${menu.reserva.id}`}
            className="block border-t border-gray-100 px-3 py-2 text-sm text-[#b5368f] hover:bg-gray-50"
          >
            Ver detalle e histórico
          </Link>
        </div>
      )}

      {/* Confirmar la falta de una especialista */}
      {falta && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true">
          <form onSubmit={guardarFalta} className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl">
            <h2 className="mb-1 text-xl font-bold">Marcar falta</h2>
            <p className="mb-3 text-gray-600">
              {falta.esp.nombre} no viene el {fechaUrl.split("-").reverse().join("/")}. Su día completo quedará bloqueado.
              {falta.reservas > 0 && (
                <> Tiene <b>{falta.reservas} {falta.reservas === 1 ? "reserva" : "reservas"}</b>: seguirán en la agenda para avisar a cada clienta.</>
              )}
            </p>
            <label htmlFor="motivo-falta" className="mb-1 block font-semibold">Motivo (opcional)</label>
            <input
              id="motivo-falta"
              maxLength={200}
              autoFocus
              value={motivoFalta}
              onChange={(e) => setMotivoFalta(e.target.value)}
              placeholder="Ej.: licencia médica"
              className="mb-4 min-h-[44px] w-full rounded-lg border border-gray-300 px-3 focus:border-[#b5368f] focus:outline-none"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setFalta(null)}
                className="min-h-[44px] cursor-pointer rounded-lg border border-gray-300 px-4 hover:bg-gray-50">
                Cancelar
              </button>
              <button type="submit" disabled={guardando}
                className="min-h-[44px] cursor-pointer rounded-lg bg-rose-700 px-4 font-semibold text-white hover:bg-rose-800 disabled:opacity-60">
                {guardando ? "Guardando…" : "Marcar falta"}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Motivo obligatorio para suspender */}
      {suspender && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" role="dialog" aria-modal="true">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (!motivo.trim()) {
                toast.error("Indica el motivo de la suspensión.");
                return;
              }
              aplicarEstado(suspender, "CANCELADA", motivo.trim());
            }}
            className="w-full max-w-md rounded-xl bg-white p-6 shadow-xl"
          >
            <h2 className="mb-1 text-xl font-bold">Suspender reserva</h2>
            <p className="mb-3 text-gray-600">
              {suspender.cliente_nombre} · {suspender.servicio_nombre} · {suspender.inicio.slice(11, 16)}. El horario quedará libre.
            </p>
            <label htmlFor="motivo-suspension" className="mb-1 block font-semibold">Motivo (obligatorio)</label>
            <textarea
              id="motivo-suspension"
              rows={3}
              maxLength={200}
              autoFocus
              value={motivo}
              onChange={(e) => setMotivo(e.target.value)}
              placeholder="Ej.: la clienta avisó que no puede asistir"
              className="mb-4 w-full rounded-lg border border-gray-300 px-3 py-2 focus:border-[#b5368f] focus:outline-none"
            />
            <div className="flex flex-wrap gap-3">
              <button type="submit" disabled={guardando} className="min-h-[44px] rounded-lg bg-red-700 px-5 font-semibold text-white hover:bg-red-800 disabled:opacity-60">
                {guardando ? "Suspendiendo…" : "Suspender"}
              </button>
              <button type="button" onClick={() => setSuspender(null)} className="min-h-[44px] rounded-lg border border-[#b5368f] px-4 text-[#b5368f] hover:bg-[#f7e3f1]">
                Volver
              </button>
            </div>
          </form>
        </div>
      )}
    </Sidebar>
  );
}
