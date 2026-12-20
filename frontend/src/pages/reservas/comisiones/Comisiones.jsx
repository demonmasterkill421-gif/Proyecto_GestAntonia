// P-07 · Comisiones (RF-15 · HU-06 · Edson). Solo la administradora.
// Los montos vienen de /api/reservas/comisiones/, que usa el % guardado en cada venta confirmada:
// son exactamente los mismos que muestra Reportes.
import { Fragment, useEffect, useState } from "react";
import { BadgeDollarSign, ChevronDown, ChevronUp, Download, Search, TriangleAlert } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { guardarSucursalId, leerSucursalId, useSucursalId, useSucursales } from "../../../hooks/useSucursal";
import { descargarComisiones, obtenerComisiones } from "../../../api/reservas.api";
import { mensajeGeneral } from "../especialistas/utilidades";
import {
  BOTON_DESTACADO, BOTON_SECUNDARIO, CAMPO, ENCABEZADO_TABLA, ETIQUETA, MENSAJE_ERROR, PILDORA, PILDORA_ACTIVA,
  PILDORA_INACTIVA, SECCION, SUBTITULO_PAGINA, TITULO_PAGINA,
} from "../comun/estilos";

// Para buscar sin importar mayúsculas ni tildes ("rocio" encuentra "Rocío"), igual que en Especialistas
const normalizar = (texto) => String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const clp = (n) => `$${Number(n ?? 0).toLocaleString("es-CL")}`;
const fechaCorta = (iso) =>
  new Date(iso).toLocaleString("es-CL", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });

// "2026-12" -> primer y último día de ese mes
function rangoDelMes(mes) {
  const [a, m] = mes.split("-").map(Number);
  const ultimo = new Date(a, m, 0).getDate();
  return { desde: `${mes}-01`, hasta: `${mes}-${String(ultimo).padStart(2, "0")}` };
}
const mesActual = () => {
  const hoy = new Date();
  return `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, "0")}`;
};

// El error de una descarga llega como blob: se lee el texto para mostrar el "detail" de la API
async function mensajeDeDescarga(err) {
  try {
    const texto = await err?.response?.data?.text?.();
    return JSON.parse(texto).detail || "No se pudo descargar el Excel.";
  } catch {
    return mensajeGeneral(err);
  }
}

export function Comisiones() {
  useTitulo("Comisiones");
  const sucursales = useSucursales();

  const [modo, setModo] = useState("mes");                 // "mes" o "rango"
  const [mes, setMes] = useState(mesActual);
  const [rango, setRango] = useState(() => rangoDelMes(mesActual()));
  // Valor inicial: el local elegido en el encabezado. "" = las tres sucursales.
  const [local, setLocal] = useState(() => String(leerSucursalId() ?? ""));
  // Si cambian el local en el encabezado, la pantalla pasa a ese local (antes solo se leía al entrar)
  const sucursalEncabezado = useSucursalId();
  const [encabezadoPrevio, setEncabezadoPrevio] = useState(sucursalEncabezado);
  if (sucursalEncabezado !== encabezadoPrevio) {
    setEncabezadoPrevio(sucursalEncabezado);
    if (sucursalEncabezado) setLocal(String(sucursalEncabezado));
  }
  // Elegir un local aquí también cambia el del encabezado ("" = todas las sucursales no lo toca)
  const cambiarLocal = (valor) => {
    setLocal(valor);
    if (valor) guardarSucursalId(Number(valor));
  };

  const [datos, setDatos] = useState(null);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [abiertas, setAbiertas] = useState(() => new Set());   // especialistas con el detalle desplegado
  const [descargando, setDescargando] = useState(false);
  const [busqueda, setBusqueda] = useState("");          // filtra la tabla por nombre, sin pedir nada al servidor

  const periodo = modo === "mes" ? rangoDelMes(mes) : rango;
  const filtros = { desde: periodo.desde, hasta: periodo.hasta, local: local || undefined };
  const clave = `${filtros.desde}|${filtros.hasta}|${local}`;

  useEffect(() => {
    if (!filtros.desde || !filtros.hasta) return undefined;
    let vigente = true;                                     // ignora respuestas viejas si se cambia el filtro rápido
    setCargando(true);
    obtenerComisiones(filtros)
      .then(({ data }) => vigente && (setDatos(data), setError(""), setAbiertas(new Set())))
      .catch((e) => vigente && (setDatos(null), setError(mensajeGeneral(e))))
      .finally(() => vigente && setCargando(false));
    return () => { vigente = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave]);

  const alternar = (id) => setAbiertas((previas) => {
    const nuevas = new Set(previas);
    if (nuevas.has(id)) nuevas.delete(id); else nuevas.add(id);
    return nuevas;
  });

  const descargar = async () => {
    setDescargando(true);
    setError("");
    try {
      const archivo = await descargarComisiones(filtros);
      const url = URL.createObjectURL(archivo);
      const enlace = document.createElement("a");
      enlace.href = url;
      enlace.download = `Comisiones_${filtros.desde}_al_${filtros.hasta}.xlsx`;
      enlace.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(await mensajeDeDescarga(e));
    } finally {
      setDescargando(false);
    }
  };

  const especialistas = datos?.especialistas ?? [];
  const texto = normalizar(busqueda.trim());
  const visibles = texto ? especialistas.filter((e) => normalizar(e.nombre).includes(texto)) : especialistas;
  const nombreLocal = local ? sucursales.find((s) => String(s.id) === local)?.nombre ?? "" : "Todas las sucursales";

  return (
    <Sidebar>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className={TITULO_PAGINA}>Comisiones</h1>
          <p className={SUBTITULO_PAGINA}>Lo que gana cada especialista por los servicios de las ventas confirmadas.</p>
        </div>
        <button type="button" onClick={descargar} disabled={descargando || especialistas.length === 0}
                className={`${BOTON_DESTACADO} cursor-pointer disabled:cursor-not-allowed disabled:opacity-50`}>
          <Download size={20} aria-hidden="true" /> {descargando ? "Descargando…" : "Descargar Excel"}
        </button>
      </div>

      <section className={SECCION}>
        <div className="mb-4 flex items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#b5368f] text-white shadow-md shadow-[#b5368f]/30">
            <BadgeDollarSign size={22} aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-xl font-bold text-[#1f1218] sm:text-2xl">Comisiones del período</h2>
            <p className="text-base font-medium text-[#9c2d7b]">
              {nombreLocal} · {periodo.desde?.split("-").reverse().join("-")} al {periodo.hasta?.split("-").reverse().join("-")}
            </p>
          </div>
        </div>

        {/* Filtros: período (mes o rango) y sucursal */}
        <div role="radiogroup" aria-label="Tipo de período" className="mb-4 flex flex-wrap gap-2">
          {[{ valor: "mes", texto: "Por mes" }, { valor: "rango", texto: "Rango de fechas" }].map((m) => (
            <button key={m.valor} type="button" role="radio" aria-checked={modo === m.valor}
                    onClick={() => setModo(m.valor)}
                    className={`${PILDORA} ${modo === m.valor ? PILDORA_ACTIVA : PILDORA_INACTIVA}`}>
              {m.texto}
            </button>
          ))}
        </div>
        <div className="mb-5 grid gap-4 md:grid-cols-3">
          {modo === "mes" ? (
            <div>
              <label htmlFor="filtro-mes" className={ETIQUETA}>Mes</label>
              <input id="filtro-mes" type="month" value={mes} max={mesActual()}
                     onChange={(e) => e.target.value && setMes(e.target.value)} className={CAMPO} />
            </div>
          ) : (
            <>
              <div>
                <label htmlFor="filtro-desde" className={ETIQUETA}>Desde</label>
                <input id="filtro-desde" type="date" value={rango.desde} max={rango.hasta}
                       onChange={(e) => e.target.value && setRango((r) => ({ ...r, desde: e.target.value }))} className={CAMPO} />
              </div>
              <div>
                <label htmlFor="filtro-hasta" className={ETIQUETA}>Hasta</label>
                <input id="filtro-hasta" type="date" value={rango.hasta} min={rango.desde}
                       onChange={(e) => e.target.value && setRango((r) => ({ ...r, hasta: e.target.value }))} className={CAMPO} />
              </div>
            </>
          )}
          <div>
            <label htmlFor="filtro-local" className={ETIQUETA}>Sucursal</label>
            <select id="filtro-local" value={local} onChange={(e) => cambiarLocal(e.target.value)} className={CAMPO}>
              <option value="">Todas las sucursales</option>
              {sucursales.map((s) => (
                <option key={s.id} value={s.id}>{s.nombre}</option>
              ))}
            </select>
          </div>
        </div>

        {error && <p role="alert" className={`mb-4 ${MENSAJE_ERROR}`}>{error}</p>}

        {cargando ? (
          <p className="text-base font-medium text-[#9c2d7b]">Cargando comisiones…</p>
        ) : !datos ? null : especialistas.length === 0 ? (
          <p className="rounded-2xl border border-[#e6b8d4] bg-white p-5 text-base text-[#9c2d7b]">
            No hay ventas confirmadas con especialista en este período{local ? " para esta sucursal" : ""}.
            Prueba con otro mes o con todas las sucursales.
          </p>
        ) : (
          <>
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <div className="w-full md:max-w-sm">
              <label htmlFor="buscar-comision" className={ETIQUETA}>Buscar especialista</label>
              <div className="relative">
                <Search size={18} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#9c2d7b]" />
                <input id="buscar-comision" type="search" value={busqueda} onChange={(ev) => setBusqueda(ev.target.value)}
                       placeholder="Nombre o apellido" className={`${CAMPO} pl-10`} />
              </div>
            </div>
            {texto && (
              <p className="text-base font-medium text-[#9c2d7b]" aria-live="polite">
                Mostrando {visibles.length} de {especialistas.length} especialistas
              </p>
            )}
          </div>
          {visibles.length === 0 ? (
            <p className="rounded-2xl border border-[#e6b8d4] bg-white p-5 text-base text-[#9c2d7b]">
              Ninguna especialista coincide con «{busqueda.trim()}» en este período.
            </p>
          ) : (
          <div className="overflow-x-auto rounded-2xl border border-[#e6b8d4] bg-white shadow-sm shadow-[#b5368f]/10">
            <table className="w-full text-left">
              <thead className={ENCABEZADO_TABLA}>
                <tr>
                  <th className="px-4 py-3 font-semibold">Especialista</th>
                  <th className="hidden px-4 py-3 font-semibold md:table-cell">Local</th>
                  <th className="hidden px-4 py-3 text-right font-semibold md:table-cell">Servicios</th>
                  <th className="hidden px-4 py-3 text-right font-semibold md:table-cell">Total vendido</th>
                  <th className="px-4 py-3 text-right font-semibold">Comisión</th>
                  <th className="px-4 py-3 text-right font-semibold">Detalle</th>
                </tr>
              </thead>
              <tbody>
                {visibles.map((e) => {
                  const abierta = abiertas.has(e.id);
                  return (
                    <Fragment key={e.id}>
                      <tr className="border-t border-[#f0cfe3] align-top">
                        <td className="px-4 py-3">
                          <p className="font-semibold text-[#1f1218]">{e.nombre}</p>
                          {!e.activa && <p className="text-sm text-gray-500">Inactiva</p>}
                          {e.lineasBase > 0 && (
                            <p className="mt-1 inline-flex items-center gap-1 text-sm text-amber-700">
                              <TriangleAlert size={14} aria-hidden="true" /> {e.lineasBase} con comisión base
                            </p>
                          )}
                        </td>
                        <td className="hidden px-4 py-3 md:table-cell">{e.local}</td>
                        <td className="hidden px-4 py-3 text-right md:table-cell">{e.servicios}</td>
                        <td className="hidden px-4 py-3 text-right md:table-cell">{clp(e.ventas)}</td>
                        <td className="px-4 py-3 text-right font-bold text-[#a8238f]">{clp(e.comision)}</td>
                        <td className="px-4 py-3 text-right">
                          <button type="button" onClick={() => alternar(e.id)} aria-expanded={abierta}
                                  aria-controls={`detalle-${e.id}`} className={`${BOTON_SECUNDARIO} h-9 px-3 text-sm`}>
                            {abierta ? <ChevronUp size={16} aria-hidden="true" /> : <ChevronDown size={16} aria-hidden="true" />}
                            <span className="hidden sm:inline">{abierta ? "Ocultar" : "Ver"}</span>
                          </button>
                        </td>
                      </tr>
                      {abierta && (
                        <tr id={`detalle-${e.id}`} className="bg-[#fbeef6]">
                          <td colSpan={6} className="px-4 py-4">
                            <DetalleEspecialista especialista={e} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
              <tfoot>
                <tr className="border-t-2 border-[#e6b8d4] bg-[#f7e3f1] font-bold text-[#1f1218]">
                  <td className="px-4 py-3">
                    Total general
                    {texto && <span className="block text-sm font-medium text-[#9c2d7b]">de todo el período, no solo la búsqueda</span>}
                  </td>
                  <td className="hidden px-4 py-3 md:table-cell" />
                  <td className="hidden px-4 py-3 text-right md:table-cell">{datos.total.servicios}</td>
                  <td className="hidden px-4 py-3 text-right md:table-cell">{clp(datos.total.ventas)}</td>
                  <td className="px-4 py-3 text-right text-[#a8238f]">{clp(datos.total.comision)}</td>
                  <td className="px-4 py-3" />
                </tr>
              </tfoot>
            </table>
          </div>
          )}
          </>
        )}
      </section>
    </Sidebar>
  );
}

// Líneas de venta de una especialista: monto base, % aplicado y comisión
function DetalleEspecialista({ especialista }) {
  return (
    <div>
      {especialista.lineasBase > 0 && (
        <p className="mb-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
          <TriangleAlert size={16} className="mt-0.5 shrink-0" aria-hidden="true" />
          {especialista.lineasBase === 1 ? "Una línea usó" : `${especialista.lineasBase} líneas usaron`} la comisión base
          de la especialista porque el servicio no tenía un % asignado en Especialistas.
        </p>
      )}
      <p className="mb-2 text-sm font-medium text-[#9c2d7b]">
        {especialista.detalle.length} {especialista.detalle.length === 1 ? "línea" : "líneas"} en el período
      </p>
      {/* Alto máximo con su propia barra: una especialista con muchas líneas no empuja al resto de la tabla */}
      <ul className="max-h-96 space-y-2 overflow-y-auto pr-1" tabIndex={0}
          aria-label={`Detalle de comisiones de ${especialista.nombre}`}>
        {especialista.detalle.map((d, i) => (
          <li key={`${d.folio}-${i}`}
              className="grid gap-1 rounded-xl border border-[#e6b8d4] bg-white px-3 py-2 text-sm sm:grid-cols-[1.4fr_1fr_auto_auto_auto] sm:items-center sm:gap-4">
            <span className="font-semibold text-[#1f1218]">
              {d.servicio}{d.cantidad > 1 ? ` ×${d.cantidad}` : ""}
            </span>
            <span className="text-gray-600">{fechaCorta(d.fecha)} · Folio {d.folio ?? "—"} · {d.local}</span>
            <span>Base {clp(d.montoBase)}</span>
            <span className={d.comisionBase ? "text-amber-700" : "text-[#9c2d7b]"}>
              {d.porcentajeTexto}{d.comisionBase ? " (base)" : ""}
            </span>
            <span className="font-bold text-[#a8238f] sm:text-right">{clp(d.comision)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
