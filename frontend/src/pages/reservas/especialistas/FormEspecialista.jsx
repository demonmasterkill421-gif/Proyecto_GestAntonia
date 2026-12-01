// 3.8c · Edson: agregar o editar una especialista (versión React del formulario Django 2.4).
// Las reglas (clave segura, correo único, no cambiar de local con reservas futuras) las valida la API.
// Servicios que realiza: solo puede agendarse en esos servicios, y la dueña define el % de comisión de cada uno.
// Primero se elige el servicio en un desplegable y después se ajusta su comisión, así la pantalla
// no crece aunque el catálogo tenga muchos servicios.
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus, Trash2 } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { listarLocales } from "../../../api/locales.api";
import { crearEspecialista, editarEspecialista, listarServicios, obtenerEspecialista } from "../../../api/reservas.api";
import { CARGOS, leerPorcentaje, mensajeGeneral, mostrarPorcentaje, textoError } from "./utilidades";
import { SelectorHora } from "../comun/CamposHora";

const VACIO = { nombre: "", apellido: "", email: "", local: "", cargo: "", porcentaje_comision: "0", clave: "" };

const HORARIO_VACIO = { hora_inicio: "", hora_termino: "", desayuno_inicio: "", desayuno_fin: "" };
const CAMPOS_HORARIO = [
  ["hora_inicio", "Inicio de la jornada"],
  ["hora_termino", "Término de la jornada"],
  ["desayuno_inicio", "Inicio del desayuno"],
  ["desayuno_fin", "Fin del desayuno"],
];
const hhmm = (valor) => (valor ? String(valor).slice(0, 5) : ""); // "09:00:00" -> "09:00"

const ESTILO_CAMPO =
  "h-12 w-full rounded-lg border bg-white px-3 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30";

function Campo({ id, etiqueta, error, ayuda, children }) {
  return (
    <div className="mb-4">
      <label htmlFor={id} className="mb-1 block text-base font-semibold text-[#9c2d7b]">{etiqueta}</label>
      {children}
      {ayuda && <p className="mt-1 text-sm text-[#9c2d7b]/80">{ayuda}</p>}
      {error && <p className="mt-1 text-sm text-red-700">{textoError(error)}</p>}
    </div>
  );
}

// Formulario para agregar (sin id) o editar una especialista. Se usa en la ventana que se abre sobre
// el listado de Especialistas y en las páginas /especialistas/nueva y /especialistas/:id/editar.
// onGuardado(mensaje) se llama al guardar; onCancelar cierra sin guardar.
export function PanelFormEspecialista({ id, localInicial = "", onGuardado, onCancelar }) {
  const esNueva = !id;

  const [datos, setDatos] = useState({ ...VACIO, local: localInicial ?? "" });
  const [locales, setLocales] = useState([]);
  const [errores, setErrores] = useState({});
  const [errorGeneral, setErrorGeneral] = useState("");
  const [cargando, setCargando] = useState(!esNueva);
  const [guardando, setGuardando] = useState(false);
  const [catalogo, setCatalogo] = useState([]);
  const [asignados, setAsignados] = useState([]); // [{ servicio: 3, nombre: "Manicura", porcentaje: "12" }]
  const [porAgregar, setPorAgregar] = useState(""); // servicio elegido en el desplegable
  const [erroresFila, setErroresFila] = useState({}); // { idServicio: "mensaje" } junto a cada comisión
  // Horario de trabajo (igual todos los días). Vacío = se puede agendar en todo el horario del local.
  const [horario, setHorario] = useState(HORARIO_VACIO);

  useEffect(() => {
    listarLocales().then(({ data }) => setLocales(data)).catch(() => setLocales([]));
    listarServicios().then(({ data }) => setCatalogo(data)).catch(() => setCatalogo([]));
  }, []);

  // Al editar, se traen los datos actuales de la especialista
  useEffect(() => {
    if (esNueva) return;
    obtenerEspecialista(id)
      .then(({ data }) => {
        setDatos({
          nombre: data.nombre ?? "",
          apellido: data.apellido ?? "",
          email: data.email ?? "",
          local: data.local ? String(data.local) : "",
          cargo: data.cargo ?? "",
          porcentaje_comision: mostrarPorcentaje(data.porcentaje_comision),
          clave: "",
        });
        setHorario(
          data.horario
            ? Object.fromEntries(Object.keys(HORARIO_VACIO).map((k) => [k, hhmm(data.horario[k])]))
            : HORARIO_VACIO,
        );
        setAsignados(
          (data.servicios ?? []).map((s) => ({
            servicio: s.servicio,
            nombre: s.servicio_nombre,
            porcentaje: mostrarPorcentaje(s.porcentaje_comision),
          })),
        );
      })
      .catch((e) => setErrorGeneral(mensajeGeneral(e)))
      .finally(() => setCargando(false));
  }, [id, esNueva]);

  const cambiar = (campo) => (ev) => setDatos({ ...datos, [campo]: ev.target.value });

  // El desplegable solo ofrece los servicios que todavía no tiene (no se pueden repetir)
  const yaAsignado = (idServicio) => asignados.some((a) => a.servicio === idServicio);
  const disponibles = catalogo.filter((s) => !yaAsignado(s.id));
  const duracionDe = (idServicio) => catalogo.find((s) => s.id === idServicio)?.duracion;

  // Al tocar la lista se borra el aviso anterior de servicios (se vuelve a revisar al guardar)
  const limpiarErrorServicios = () => setErrores((actual) => ({ ...actual, servicios: undefined }));

  // Agregar el servicio elegido. Parte con la comisión base y se puede cambiar en la tabla.
  const agregarServicio = () => {
    const servicio = catalogo.find((s) => String(s.id) === porAgregar);
    if (!servicio || yaAsignado(servicio.id)) return;
    limpiarErrorServicios();
    setAsignados((actual) => [
      ...actual,
      { servicio: servicio.id, nombre: servicio.nombre, porcentaje: datos.porcentaje_comision || "0" },
    ]);
    setPorAgregar("");
  };
  const quitarServicio = (idServicio) => {
    limpiarErrorServicios();
    setAsignados((actual) => actual.filter((a) => a.servicio !== idServicio));
  };
  const cambiarPorcentaje = (idServicio, valor) => {
    setErroresFila((actual) => {
      const copia = { ...actual };
      delete copia[idServicio];
      return copia;
    });
    setAsignados((actual) => actual.map((a) => (a.servicio === idServicio ? { ...a, porcentaje: valor } : a)));
  };

  // Errores de la lista de servicios: texto general o un error por servicio
  const errorServicios = (() => {
    const e = errores.servicios;
    if (!e) return "";
    if (!Array.isArray(e)) return textoError(e);
    return e.filter((x) => typeof x === "string").join(" "); // los errores de cada fila se muestran en su fila
  })();

  // Revisa los porcentajes antes de enviar: así nunca se guarda un valor distinto al que se escribió
  const base = leerPorcentaje(datos.porcentaje_comision);
  const filas = Object.fromEntries(asignados.map((a) => [a.servicio, leerPorcentaje(a.porcentaje)]));

  const guardar = async (ev) => {
    ev.preventDefault();
    setGuardando(true);
    setErrores({});
    setErrorGeneral("");
    const malos = Object.fromEntries(
      Object.entries(filas).filter(([, f]) => f.error).map(([idServicio, f]) => [idServicio, f.error]),
    );
    setErroresFila(malos);
    if (base.error || Object.keys(malos).length) {
      if (base.error) setErrores({ porcentaje_comision: base.error });
      setGuardando(false);
      return;
    }
    const envio = {
      ...datos,
      porcentaje_comision: base.valor,
      local: datos.local ? Number(datos.local) : null,
      servicios: asignados.map((a) => ({ servicio: a.servicio, porcentaje_comision: filas[a.servicio].valor })),
      // Sin horas = sin horario; el desayuno vacío se manda como null
      horario: Object.values(horario).some(Boolean)
        ? Object.fromEntries(Object.entries(horario).map(([k, v]) => [k, v || null]))
        : null,
    };
    if (!esNueva) delete envio.clave;            // la clave solo se pide al crear
    try {
      const { data } = esNueva ? await crearEspecialista(envio) : await editarEspecialista(id, envio);
      const nombre = `${data.nombre} ${data.apellido}`;
      onGuardado(esNueva ? `Especialista ${nombre} agregada.` : `Datos de ${nombre} actualizados.`);
    } catch (e) {
      if (e.response?.status === 400 && e.response.data && typeof e.response.data === "object") {
        setErrores(e.response.data);              // { campo: ["mensaje"] } → bajo cada campo
        // Errores de cada servicio: la API los devuelve en el mismo orden de la tabla
        const porFila = Array.isArray(e.response.data.servicios) ? e.response.data.servicios : [];
        setErroresFila(
          Object.fromEntries(
            porFila
              .map((x, i) => [asignados[i]?.servicio, x && typeof x === "object" ? Object.values(x).flat().join(" ") : ""])
              .filter(([idServicio, texto]) => idServicio && texto),
          ),
        );
        if (e.response.data.detail) setErrorGeneral(textoError(e.response.data.detail));
      } else {
        setErrorGeneral(mensajeGeneral(e));
      }
    } finally {
      setGuardando(false);
    }
  };

  const borde = (campo) => (errores[campo] ? "border-red-400" : "border-[#e6b8d4]");

  return (
    <div className="text-[#1f1218]">
      {errorGeneral && (
        <p role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-base text-red-800">
          {errorGeneral}
        </p>
      )}

      {cargando ? (
        <p className="text-base font-medium text-[#9c2d7b]">Cargando datos…</p>
      ) : (
        <form onSubmit={guardar} noValidate>
          <div className="grid gap-x-4 sm:grid-cols-2">
            <Campo id="nombre" etiqueta="Nombre" error={errores.nombre}>
              <input id="nombre" value={datos.nombre} onChange={cambiar("nombre")} className={`${ESTILO_CAMPO} ${borde("nombre")}`} />
            </Campo>
            <Campo id="apellido" etiqueta="Apellido" error={errores.apellido}>
              <input id="apellido" value={datos.apellido} onChange={cambiar("apellido")} className={`${ESTILO_CAMPO} ${borde("apellido")}`} />
            </Campo>
          </div>

          <Campo id="email" etiqueta="Correo" error={errores.email} ayuda="Con este correo inicia sesión en el sistema.">
            <input id="email" type="email" value={datos.email} onChange={cambiar("email")} className={`${ESTILO_CAMPO} ${borde("email")}`} />
          </Campo>

          <div className="grid gap-x-4 sm:grid-cols-2">
            <Campo id="local" etiqueta="Local" error={errores.local} ayuda="Solo aparecerá al agendar en ese local.">
              <select id="local" value={datos.local} onChange={cambiar("local")} className={`${ESTILO_CAMPO} ${borde("local")}`}>
                <option value="">Elige un local</option>
                {locales.map((l) => (
                  <option key={l.id} value={l.id}>{l.nombre}</option>
                ))}
              </select>
            </Campo>
            <Campo id="cargo" etiqueta="Cargo" error={errores.cargo}>
              <select id="cargo" value={datos.cargo} onChange={cambiar("cargo")} className={`${ESTILO_CAMPO} ${borde("cargo")}`}>
                <option value="">Elige un cargo</option>
                {CARGOS.map((c) => (
                  <option key={c.valor} value={c.valor}>{c.etiqueta}</option>
                ))}
              </select>
            </Campo>
          </div>

          <Campo
            id="comision"
            etiqueta="Comisión base (%)"
            error={errores.porcentaje_comision}
            ayuda="Se usa si alguna vez registra un servicio que no tiene configurado abajo, de 0 a 100. Puedes usar coma: 12,5."
          >
            <input
              id="comision"
              type="text"
              inputMode="decimal"
              autoComplete="off"
              value={datos.porcentaje_comision}
              onChange={cambiar("porcentaje_comision")}
              className={`${ESTILO_CAMPO} ${borde("porcentaje_comision")} max-w-40`}
            />
            {!errores.porcentaje_comision && base.aviso && <p className="mt-1 text-sm text-amber-700">{base.aviso}</p>}
          </Campo>

          {/* Servicios que realiza y su comisión en cada uno */}
          <fieldset className="mb-4 min-w-0 rounded-2xl border border-[#e6b8d4] bg-[#fbeef6] p-4">
            <legend className="rounded-full bg-[#b5368f] px-3 py-0.5 text-base font-semibold text-white">Servicios que realiza y su comisión</legend>
            <p className="mb-3 text-sm text-[#9c2d7b]">
              Elige un servicio y agrégalo. Solo se le podrán agendar los servicios de la tabla, y cada uno puede tener
              un % distinto.
            </p>

            <div className="mb-4 flex flex-wrap items-end gap-3">
              <div className="min-w-48 flex-1">
                <label htmlFor="servicio-nuevo" className="mb-1 block text-sm font-semibold text-[#9c2d7b]">Agregar servicio</label>
                <select
                  id="servicio-nuevo"
                  value={porAgregar}
                  onChange={(ev) => setPorAgregar(ev.target.value)}
                  disabled={disponibles.length === 0}
                  className={`${ESTILO_CAMPO} border-[#e6b8d4] disabled:bg-[#fbeef6]`}
                >
                  <option value="">
                    {catalogo.length === 0
                      ? "Cargando servicios…"
                      : disponibles.length === 0
                        ? "Ya tiene todos los servicios"
                        : "Elige un servicio"}
                  </option>
                  {disponibles.map((s) => (
                    <option key={s.id} value={s.id}>{s.nombre} ({s.duracion} min)</option>
                  ))}
                </select>
              </div>
              <button
                type="button"
                onClick={agregarServicio}
                disabled={!porAgregar}
                className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border border-[#b5368f] px-4 text-lg font-semibold text-[#b5368f] transition hover:bg-[#f7e3f1] active:scale-95 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Plus size={20} aria-hidden="true" /> Agregar
              </button>
            </div>

            {asignados.length === 0 ? (
              <p className="rounded-lg bg-white px-4 py-3 text-[#9c2d7b]">Aún no tiene servicios asignados.</p>
            ) : (
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-[#e6b8d4] text-sm text-[#9c2d7b]">
                    <th className="py-2 pr-3 font-semibold">Servicio</th>
                    <th className="hidden py-2 pr-3 font-semibold sm:table-cell">Duración</th>
                    <th className="py-2 pr-3 font-semibold">Comisión</th>
                    <th className="py-2"><span className="sr-only">Quitar</span></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#f0cfe3]">
                  {asignados.map((a) => (
                    <tr key={a.servicio}>
                      <td className="py-2 pr-3">{a.nombre}</td>
                      <td className="hidden py-2 pr-3 text-gray-600 sm:table-cell">
                        {duracionDe(a.servicio) ? `${duracionDe(a.servicio)} min` : "—"}
                      </td>
                      <td className="py-2 pr-3">
                        <span className="flex items-center gap-2">
                          <input
                            id={`pct-${a.servicio}`}
                            aria-label={`Comisión de ${a.nombre}`}
                            aria-invalid={Boolean(erroresFila[a.servicio])}
                            type="text"
                            inputMode="decimal"
                            autoComplete="off"
                            value={a.porcentaje}
                            onChange={(ev) => cambiarPorcentaje(a.servicio, ev.target.value)}
                            className={`min-h-11 w-24 rounded-lg border bg-white px-3 text-lg focus:border-[#b5368f] focus:outline-none ${
                              erroresFila[a.servicio] ? "border-red-400" : "border-[#e6b8d4]"
                            }`}
                          />
                          <span className="text-gray-600">%</span>
                        </span>
                        {erroresFila[a.servicio] ? (
                          <p className="mt-1 text-sm text-red-700">{erroresFila[a.servicio]}</p>
                        ) : (
                          filas[a.servicio]?.aviso && <p className="mt-1 text-sm text-amber-700">{filas[a.servicio].aviso}</p>
                        )}
                      </td>
                      <td className="py-2 text-right">
                        <button
                          type="button"
                          onClick={() => quitarServicio(a.servicio)}
                          aria-label={`Quitar ${a.nombre}`}
                          className="inline-flex min-h-11 cursor-pointer items-center gap-1 rounded-lg px-3 text-red-700 transition hover:bg-red-50"
                        >
                          <Trash2 size={18} aria-hidden="true" /> <span className="hidden sm:inline">Quitar</span>
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {errorServicios && <p className="mt-2 text-sm text-red-700" role="alert">{errorServicios}</p>}
          </fieldset>

          {/* Horario de trabajo: la agenda no deja agendar fuera de él ni en el desayuno */}
          <fieldset className="mb-4 min-w-0 rounded-2xl border border-[#e6b8d4] bg-[#fbeef6] p-4">
            <legend className="rounded-full bg-[#b5368f] px-3 py-0.5 text-base font-semibold text-white">Horario de trabajo</legend>
            <p className="mb-3 text-sm text-[#9c2d7b]">
              Igual todos los días. En la agenda, el desayuno y las horas fuera del horario quedan bloqueados.
              Si lo dejas vacío, se puede agendar en todo el horario del local.
            </p>
            <div className="grid gap-x-4 sm:grid-cols-2">
              {CAMPOS_HORARIO.map(([campo, etiqueta]) => (
                <Campo key={campo} id={campo} etiqueta={etiqueta} error={errores.horario?.[campo]}>
                  <SelectorHora
                    id={campo}
                    valor={horario[campo]}
                    onCambiar={(valor) => setHorario({ ...horario, [campo]: valor })}
                    vacio={campo.startsWith("desayuno") ? "Sin desayuno" : "Elige la hora"}
                    className={`${ESTILO_CAMPO} ${errores.horario?.[campo] ? "border-red-400" : "border-[#e6b8d4]"}`}
                  />
                </Campo>
              ))}
            </div>
            {Object.values(horario).some(Boolean) && (
              <button
                type="button"
                onClick={() => setHorario(HORARIO_VACIO)}
                className="min-h-11 cursor-pointer rounded-lg px-2 text-sm text-[#b5368f] hover:underline"
              >
                Quitar horario
              </button>
            )}
            {typeof errores.horario === "string" || Array.isArray(errores.horario) ? (
              <p className="mt-1 text-sm text-red-700">{textoError(errores.horario)}</p>
            ) : null}
          </fieldset>

          {esNueva && (
            <Campo
              id="clave"
              etiqueta="Clave inicial"
              error={errores.clave}
              ayuda="Con esta clave la especialista entra al sistema (por ejemplo, para marcar su asistencia)."
            >
              <input
                id="clave"
                type="password"
                autoComplete="new-password"
                value={datos.clave}
                onChange={cambiar("clave")}
                className={`${ESTILO_CAMPO} ${borde("clave")}`}
              />
            </Campo>
          )}

          <div className="mt-6 flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={guardando}
              className="h-11 cursor-pointer rounded-lg bg-[#b5368f] px-6 text-base font-semibold text-white shadow-md shadow-[#b5368f]/30 transition hover:bg-[#9c2d7b] disabled:cursor-wait disabled:opacity-60"
            >
              {guardando ? "Guardando…" : "Guardar"}
            </button>
            <button
              type="button"
              onClick={onCancelar}
              className="flex h-11 cursor-pointer items-center rounded-lg border border-[#b5368f] bg-white px-6 text-base font-semibold text-[#b5368f] transition hover:bg-[#f7e3f1]"
            >
              Cancelar
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

// Páginas /especialistas/nueva y /especialistas/:id/editar (desde el listado se abre la ventana)
export function FormEspecialista() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const esNueva = !id;
  useTitulo(esNueva ? "Nueva especialista" : "Editar especialista");
  const volver = (mensaje) => navigate("/especialistas", mensaje ? { state: { mensaje } } : undefined);
  return (
    <Sidebar>
      <div className="mx-auto max-w-3xl">
        <p className="text-base text-gray-600">
          <Link to="/especialistas" className="text-[#b5368f] hover:underline">Especialistas</Link> ›{" "}
          {esNueva ? "Nueva especialista" : "Editar especialista"}
        </p>
        <h1 className="mb-6 mt-1 text-3xl font-bold text-[#a8238f]">
          {esNueva ? "Nueva especialista" : "Editar especialista"}
        </h1>
        <section className="rounded-3xl border border-[#e6b8d4] bg-[#f7e3f1] p-4 shadow-lg shadow-[#b5368f]/15 sm:p-6">
          <div className="rounded-2xl border border-[#e6b8d4] bg-white p-6 shadow-sm shadow-[#b5368f]/10">
            <PanelFormEspecialista
              key={id ?? "nueva"}
              id={id}
              localInicial={params.get("local") ?? ""}
              onGuardado={volver}
              onCancelar={() => volver()}
            />
          </div>
        </section>
      </div>
    </Sidebar>
  );
}
