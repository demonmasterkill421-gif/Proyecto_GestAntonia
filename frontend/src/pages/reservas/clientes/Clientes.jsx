// Pantalla Clientes (recepción y administración · Edson): buscar a una clienta por nombre o teléfono,
// ver sus datos, su observación y su histórico de reservas, y corregir sus datos sin tener que agendar.
// La búsqueda no lista la base completa (ley 19.628): pide 3 letras o 4 dígitos y muestra hasta 15.
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import toast from "react-hot-toast";
import { CalendarPlus, Contact, Phone, Search, TriangleAlert, UserRound } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { useAuth } from "../../../auth/AuthContext";
import { buscarClientes, guardarObservacion, obtenerHistorial } from "../../../api/reservas.api";
import { BotonWhatsApp } from "../comun/BotonWhatsApp";
import { MENSAJES } from "../comun/whatsapp";
import { estadoDe } from "../comun/estados";
import {
  BOTON_PRIMARIO, BOTON_SECUNDARIO, CAMPO, ENCABEZADO_TABLA, ETIQUETA, MENSAJE_ERROR, SECCION, SUBTITULO_PAGINA,
  TITULO_PAGINA,
} from "../comun/estilos";
import { GestionCliente } from "./GestionCliente";

const MIN_LETRAS = 3;
const MIN_DIGITOS = 4;
const fechaHora = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)} ${iso.slice(11, 16)}`;
const esTelefono = (q) => /^[\d+\s\-().]+$/.test(q) && /\d/.test(q);

// ¿Ya se puede buscar? (lo mismo que exige la API, para no pedir por cada letra)
function listoParaBuscar(q) {
  const t = q.trim();
  if (esTelefono(t)) return t.replace(/\D/g, "").length >= MIN_DIGITOS;
  return t.replace(/\s/g, "").length >= MIN_LETRAS;
}

export default function Clientes() {
  useTitulo("Clientes");
  const [params, setParams] = useSearchParams();
  const clienteId = params.get("cliente");

  const elegir = (id) => setParams(id ? { cliente: String(id) } : {});

  return (
    <Sidebar>
      <div className="mb-6">
        <h1 className={TITULO_PAGINA}>Clientes</h1>
        <p className={SUBTITULO_PAGINA}>Busca a una clienta por nombre o teléfono para ver su histórico y corregir sus datos.</p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[minmax(320px,2fr)_3fr]">
        <section className={`${SECCION} self-start`}>
          <BuscadorClientes seleccionada={clienteId} onElegir={elegir} />
        </section>
        <section className={SECCION} aria-live="polite">
          {clienteId ? (
            <FichaCliente key={clienteId} id={clienteId} onEliminada={() => elegir(null)} />
          ) : (
            <div className="flex flex-col items-center gap-3 py-10 text-center text-[#9c2d7b]">
              <span className="flex h-14 w-14 items-center justify-center rounded-full bg-white shadow-sm">
                <UserRound size={28} aria-hidden="true" />
              </span>
              <p className="text-lg font-semibold">Elige una clienta de la lista</p>
              <p className="max-w-sm text-base text-gray-600">Aquí verás sus datos, su observación y sus reservas anteriores.</p>
            </div>
          )}
        </section>
      </div>
    </Sidebar>
  );
}

// Campo de búsqueda con resultados debajo mientras se escribe (exactos primero, luego los parecidos)
function BuscadorClientes({ seleccionada, onElegir }) {
  const [texto, setTexto] = useState("");
  const [resultado, setResultado] = useState(null);     // { total, resultados }
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState("");
  const [activo, setActivo] = useState(-1);             // fila marcada con las flechas del teclado
  const campo = useRef(null);

  useEffect(() => {
    if (!listoParaBuscar(texto)) {
      setResultado(null);
      setError("");
      return undefined;
    }
    let vigente = true;
    setCargando(true);
    // Espera a que deje de escribir (300 ms) para no consultar por cada letra
    const espera = setTimeout(() => {
      buscarClientes(texto.trim())
        .then(({ data }) => vigente && (setResultado(data), setError(""), setActivo(-1)))
        .catch((e) => vigente && (setResultado(null), setError(e.response?.data?.q?.[0] ?? "No se pudo buscar. Intenta de nuevo.")))
        .finally(() => vigente && setCargando(false));
    }, 300);
    return () => { vigente = false; clearTimeout(espera); };
  }, [texto]);

  const lista = resultado?.resultados ?? [];

  const teclas = (e) => {
    if (!lista.length) return;
    if (e.key === "ArrowDown") { e.preventDefault(); setActivo((i) => Math.min(i + 1, lista.length - 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); setActivo((i) => Math.max(i - 1, 0)); }
    if (e.key === "Enter" && activo >= 0) { e.preventDefault(); onElegir(lista[activo].id); }
  };

  const ayuda = texto.trim() && !listoParaBuscar(texto)
    ? (esTelefono(texto.trim()) ? `Escribe al menos ${MIN_DIGITOS} dígitos del teléfono.` : `Escribe al menos ${MIN_LETRAS} letras del nombre.`)
    : "";

  return (
    <div>
      <div className="mb-4 flex items-center gap-3">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#b5368f] text-white shadow-md shadow-[#b5368f]/30">
          <Contact size={22} aria-hidden="true" />
        </span>
        <h2 className="text-xl font-bold text-[#1f1218] sm:text-2xl">Buscar clienta</h2>
      </div>

      <label htmlFor="buscar-clienta" className={ETIQUETA}>Nombre o teléfono</label>
      <div className="relative">
        <Search size={18} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#9c2d7b]" />
        <input
          ref={campo}
          id="buscar-clienta"
          type="search"
          autoFocus
          autoComplete="off"
          maxLength={60}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          onKeyDown={teclas}
          placeholder="Ej.: Valentina o 9 1234"
          role="combobox"
          aria-expanded={lista.length > 0}
          aria-controls="resultados-clientas"
          aria-activedescendant={activo >= 0 ? `clienta-${lista[activo]?.id}` : undefined}
          className={`${CAMPO} pl-10`}
        />
      </div>
      <p className="mt-1 text-sm text-gray-600">{ayuda || "Sin importar tildes ni mayúsculas. También encuentra nombres parecidos."}</p>

      {error && <p role="alert" className={`mt-4 ${MENSAJE_ERROR}`}>{error}</p>}
      {cargando && <p className="mt-4 text-base font-medium text-[#9c2d7b]">Buscando…</p>}

      {!cargando && resultado && (
        lista.length === 0 ? (
          <p className="mt-4 rounded-2xl border border-[#e6b8d4] bg-white p-4 text-base text-[#9c2d7b]">
            No hay clientas que coincidan con «{texto.trim()}». Revisa cómo está escrito o busca por teléfono.
            Para registrar a una clienta nueva, usa <Link to="/agenda" className="font-semibold underline">Agendar</Link> en la agenda.
          </p>
        ) : (
          <>
            <ul id="resultados-clientas" role="listbox" aria-label="Clientas encontradas"
                className="mt-4 max-h-[28rem] space-y-2 overflow-y-auto pr-1">
              {lista.map((c, i) => {
                const elegida = String(c.id) === String(seleccionada);
                return (
                  <li key={c.id} id={`clienta-${c.id}`} role="option" aria-selected={elegida}>
                    <button type="button" onClick={() => onElegir(c.id)}
                            className={`flex w-full cursor-pointer items-center gap-3 rounded-xl border px-3 py-2 text-left transition ${
                              elegida ? "border-[#b5368f] bg-[#b5368f] text-white"
                                : i === activo ? "border-[#b5368f] bg-[#fbeef6]"
                                  : "border-[#e6b8d4] bg-white hover:bg-[#fbeef6]"}`}>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-semibold">{c.nombre}</span>
                        <span className={`flex items-center gap-1 text-sm ${elegida ? "text-white/90" : "text-gray-600"}`}>
                          <Phone size={13} aria-hidden="true" /> {c.telefono}
                        </span>
                      </span>
                      {c.tieneObservacion && (
                        <TriangleAlert size={18} aria-label="Tiene observación"
                                       className={elegida ? "text-white" : "text-amber-600"} />
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
            {resultado.total > lista.length && (
              <p className="mt-2 text-sm text-gray-600">
                Se muestran {lista.length} de {resultado.total} coincidencias: escribe el apellido para acotar.
              </p>
            )}
          </>
        )
      )}
    </div>
  );
}

// Datos, observación e histórico de la clienta elegida
function FichaCliente({ id, onEliminada }) {
  const { usuario } = useAuth();
  const navigate = useNavigate();
  const esAdmin = usuario?.rol === "ADMIN";
  const [datos, setDatos] = useState(null);        // { cliente, resumen, reservas }
  const [error, setError] = useState("");

  useEffect(() => {
    let vigente = true;
    obtenerHistorial(id)
      .then(({ data }) => vigente && setDatos(data))
      .catch((e) => vigente && setError(e.response?.status === 404 ? "No se encontró la clienta." : "No se pudo cargar la clienta."));
    return () => { vigente = false; };
  }, [id]);

  if (error) return <p role="alert" className={MENSAJE_ERROR}>{error}</p>;
  if (!datos) return <p className="text-base font-medium text-[#9c2d7b]">Cargando clienta…</p>;

  const { cliente, resumen, reservas } = datos;
  const actualizar = (c) => setDatos((d) => ({ ...d, cliente: c }));

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-2xl font-bold text-[#1f1218]">{cliente.nombre}</h2>
          <div className="mt-1 flex flex-wrap items-center gap-3 text-base text-gray-700">
            <span className="flex items-center gap-1"><Phone size={16} aria-hidden="true" /> {cliente.telefono}</span>
            <BotonWhatsApp telefono={cliente.telefono} compacto mensaje={MENSAJES.saludo.texto(cliente)} />
          </div>
          <p className="mt-1 text-sm text-gray-600">
            {cliente.consentimiento ? "Autorizó el uso de sus datos (Ley 19.628 / 21.719)." : "Sin autorización registrada para el uso de sus datos."}
          </p>
        </div>
        <button type="button" onClick={() => navigate(`/agenda/nueva?cliente=${cliente.id}`)} className={BOTON_PRIMARIO}>
          <CalendarPlus size={18} aria-hidden="true" /> Agendar hora
        </button>
      </div>

      <Observacion cliente={cliente} onGuardada={actualizar} />

      {/* Corregir nombre y teléfono; la administradora además puede eliminar sus datos (ley 21.719) */}
      <div className="mb-2">
        <GestionCliente key={`${cliente.id}-${cliente.nombre}-${cliente.telefono}`} cliente={cliente}
                        onActualizada={actualizar} onEliminada={onEliminada} />
      </div>

      <h3 className="mb-1 text-xl font-bold text-[#1f1218]">Histórico de reservas</h3>
      <p className="mb-3 text-sm text-gray-600">
        {esAdmin ? "Reservas en todos los locales." : "Reservas de tu local."} De la más reciente a la más antigua.
      </p>
      {reservas.length === 0 ? (
        <p className="rounded-2xl border border-[#e6b8d4] bg-white p-4 text-base text-[#9c2d7b]">Aún no tiene reservas.</p>
      ) : (
        <>
          <div className="mb-3 flex flex-wrap gap-2">
            {resumen.filter((f) => f.total > 0).map((f) => (
              <span key={f.estado} className={`rounded-full px-3 py-1 text-sm font-semibold ${estadoDe(f.estado).chip}`}>
                {f.estado_nombre}: {f.total}
              </span>
            ))}
          </div>
          <div className="max-h-[26rem] overflow-auto rounded-2xl border border-[#e6b8d4] bg-white">
            <table className="w-full text-left text-sm">
              <thead className={`${ENCABEZADO_TABLA} sticky top-0`}>
                <tr>
                  <th className="px-3 py-2 font-semibold">Fecha</th>
                  <th className="px-3 py-2 font-semibold">Estado</th>
                  <th className="hidden px-3 py-2 font-semibold sm:table-cell">Especialista</th>
                  <th className="px-3 py-2 font-semibold">Servicio</th>
                  {esAdmin && <th className="hidden px-3 py-2 font-semibold md:table-cell">Local</th>}
                </tr>
              </thead>
              <tbody>
                {reservas.map((r) => (
                  <tr key={r.id} className="border-t border-[#f0cfe3]">
                    <td className="whitespace-nowrap px-3 py-2">
                      <Link to={`/agenda/reservas/${r.id}`} className="font-semibold text-[#a8238f] underline-offset-2 hover:underline">
                        {fechaHora(r.inicio)}
                      </Link>
                    </td>
                    <td className="px-3 py-2">
                      <span className={`rounded-full px-2 py-1 text-xs font-semibold ${estadoDe(r.estado).chip}`}>{r.estado_nombre}</span>
                    </td>
                    <td className="hidden px-3 py-2 sm:table-cell">{r.especialista_nombre}</td>
                    <td className="px-3 py-2">{r.servicio_nombre}</td>
                    {esAdmin && <td className="hidden px-3 py-2 md:table-cell">{r.local_nombre}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

// Observación interna: hechos concretos (ej. «3 inasistencias sin aviso»), no opiniones sobre la persona
function Observacion({ cliente, onGuardada }) {
  const [editando, setEditando] = useState(false);
  const [texto, setTexto] = useState("");
  const [guardando, setGuardando] = useState(false);
  const [error, setError] = useState("");

  const guardar = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setError("");
    try {
      const { data } = await guardarObservacion(cliente.id, texto);
      onGuardada(data);
      setEditando(false);
      toast.success(texto.trim() ? "Observación guardada" : "Observación quitada");
    } catch (err) {
      const d = err.response?.data;
      setError(d?.observacion?.[0] ?? d?.detail ?? "No se pudo guardar la observación.");
    } finally {
      setGuardando(false);
    }
  };

  return (
    <div className="mb-5 rounded-2xl border border-[#e6b8d4] bg-[#fbeef6] p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 font-semibold text-[#1f1218]">
          {cliente.observacion && <TriangleAlert size={18} className="text-amber-600" aria-hidden="true" />}
          Observación de la clienta
        </h3>
        {!editando && (
          <button type="button" className={`${BOTON_SECUNDARIO} h-9 px-3 text-sm`}
                  onClick={() => { setTexto(cliente.observacion ?? ""); setError(""); setEditando(true); }}>
            {cliente.observacion ? "Editar" : "Agregar observación"}
          </button>
        )}
      </div>
      {editando ? (
        <form onSubmit={guardar} noValidate>
          <label htmlFor="observacion-clienta" className="sr-only">Observación</label>
          <textarea id="observacion-clienta" rows={3} maxLength={500} value={texto} onChange={(e) => setTexto(e.target.value)}
                    placeholder="Describe hechos concretos. Ej.: 3 inasistencias sin aviso (oct–nov)."
                    className="mb-2 w-full rounded-lg border border-[#e6b8d4] bg-white px-3 py-2 focus:border-[#b5368f] focus:outline-none" />
          <p className="mb-3 text-sm text-gray-500">Déjala vacía y guarda para quitarla.</p>
          {error && <p role="alert" className="mb-2 text-red-700">{error}</p>}
          <div className="flex flex-wrap gap-2">
            <button type="submit" disabled={guardando} className={BOTON_PRIMARIO}>{guardando ? "Guardando…" : "Guardar observación"}</button>
            <button type="button" onClick={() => setEditando(false)} className={BOTON_SECUNDARIO}>Volver</button>
          </div>
        </form>
      ) : (
        <>
          <p className="text-gray-800">{cliente.observacion || "Sin observaciones."}</p>
          {cliente.observacion_actualizada && (
            <p className="mt-1 text-sm text-gray-500">
              Actualizada el {cliente.observacion_actualizada.slice(0, 10).split("-").reverse().join("/")}
              {cliente.observacion_por_nombre ? ` por ${cliente.observacion_por_nombre}` : ""}.
            </p>
          )}
        </>
      )}
    </div>
  );
}
