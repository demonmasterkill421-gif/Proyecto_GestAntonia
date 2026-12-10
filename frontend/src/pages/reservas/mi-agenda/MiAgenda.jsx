import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CalendarDays, ChevronLeft, ChevronRight, Clock, Coffee, Info, TriangleAlert, UserX } from "lucide-react";
import { obtenerMiAgenda } from "../../../api/reservas.api";
import { useTitulo } from "../../../hooks/useTitulo";
import { Sidebar } from "../../../components/Sidebar";
import { estadoDe } from "../comun/estados";

// Mi agenda (Edson): la especialista ve su propio día. Solo lectura: para agendar, confirmar o
// cambiar una reserva está recepción. La API junta los bloques de 30 min en tramos seguidos
// (una reserva de 2 h es un solo tramo), así se lee bien también en el celular.

const ESTILO_BLOQUEO = {
  AUSENTE: "bg-rose-50 border-rose-400 text-rose-800",
  DESAYUNO: "bg-amber-50 border-amber-300 text-amber-800",
  FUERA_HORARIO: "bg-gray-100 border-gray-300 text-gray-500",
  EN_COLACION: "bg-orange-50 border-orange-400 text-orange-800",
  SE_RETIRO: "bg-gray-100 border-gray-400 text-gray-600",
};
const ESTILO_ASISTENCIA = {
  EN_JORNADA: "bg-green-100 text-green-800",
  EN_COLACION: "bg-orange-100 text-orange-800",
  SE_RETIRO: "bg-gray-200 text-gray-700",
  SIN_ENTRADA: "bg-slate-100 text-slate-600",
};

// Fechas en hora de Chile (AAAA-MM-DD). Se usa el mediodía para que el cambio de hora no mueva el día.
const hoyChile = () => new Date().toLocaleDateString("en-CA", { timeZone: "America/Santiago" });
function sumarDias(fecha, dias) {
  const d = new Date(`${fecha}T12:00:00`);
  d.setDate(d.getDate() + dias);
  return d.toLocaleDateString("en-CA");
}
const fechaLarga = (fecha) =>
  new Date(`${fecha}T12:00:00`).toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" });
const mayuscula = (texto) => texto.charAt(0).toUpperCase() + texto.slice(1);

function textoDuracion(minutos) {
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  if (!h) return `${m} min`;
  return m ? `${h} h ${m} min` : `${h} h`;
}

export function MiAgenda() {
  useTitulo("Mi agenda");
  const [searchParams, setSearchParams] = useSearchParams();
  const hoy = hoyChile();
  const manana = sumarDias(hoy, 1);
  const fecha = searchParams.get("fecha") || hoy;

  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let vigente = true; // si cambia la fecha antes de que llegue la respuesta, se ignora la anterior
    setCargando(true);
    setError(null);
    obtenerMiAgenda(fecha)
      .then((r) => vigente && setDatos(r.data))
      .catch(() => vigente && setError("No se pudo cargar tu agenda. Intenta de nuevo."))
      .finally(() => vigente && setCargando(false));
    return () => { vigente = false; };
  }, [fecha]);

  const irA = (nueva) => setSearchParams(nueva === hoy ? {} : { fecha: nueva });

  // "Hoy" / "Mañana" / "el martes 1 de diciembre"
  const cuando = fecha === hoy ? "Hoy" : fecha === manana ? "Mañana" : `El ${fechaLarga(fecha)}`;
  const resumen = datos?.resumen;

  const botonDia = (destino, texto) => (
    <button
      type="button"
      onClick={() => irA(destino)}
      className={`min-h-11 cursor-pointer rounded-full px-4 text-sm font-semibold transition ${
        fecha === destino ? "bg-[#b5368f] text-white" : "bg-white text-[#b5368f] border border-[#e6b8d4] hover:bg-[#fbeef6]"
      }`}
    >
      {texto}
    </button>
  );

  return (
    <Sidebar fondo="bg-[#f1cfe4]">
      <div className="mx-auto max-w-3xl p-4 text-[#1f1218] sm:p-6">
        {/* Encabezado: quién es, su horario y su asistencia de hoy */}
        <div className="mb-5 rounded-3xl bg-white p-5 shadow-sm sm:p-6">
          <p className="text-sm font-semibold uppercase tracking-wider text-gray-500">Mi agenda</p>
          <h1 className="text-3xl font-bold text-[#b5368f]">{datos?.especialista.nombre ?? "…"}</h1>
          {datos && (
            <div className="mt-2 flex flex-wrap items-center gap-2 text-sm text-gray-600">
              {datos.especialista.local && <span>{datos.especialista.local}</span>}
              <span className="inline-flex items-center gap-1">
                <Clock size={14} aria-hidden="true" />
                {datos.horario ?? "Sin horario definido"}
              </span>
              {datos.asistencia && !datos.ausencia && (
                <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${ESTILO_ASISTENCIA[datos.asistencia.tipo]}`}>
                  {datos.asistencia.texto}
                </span>
              )}
            </div>
          )}

          {/* Elegir el día */}
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => irA(sumarDias(fecha, -1))} aria-label="Día anterior"
              className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[#e6b8d4] bg-white text-[#b5368f] hover:bg-[#fbeef6]">
              <ChevronLeft size={20} />
            </button>
            {botonDia(hoy, "Hoy")}
            {botonDia(manana, "Mañana")}
            <button type="button" onClick={() => irA(sumarDias(fecha, 1))} aria-label="Día siguiente"
              className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-full border border-[#e6b8d4] bg-white text-[#b5368f] hover:bg-[#fbeef6]">
              <ChevronRight size={20} />
            </button>
            <label htmlFor="fecha-mi-agenda" className="sr-only">Fecha</label>
            <input id="fecha-mi-agenda" type="date" value={fecha} onChange={(e) => e.target.value && irA(e.target.value)}
              className="min-h-11 rounded-full border border-[#e6b8d4] bg-white px-4 text-sm" />
          </div>
        </div>

        {error && <div className="mb-5 rounded-2xl bg-red-50 p-4 text-red-700">{error}</div>}

        {cargando && !datos ? (
          <p className="p-4 text-gray-600">Cargando tu agenda…</p>
        ) : datos && (
          <div className={cargando ? "opacity-60 transition" : "transition"}>
            {/* Resumen: lo primero que necesita saber ("mañana tengo el día lleno") */}
            <div className="mb-5 flex items-start gap-4 rounded-3xl bg-gradient-to-r from-[#b5368f] to-[#d4629f] p-5 text-white shadow-sm">
              <CalendarDays className="mt-1 h-8 w-8 shrink-0" aria-hidden="true" />
              <div>
                <p className="text-sm opacity-90">{mayuscula(fechaLarga(fecha))}</p>
                {datos.ausencia ? (
                  <p className="text-xl font-bold">
                    {cuando} tienes registrada una falta{datos.ausencia.motivo ? ` (${datos.ausencia.motivo})` : ""}
                  </p>
                ) : resumen.reservas ? (
                  <p className="text-xl font-bold">
                    {cuando} tienes {resumen.reservas} {resumen.reservas === 1 ? "reserva" : "reservas"}, de {resumen.desde} a {resumen.hasta}
                  </p>
                ) : (
                  <p className="text-xl font-bold">{cuando} no tienes reservas</p>
                )}
                {datos.ausencia ? (
                  <p className="text-sm opacity-90">Recepción se encarga de avisar a tus clientas de ese día.</p>
                ) : resumen.reservas > 0 && (
                  <p className="text-sm opacity-90">{textoDuracion(resumen.minutos)} de atención</p>
                )}
              </div>
            </div>

            {/* El día en tramos */}
            <ol className="space-y-2">
              {datos.tramos.map((t) => {
                const clave = `${t.inicio}-${t.tipo}`;
                const horas = (
                  <div className="w-24 shrink-0 pt-3 text-sm font-semibold text-gray-700 sm:w-28">
                    {t.inicio}<span className="font-normal text-gray-500"> a {t.fin}</span>
                  </div>
                );

                if (t.tipo === "RESERVA") {
                  const r = t.reserva;
                  const estado = estadoDe(r.estado);
                  return (
                    <li key={clave} className="flex gap-3">
                      {horas}
                      <div className={`flex-1 rounded-2xl border-l-4 p-4 shadow-sm ${estado.bloque}`}>
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <p className="text-lg font-bold">{r.cliente_nombre}</p>
                          <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${estado.chip}`}>{estado.nombre}</span>
                        </div>
                        <p className={`text-sm ${estado.texto}`}>{r.servicio_nombre} · {textoDuracion(r.duracion_total)}</p>
                        {r.cliente_observacion && (
                          <p className="mt-2 flex items-start gap-1.5 rounded-lg bg-amber-100/70 p-2 text-sm text-amber-900">
                            <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
                            {r.cliente_observacion}
                          </p>
                        )}
                      </div>
                    </li>
                  );
                }

                if (t.tipo === "LIBRE") {
                  return (
                    <li key={clave} className="flex gap-3">
                      {horas}
                      <div className="flex-1 rounded-2xl border border-dashed border-[#e6b8d4] bg-white/60 p-3 text-gray-500">Libre</div>
                    </li>
                  );
                }

                return (
                  <li key={clave} className="flex gap-3">
                    {horas}
                    <div className={`flex flex-1 items-center gap-2 rounded-2xl border p-3 font-semibold ${ESTILO_BLOQUEO[t.tipo] ?? ESTILO_BLOQUEO.FUERA_HORARIO}`}>
                      {t.tipo === "DESAYUNO" && <Coffee size={16} aria-hidden="true" />}
                      {t.tipo === "AUSENTE" && <UserX size={16} aria-hidden="true" />}
                      {t.texto}
                    </div>
                  </li>
                );
              })}
            </ol>

            {/* Reservas que liberaron su horario ese día */}
            {datos.sin_horario.length > 0 && (
              <div className="mt-6 rounded-3xl bg-white p-5 shadow-sm">
                <h2 className="mb-3 font-bold">Reservas que liberaron su horario</h2>
                <ul className="space-y-2">
                  {datos.sin_horario.map((r) => (
                    <li key={`${r.hora}-${r.cliente_nombre}`} className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="w-12 font-semibold">{r.hora}</span>
                      <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${estadoDe(r.estado).chip}`}>{r.estado_nombre}</span>
                      <span>{r.cliente_nombre}</span>
                      <span className="text-gray-500">· {r.servicio_nombre}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <p className="mt-6 flex items-start gap-2 text-sm text-gray-600">
              <Info size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
              Aquí solo ves tu agenda. Para agendar, confirmar o cambiar una reserva, avisa en recepción.
            </p>
          </div>
        )}
      </div>
    </Sidebar>
  );
}
