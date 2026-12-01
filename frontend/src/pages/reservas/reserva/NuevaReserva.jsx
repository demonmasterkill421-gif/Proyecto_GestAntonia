import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Clock, Plus, Trash2 } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { useAuth } from "../../../auth/AuthContext";
import { AvisoObservacion } from "../comun/AvisoObservacion";
import { limitesDeFecha } from "../comun/fechas";
import {
  BOTON_PRIMARIO, BOTON_SECUNDARIO, CAMPO, CAMPO_FIJO, ETIQUETA, MENSAJE_ERROR, SECCION, SUBTITULO_PAGINA,
  TARJETA, TEXTO_ERROR, TITULO_PAGINA,
} from "../comun/estilos";
import {
  crearReserva,
  listarEspecialistas,
  listarServicios,
  obtenerCliente,
} from "../../../api/reservas.api";

// La API puede mandar texto o lista: siempre lo dejamos como lista
function aLista(valor) {
  if (!valor) return [];
  return Array.isArray(valor) ? valor.map(String) : [String(valor)];
}

// Minutos a texto: 150 -> "2 h 30 min"
function textoDuracion(minutos) {
  const h = Math.floor(minutos / 60);
  const m = minutos % 60;
  return [h ? `${h} h` : "", m ? `${m} min` : ""].filter(Boolean).join(" ") || "0 min";
}

// "2026-11-10T12:00" + 150 min -> "14:30" (hora local del navegador, igual que el campo)
function horaTermino(inicio, minutos) {
  if (!inicio || !minutos) return "";
  const fin = new Date(new Date(inicio).getTime() + minutos * 60000);
  return fin.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
}

// "2026-11-10T12:00:00-03:00" -> "12:00"
function horaDe(valor) {
  return new Date(valor).toLocaleTimeString("es-CL", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function leerLocalGuardado() {
  try {
    const id = localStorage.getItem("sucursal");
    return id ? Number(id) : undefined;
  } catch {
    return undefined;
  }
}

// Formulario de la nueva reserva. Se usa en la ventana «Agendar» de la agenda y en /agenda/nueva.
// onCreada(reserva) se llama al guardar; onCambiarCliente vuelve a buscar otra clienta.
export function FormNuevaReserva({ clienteId, especialistaInicial = "", inicioInicial = "", onCreada, onCambiarCliente }) {
  const { usuario } = useAuth();
  const esAdmin = usuario?.rol === "ADMIN";
  const limites = limitesDeFecha();

  const [cliente, setCliente] = useState(null);
  const [especialistas, setEspecialistas] = useState([]);
  const [servicios, setServicios] = useState([]);
  const [localAdmin, setLocalAdmin] = useState(leerLocalGuardado);

  const [especialista, setEspecialista] = useState(especialistaInicial ?? "");
  const [servicio, setServicio] = useState("");
  // Servicios adicionales, seguidos y con la misma especialista (ej.: Manicura + Esmaltado)
  const [adicionales, setAdicionales] = useState([]); // ids en texto, en el orden en que se agregan
  const [porAgregar, setPorAgregar] = useState("");
  const [inicio, setInicio] = useState(inicioInicial ?? "");

  const [cargando, setCargando] = useState(true);
  const [guardando, setGuardando] = useState(false);
  const [errorCarga, setErrorCarga] = useState("");
  const [errores, setErrores] = useState({});
  const [generales, setGenerales] = useState([]);
  const [sugerencias, setSugerencias] = useState([]);

  // Cada especialista solo realiza los servicios que se le asignaron en Especialistas.
  // Las que aún no tienen servicios asignados (creadas antes del cambio) pueden hacer cualquiera.
  const asignadosDe = (idEspecialista) =>
    especialistas.find((s) => String(s.id) === String(idEspecialista))?.servicios?.map((s) => s.servicio) ?? [];
  const idsAsignados = asignadosDe(especialista);
  const serviciosDisponibles = idsAsignados.length ? servicios.filter((s) => idsAsignados.includes(s.id)) : servicios;
  const elegirEspecialista = (valor) => {
    setEspecialista(valor);
    const ids = asignadosDe(valor);
    if (servicio && ids.length && !ids.includes(Number(servicio))) setServicio(""); // ese servicio no lo realiza
    if (ids.length) setAdicionales((actual) => actual.filter((id) => ids.includes(Number(id))));
  };
  const elegirServicio = (valor) => {
    setServicio(valor);
    setAdicionales((actual) => actual.filter((id) => id !== valor)); // no se repite el principal
  };

  // Servicios que se pueden agregar: los de la especialista, menos el principal y los ya agregados
  const servicioDe = (id) => servicios.find((s) => String(s.id) === String(id));
  const paraAgregar = serviciosDisponibles.filter(
    (s) => String(s.id) !== servicio && !adicionales.includes(String(s.id)),
  );
  const agregarServicio = () => {
    if (!porAgregar) return;
    setAdicionales((actual) => [...actual, porAgregar]);
    setPorAgregar("");
  };
  const quitarServicio = (id) => setAdicionales((actual) => actual.filter((x) => x !== id));
  const duracionTotal = [servicio, ...adicionales].reduce((suma, id) => suma + (servicioDe(id)?.duracion ?? 0), 0);
  const horarioEspecialista = especialistas.find((s) => String(s.id) === String(especialista))?.horario;

  // La administradora cambia de local desde el selector: recargamos
  useEffect(() => {
    const alCambiar = (e) => {
      setLocalAdmin(e.detail.id);
      setEspecialista("");
      setSugerencias([]);
    };
    window.addEventListener("gestantonia:sucursal-cambiada", alCambiar);
    return () => window.removeEventListener("gestantonia:sucursal-cambiada", alCambiar);
  }, []);

  // Nombre del cliente
  useEffect(() => {
    if (!clienteId) return;
    obtenerCliente(clienteId)
      .then(({ data }) => setCliente(data))
      .catch(() => setCliente(null));
  }, [clienteId]);

  // Especialistas y servicios
  useEffect(() => {
    let vigente = true;
    setCargando(true);
    setErrorCarga("");
    const local = esAdmin ? localAdmin : undefined;
    Promise.all([listarEspecialistas(local), listarServicios()])
      .then(([resEsp, resServ]) => {
        if (!vigente) return;
        setEspecialistas(resEsp.data);
        setServicios(resServ.data);
      })
      .catch(() => {
        if (vigente) setErrorCarga("No se pudieron cargar las especialistas y los servicios.");
      })
      .finally(() => {
        if (vigente) setCargando(false);
      });
    return () => {
      vigente = false;
    };
  }, [esAdmin, localAdmin]);

  const enviar = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setErrores({});
    setGenerales([]);
    setSugerencias([]);
    try {
      const { data } = await crearReserva({
        cliente: clienteId ? Number(clienteId) : null,
        especialista: especialista ? Number(especialista) : null,
        servicio: servicio ? Number(servicio) : null,
        servicios_adicionales: adicionales.map(Number),
        inicio,
      });
      onCreada(data);
    } catch (error) {
      const data = error.response?.data;
      if (data && typeof data === "object") {
        setErrores(data);
        setGenerales([...aLista(data.detail), ...aLista(data.non_field_errors)]);
        setSugerencias(aLista(data.sugerencias));
      } else {
        setGenerales(["No se pudo conectar con el servidor. Intenta de nuevo."]);
      }
    } finally {
      setGuardando(false);
    }
  };

  const errorDe = (campo) =>
    aLista(errores[campo]).map((m) => (
      <div key={m} className={TEXTO_ERROR}>
        {m}
      </div>
    ));

  return (
      <div className="text-[#1f1218]">
        {errorCarga && (
          <div className={`mb-4 ${MENSAJE_ERROR}`} role="alert">
            {errorCarga}
          </div>
        )}

        <form onSubmit={enviar} noValidate>
          {generales.length > 0 && (
            <div className={`mb-4 ${MENSAJE_ERROR}`} role="alert">
              {generales.map((m) => (
                <div key={m}>{m}</div>
              ))}
            </div>
          )}

          {/* Cliente */}
          <div className="mb-4">
            <label className={ETIQUETA}>Cliente</label>
            {clienteId ? (
              <div className={CAMPO_FIJO}>
                {cliente ? `${cliente.nombre} (${cliente.telefono})` : "Cargando cliente..."}
              </div>
            ) : (
              <div>
                <Link className={BOTON_SECUNDARIO} to="/agenda/clientes">
                  Buscar cliente
                </Link>
              </div>
            )}
            {errorDe("cliente")}
            {cliente?.observacion && (
              <div className="mt-2">
                <AvisoObservacion texto={cliente.observacion} />
              </div>
            )}
          </div>

          {/* Especialista */}
          <div className="mb-4">
            <label htmlFor="especialista" className={ETIQUETA}>
              Especialista
            </label>
            <select
              id="especialista"
              className={CAMPO}
              value={especialista}
              onChange={(e) => elegirEspecialista(e.target.value)}
              disabled={cargando}
            >
              <option value="">---------</option>
              {especialistas
                .filter((s) => s.activa)
                .map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.nombre} {s.apellido}
                  </option>
                ))}
            </select>
            {errorDe("especialista")}
            {horarioEspecialista && (
              <p className="mt-1 flex items-center gap-1 text-sm text-gray-600">
                <Clock size={14} aria-hidden="true" /> Horario: {horarioEspecialista.texto}
              </p>
            )}
          </div>

          {/* Servicio */}
          <div className="mb-4">
            <label htmlFor="servicio" className={ETIQUETA}>
              Servicio
            </label>
            <select
              id="servicio"
              className={CAMPO}
              value={servicio}
              onChange={(e) => elegirServicio(e.target.value)}
              disabled={cargando}
            >
              <option value="">---------</option>
              {serviciosDisponibles.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.nombre} ({s.duracion} min)
                </option>
              ))}
            </select>
            {especialista && !idsAsignados.length && !cargando && (
              <p className="mt-1 text-sm text-amber-700">
                Esta especialista aún no tiene servicios asignados: se muestran todos. Configúralos en Especialistas.
              </p>
            )}
            {errorDe("servicio")}
          </div>

          {/* Servicios adicionales: se hacen seguidos, con la misma especialista */}
          {servicio && (
            <div className="mb-4 rounded-2xl border border-[#e6b8d4] bg-[#fbeef6] p-4">
              <p className="mb-1 text-base font-semibold text-[#9c2d7b]">Servicios adicionales (opcional)</p>
              <p className="mb-3 text-sm text-[#9c2d7b]">
                Se realizan seguidos, con la misma especialista. La reserva dura la suma de todos.
              </p>
              {adicionales.length > 0 && (
                <ul className="mb-3 divide-y divide-[#f0cfe3]">
                  {adicionales.map((id) => (
                    <li key={id} className="flex items-center justify-between gap-3 py-1">
                      <span>
                        {servicioDe(id)?.nombre} <span className="text-sm text-gray-500">({servicioDe(id)?.duracion} min)</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => quitarServicio(id)}
                        aria-label={`Quitar ${servicioDe(id)?.nombre}`}
                        className="inline-flex min-h-11 cursor-pointer items-center gap-1 rounded-lg px-3 text-red-700 transition hover:bg-red-50"
                      >
                        <Trash2 size={16} aria-hidden="true" /> Quitar
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              <div className="flex flex-wrap items-end gap-3">
                <select
                  aria-label="Servicio adicional"
                  value={porAgregar}
                  onChange={(e) => setPorAgregar(e.target.value)}
                  disabled={!paraAgregar.length}
                  className={`${CAMPO} min-w-48 flex-1 !w-auto`}
                >
                  <option value="">{paraAgregar.length ? "Elige otro servicio" : "No hay más servicios para agregar"}</option>
                  {paraAgregar.map((s) => (
                    <option key={s.id} value={s.id}>{s.nombre} ({s.duracion} min)</option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={agregarServicio}
                  disabled={!porAgregar}
                  className={`${BOTON_SECUNDARIO} h-12`}
                >
                  <Plus size={18} aria-hidden="true" /> Agregar
                </button>
              </div>
              {errorDe("servicios_adicionales")}
              <p className="mt-3 text-sm font-semibold text-[#1f1218]">
                Duración total: {textoDuracion(duracionTotal)}
                {inicio && ` · termina a las ${horaTermino(inicio, duracionTotal)}`}
              </p>
            </div>
          )}

          {/* Inicio */}
          <div className="mb-4">
            <label htmlFor="inicio" className={ETIQUETA}>
              Fecha y hora de inicio
            </label>
            <input
              id="inicio"
              type="datetime-local"
              className={CAMPO}
              value={inicio}
              min={limites.min}
              max={limites.max}
              onChange={(e) => setInicio(e.target.value)}
            />
            {errorDe("inicio")}
          </div>

          {/* Mensaje del error de local (cuenta sin local) */}
          {aLista(errores.local).length > 0 && (
            <div className={`mb-4 ${MENSAJE_ERROR}`} role="alert">
              {aLista(errores.local).map((m) => (
                <div key={m}>{m}</div>
              ))}
            </div>
          )}

          {/* Sugerencias que manda la API cuando hay tope */}
          {sugerencias.length > 0 && (
            <div className="mb-4">
              <p className="mb-2 text-sm text-gray-600">
                Horarios libres más cercanos de la especialista (toca uno para usarlo):
              </p>
              <div className="flex flex-wrap gap-2">
                {sugerencias.map((s) => (
                  <button
                    key={s}
                    type="button"
                    className={BOTON_SECUNDARIO}
                    onClick={() => setInicio(s.slice(0, 16))}
                  >
                    {horaDe(s)}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex flex-wrap justify-end gap-3 border-t border-[#f0cfe3] pt-5">
            {onCambiarCliente && (
              <button type="button" onClick={onCambiarCliente} className={BOTON_SECUNDARIO}>
                ← Cambiar clienta
              </button>
            )}
            <button type="submit" className={BOTON_PRIMARIO} disabled={guardando || cargando}>
              {guardando ? "Guardando…" : "Confirmar reserva"}
            </button>
          </div>
        </form>
      </div>
  );
}

// Página /agenda/nueva (desde la agenda se usa la ventana «Agendar»)
export function NuevaReserva() {
  useTitulo("Nueva reserva");
  const { usuario } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const clienteId = params.get("cliente");
  return (
    <Sidebar>
      <div className="mx-auto max-w-2xl">
        <p className="mb-1 text-base text-gray-600">
          <Link to="/agenda" className="text-[#b5368f] hover:underline">Agenda</Link> › Nueva reserva
        </p>
        <h1 className={TITULO_PAGINA}>Nueva reserva</h1>
        <p className={`${SUBTITULO_PAGINA} mb-6`}>{usuario?.local?.nombre ?? "Agenda una hora para la clienta."}</p>
        <section className={SECCION}>
          <div className={TARJETA}>
            <FormNuevaReserva
              clienteId={clienteId}
              especialistaInicial={params.get("especialista") ?? ""}
              inicioInicial={params.get("inicio") ?? ""}
              onCreada={(data) => navigate(`/agenda?fecha=${data.inicio.slice(0, 10)}`)}
              onCambiarCliente={() => navigate("/agenda/clientes")}
            />
          </div>
        </section>
      </div>
    </Sidebar>
  );
}