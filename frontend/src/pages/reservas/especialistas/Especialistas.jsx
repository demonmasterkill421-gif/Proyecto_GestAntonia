// 3.8c · Edson: especialistas por local (versión React de la pantalla Django 2.4). Solo la administradora.
import { useEffect, useState, useRef } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Pencil, Plus, Power, Search, Users } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { listarLocales } from "../../../api/locales.api";
import { guardarSucursalId, useSucursalId } from "../../../hooks/useSucursal";
import { activarEspecialista, desactivarEspecialista, listarEspecialistas } from "../../../api/reservas.api";
import { CARGOS, etiquetaCargo, mensajeGeneral, mostrarPorcentaje } from "./utilidades";
import { ModalReservas } from "../comun/ModalReservas";
import { PanelFormEspecialista } from "./FormEspecialista";
import {
  BOTON_DESTACADO, CAMPO, ENCABEZADO_TABLA, ETIQUETA, MENSAJE_ERROR, MENSAJE_OK, PILDORA, PILDORA_ACTIVA,
  PILDORA_INACTIVA, SECCION, SUBTITULO_PAGINA, TITULO_PAGINA,
} from "../comun/estilos";

// Filtro por estado: así, con 30 o 50 especialistas, se separan las que siguen trabajando de las que no.
const ESTADOS_FILTRO = [
  { valor: "activas", texto: "Activas" },
  { valor: "inactivas", texto: "Inactivas" },
  { valor: "todas", texto: "Todas" },
];

// Para buscar sin importar mayúsculas ni tildes ("josé" encuentra "Jose")
const normalizar = (texto) => String(texto ?? "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");

export function Especialistas() {
  useTitulo("Especialistas");
  const navigate = useNavigate();
  const location = useLocation();
  const [params, setParams] = useSearchParams();
  // Local elegido: el de la dirección (?local=) o, si no hay, el del selector del encabezado.
  // "todos" = todos los locales. Al cambiar el local en el encabezado, el listado lo sigue.
  const sucursalEncabezado = useSucursalId();
  const local = params.get("local") ?? (sucursalEncabezado ? String(sucursalEncabezado) : "todos");
  const todos = local === "todos";
  const estado = params.get("estado") ?? "activas";   // activas · inactivas · todas
  const [busqueda, setBusqueda] = useState("");
  const [cargo, setCargo] = useState("");

  const [locales, setLocales] = useState([]);
  const [especialistas, setEspecialistas] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  // El formulario devuelve aquí un mensaje de éxito (equivale a messages.success de Django)
  const [mensaje, setMensaje] = useState(location.state?.mensaje ?? "");
  const [ocupado, setOcupado] = useState(null);       // id de la especialista que se está activando/desactivando
  // Ventana para agregar ({ id: null }) o editar ({ id, nombre }) sobre el listado
  const [formulario, setFormulario] = useState(null);

  // Borra el mensaje del historial para que no vuelva a salir al recargar
  useEffect(() => {
    if (location.state?.mensaje) navigate(location.pathname + location.search, { replace: true, state: null });
  }, [location, navigate]);

  useEffect(() => {
    listarLocales().then(({ data }) => setLocales(data)).catch(() => setLocales([]));
  }, []);

  // Se vuelve a pedir la lista cuando cambia el filtro o después de activar/desactivar (recarga + 1)
  const [recarga, setRecarga] = useState(0);
  useEffect(() => {
    let vigente = true;                               // evita mostrar una respuesta vieja si se cambia de filtro rápido
    listarEspecialistas(local === "todos" ? undefined : local)
      .then(({ data }) => vigente && (setEspecialistas(data), setError("")))
      .catch((e) => vigente && setError(mensajeGeneral(e)))
      .finally(() => vigente && setCargando(false));
    return () => { vigente = false; };
  }, [local, recarga]);

  // Los filtros quedan en la dirección (?local=&estado=) para volver a la misma vista desde el formulario
  const cambiarFiltro = (clave, valor) => {
    const nuevos = { local, estado };
    nuevos[clave] = valor;
    if (clave === "local") {
      setCargando(true);
      // Elegir un local aquí también cambia el del encabezado, para que las demás pantallas lo sigan
      if (valor !== "todos") guardarSucursalId(Number(valor));
    }
    setParams(Object.fromEntries(Object.entries(nuevos).filter(([c, v]) => v && !(c === "estado" && v === "activas"))));
  };

  // Si cambian el local en el encabezado, el listado pasa a ese local (se hace en un efecto porque
  // cambia la dirección de la página; solo reacciona al cambio, no al entrar)
  const encabezadoPrevio = useRef(sucursalEncabezado);
  useEffect(() => {
    if (sucursalEncabezado === encabezadoPrevio.current) return;
    encabezadoPrevio.current = sucursalEncabezado;
    if (!sucursalEncabezado || String(sucursalEncabezado) === params.get("local")) return;
    setParams((actuales) => {
      const nuevos = new URLSearchParams(actuales);
      nuevos.set("local", String(sucursalEncabezado));
      return nuevos;
    });
  }, [sucursalEncabezado, params, setParams]);

  // Conteos por estado (del local elegido) y lista filtrada por estado, cargo y búsqueda
  const cuenta = {
    activas: especialistas.filter((e) => e.activa).length,
    inactivas: especialistas.filter((e) => !e.activa).length,
    todas: especialistas.length,
  };
  const texto = normalizar(busqueda.trim());
  const visibles = especialistas.filter((e) =>
    (estado === "todas" || (estado === "activas" ? e.activa : !e.activa))
    && (!cargo || e.cargo === cargo)
    && (!texto || normalizar(`${e.nombre} ${e.apellido} ${e.email}`).includes(texto)));

  // Desactivar o activar. La API no deja desactivar si tiene reservas futuras y lo explica en "detail".
  const cambiarEstado = async (e) => {
    setOcupado(e.id);
    setError("");
    setMensaje("");
    try {
      if (e.activa) {
        await desactivarEspecialista(e.id);
        setMensaje(`${e.nombre} ${e.apellido} quedó desactivada.`);
      } else {
        await activarEspecialista(e.id);
        setMensaje(`${e.nombre} ${e.apellido} quedó activa otra vez.`);
      }
      setRecarga((n) => n + 1);
    } catch (err) {
      setError(mensajeGeneral(err));
    } finally {
      setOcupado(null);
    }
  };

  return (
    <Sidebar>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className={TITULO_PAGINA}>Especialistas</h1>
          <p className={SUBTITULO_PAGINA}>Personal que atiende en cada local, con sus servicios, comisión y horario.</p>
        </div>
        <button type="button" onClick={() => setFormulario({ id: null })} className={`${BOTON_DESTACADO} cursor-pointer`}>
          <Plus size={20} aria-hidden="true" /> Agregar especialista
        </button>
      </div>

      <section className={SECCION}>
        <div className="mb-4 flex items-center gap-3">
          <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-[#b5368f] text-white shadow-md shadow-[#b5368f]/30">
            <Users size={22} aria-hidden="true" />
          </span>
          <div>
            <h2 className="text-xl font-bold text-[#1f1218] sm:text-2xl">Listado de especialistas</h2>
            <p className="text-base font-medium text-[#9c2d7b]">
              {cuenta.activas} activas · {cuenta.inactivas} inactivas{todos ? " · todos los locales" : ""}
            </p>
          </div>
        </div>

        {/* Filtros: estado, local, cargo y búsqueda por nombre o correo */}
        <div role="radiogroup" aria-label="Estado de las especialistas" className="mb-4 flex flex-wrap gap-2">
          {ESTADOS_FILTRO.map((f) => (
            <button
              key={f.valor}
              type="button"
              role="radio"
              aria-checked={estado === f.valor}
              onClick={() => cambiarFiltro("estado", f.valor)}
              className={`${PILDORA} ${estado === f.valor ? PILDORA_ACTIVA : PILDORA_INACTIVA}`}
            >
              {f.texto} ({cuenta[f.valor]})
            </button>
          ))}
        </div>
        <div className="mb-5 grid gap-4 md:grid-cols-3">
          <div>
            <label htmlFor="buscar-especialista" className={ETIQUETA}>Buscar</label>
            <div className="relative">
              <Search size={18} aria-hidden="true" className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-[#9c2d7b]" />
              <input
                id="buscar-especialista"
                type="search"
                value={busqueda}
                onChange={(ev) => setBusqueda(ev.target.value)}
                placeholder="Nombre, apellido o correo"
                className={`${CAMPO} pl-10`}
              />
            </div>
          </div>
          <div>
            <label htmlFor="filtro-local" className={ETIQUETA}>Local</label>
            <select id="filtro-local" value={local} onChange={(ev) => cambiarFiltro("local", ev.target.value)} className={CAMPO}>
              <option value="todos">Todos los locales</option>
              {locales.map((l) => (
                <option key={l.id} value={l.id}>{l.nombre}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="filtro-cargo" className={ETIQUETA}>Cargo</label>
            <select id="filtro-cargo" value={cargo} onChange={(ev) => setCargo(ev.target.value)} className={CAMPO}>
              <option value="">Todos los cargos</option>
              {CARGOS.map((c) => (
                <option key={c.valor} value={c.valor}>{c.etiqueta}</option>
              ))}
            </select>
          </div>
        </div>

      {mensaje && (
        <p role="status" className={`mb-4 ${MENSAJE_OK}`}>{mensaje}</p>
      )}
      {error && (
        <p role="alert" className={`mb-4 ${MENSAJE_ERROR}`}>{error}</p>
      )}

      {cargando ? (
        <p className="text-base font-medium text-[#9c2d7b]">Cargando especialistas…</p>
      ) : visibles.length === 0 ? (
        <p className="rounded-2xl border border-[#e6b8d4] bg-white p-5 text-base text-[#9c2d7b]">
          {especialistas.length === 0 ? "No hay especialistas en este local." : "Ninguna especialista coincide con los filtros."}
        </p>
      ) : (
        <div className="overflow-x-auto rounded-2xl border border-[#e6b8d4] bg-white shadow-sm shadow-[#b5368f]/10">
          <table className="w-full min-w-[760px] text-left">
            <thead className={ENCABEZADO_TABLA}>
              <tr>
                {["Nombre", "Local", "Cargo", "Servicios y comisión", "Reservas futuras", "Estado", "Acciones"].map((t) => (
                  <th key={t} className="px-4 py-3 font-semibold">{t}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {visibles.map((e) => (
                <tr key={e.id} className={`border-t border-[#f0cfe3] ${e.activa ? "" : "bg-gray-50 text-gray-500"}`}>
                  <td className="px-4 py-3">
                    <span className="font-medium">{e.nombre} {e.apellido}</span>
                    <span className="block text-sm text-gray-500">{e.email}</span>
                    <span className="block text-xs text-gray-500">
                      {e.horario ? `Horario: ${e.horario.texto}` : "Sin horario definido"}
                    </span>
                  </td>
                  <td className="px-4 py-3">{e.local_nombre ?? "—"}</td>
                  <td className="px-4 py-3">{etiquetaCargo(e.cargo)}</td>
                  <td className="px-4 py-3">
                    {e.servicios?.length ? (
                      <ul className="space-y-1 text-sm">
                        {e.servicios.map((s) => (
                          <li key={s.servicio}>
                            {s.servicio_nombre}
                            {s.porcentaje_comision != null && <span className="text-gray-500"> · {mostrarPorcentaje(s.porcentaje_comision)} %</span>}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <span className="text-sm text-amber-700">Sin servicios asignados</span>
                    )}
                    <span className="mt-1 block text-xs text-gray-500">Base: {mostrarPorcentaje(e.porcentaje_comision)} %</span>
                  </td>
                  <td className="px-4 py-3">{e.reservas_futuras ?? 0}</td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-3 py-1 text-sm font-medium ${
                      e.activa ? "bg-green-100 text-green-800" : "bg-gray-200 text-gray-700"
                    }`}>
                      {e.activa ? "Activa" : "Inactiva"}
                    </span>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => setFormulario({ id: e.id, nombre: `${e.nombre} ${e.apellido}` })}
                        className="flex min-h-11 cursor-pointer items-center gap-1 rounded-lg border border-[#b5368f] bg-white px-3 font-semibold text-[#b5368f] transition hover:bg-[#f7e3f1]"
                      >
                        <Pencil size={16} /> Editar
                      </button>
                      <button
                        type="button"
                        onClick={() => cambiarEstado(e)}
                        disabled={ocupado === e.id}
                        className="flex min-h-11 cursor-pointer items-center gap-1 rounded-lg border border-[#e6b8d4] bg-white px-3 text-[#1f1218] transition hover:bg-[#f7e3f1] disabled:cursor-wait disabled:opacity-60"
                      >
                        <Power size={16} /> {e.activa ? "Desactivar" : "Activar"}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      </section>

      {/* Agregar o editar en una ventana sobre el listado (el fondo queda oscurecido y difuminado) */}
      {formulario && (
        <ModalReservas
          titulo={formulario.id ? "Editar especialista" : "Agregar especialista"}
          subtitulo={formulario.id ? formulario.nombre : "Datos, servicios con su comisión y horario de trabajo."}
          ancho="max-w-3xl"
          onCerrar={() => setFormulario(null)}
        >
          <PanelFormEspecialista
            key={formulario.id ?? "nueva"}
            id={formulario.id}
            localInicial={todos ? "" : local}
            onGuardado={(texto) => {
              setFormulario(null);
              setError("");
              setMensaje(texto);
              setRecarga((n) => n + 1);
            }}
            onCancelar={() => setFormulario(null)}
          />
        </ModalReservas>
      )}
    </Sidebar>
  );
}
