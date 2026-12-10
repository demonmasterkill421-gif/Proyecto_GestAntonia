import { useCallback, useEffect, useState } from "react";
import toast from "react-hot-toast";
import { AlertTriangle, CheckCircle2, DatabaseBackup, Download, Eye, EyeOff, History, Plus, X } from "lucide-react";
import { Sidebar } from "../../../components/Sidebar";
import { useTitulo } from "../../../hooks/useTitulo";
import { erroresDe } from "../../../api/gestionUsuarios.api";
import { crearRespaldo, descargarRespaldo, estadoRespaldos, restaurarRespaldo } from "../../../api/respaldos.api";
import { descargar } from "../../../utils/carpetas";

// Copias de seguridad de la base de datos: la administradora crea una cuando quiera, el servidor hace una
// automática cada 24 horas y se puede volver a la última copia (pidiendo de nuevo la contraseña).

const campo =
  "h-12 w-full rounded-lg border border-[#e6b8d4] bg-white px-3 text-base text-[#1f1218] focus:border-[#b5368f] focus:outline-none focus:ring-2 focus:ring-[#b5368f]/30";
const etiqueta = "mb-1 block text-sm font-semibold text-[#1f1218]";
const PALABRA = "RESTAURAR";

const fecha = (iso) =>
  iso ? new Date(iso).toLocaleString("es-CL", { dateStyle: "medium", timeStyle: "short" }) : "—";

function hace(iso) {
  if (!iso) return "";
  const minutos = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutos < 60) return minutos <= 1 ? "hace un momento" : `hace ${minutos} minutos`;
  const horas = Math.round(minutos / 60);
  if (horas < 48) return horas === 1 ? "hace 1 hora" : `hace ${horas} horas`;
  return `hace ${Math.round(horas / 24)} días`;
}

const tamano = (bytes) =>
  bytes >= 1048576 ? `${(bytes / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;

const COLOR_TIPO = {
  manual: "bg-[#f7e3f1] text-[#9c2d7b]",
  automatico: "bg-blue-100 text-blue-800",
  seguridad: "bg-amber-100 text-amber-800",
};

function ModalRestaurar({ respaldo, onCerrar, onListo }) {
  const [clave, setClave] = useState("");
  const [verClave, setVerClave] = useState(false);
  const [palabra, setPalabra] = useState("");
  const [errores, setErrores] = useState({});
  const [restaurando, setRestaurando] = useState(false);
  const listo = palabra.trim().toUpperCase() === PALABRA && clave.length > 0;

  useEffect(() => {
    const alPresionar = (e) => e.key === "Escape" && !restaurando && onCerrar();
    document.addEventListener("keydown", alPresionar);
    return () => document.removeEventListener("keydown", alPresionar);
  }, [restaurando, onCerrar]);

  const restaurar = async (e) => {
    e.preventDefault();
    if (!listo || restaurando) return;
    setRestaurando(true);
    setErrores({});
    try {
      const { data } = await restaurarRespaldo(clave, respaldo.nombre);
      toast.success(`Base restaurada a la copia del ${fecha(data.restaurado.fecha)}`);
      onListo();
    } catch (err) {
      setErrores(erroresDe(err, true));
    } finally {
      setRestaurando(false);
    }
  };

  const error = (nombre) => errores[nombre] && <p className="mt-1 text-sm font-medium text-red-700">{errores[nombre]}</p>;

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center bg-black/40 sm:items-center sm:p-6" onClick={() => !restaurando && onCerrar()}>
      <form
        onSubmit={restaurar}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-restaurar"
        className="flex max-h-[92vh] w-full flex-col rounded-t-3xl bg-white shadow-2xl sm:max-w-lg sm:rounded-3xl"
      >
        <div className="flex items-center gap-3 border-b border-[#f0cfe3] px-6 py-5">
          <h2 id="titulo-restaurar" className="text-2xl font-bold text-[#1f1218]">Restaurar copia</h2>
          <button type="button" onClick={onCerrar} disabled={restaurando} aria-label="Cerrar" className="ml-auto cursor-pointer rounded-full p-2 hover:bg-[#f7e3f1]">
            <X size={24} />
          </button>
        </div>

        <div className="grid gap-4 overflow-y-auto px-6 py-5">
          <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-red-900">
            <p className="flex items-center gap-2 font-semibold"><AlertTriangle size={20} /> Todos los datos volverán al {fecha(respaldo.fecha)}</p>
            <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
              <li>Se pierde lo registrado después: ventas, asistencias, reservas, precios, locales y usuarios.</li>
              <li>Las contraseñas también vuelven a las que había en esa fecha.</li>
              <li>Antes de restaurar se guarda una copia del estado actual («Antes de restaurar») para poder deshacerlo.</li>
            </ul>
          </div>
          <div>
            <label htmlFor="r-clave" className={etiqueta}>Tu contraseña *</label>
            <div className="relative">
              <input id="r-clave" type={verClave ? "text" : "password"} value={clave} autoFocus autoComplete="current-password"
                onChange={(e) => { setClave(e.target.value); setErrores({ ...errores, clave: undefined }); }} className={`${campo} pr-12`} />
              <button type="button" onClick={() => setVerClave((v) => !v)} aria-label={verClave ? "Ocultar contraseña" : "Mostrar contraseña"}
                className="absolute right-3 top-1/2 -translate-y-1/2 cursor-pointer text-[#b5368f]">
                {verClave ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </div>
            {error("clave")}
          </div>
          <div>
            <label htmlFor="r-palabra" className={etiqueta}>Escribe {PALABRA} para confirmar *</label>
            <input id="r-palabra" value={palabra} autoComplete="off" onChange={(e) => setPalabra(e.target.value)} className={campo} />
            {error("confirmacion")}
          </div>
          {errores.general && <p role="alert" className="text-base font-medium text-red-700">{errores.general}</p>}
        </div>

        <div className="flex justify-end gap-3 border-t border-[#f0cfe3] px-6 py-4">
          <button type="button" onClick={onCerrar} disabled={restaurando}
            className="h-12 cursor-pointer rounded-lg border border-gray-300 bg-white px-5 font-semibold text-gray-700 hover:bg-gray-50">
            Cancelar
          </button>
          <button type="submit" disabled={!listo || restaurando}
            className="h-12 cursor-pointer rounded-lg bg-red-700 px-6 font-semibold text-white hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-50">
            {restaurando ? "Restaurando..." : "Restaurar"}
          </button>
        </div>
      </form>
    </div>
  );
}

export function Respaldos() {
  useTitulo("Respaldos");
  const [estado, setEstado] = useState(null);
  const [error, setError] = useState("");
  const [creando, setCreando] = useState(false);
  const [bajando, setBajando] = useState(null);
  const [aRestaurar, setARestaurar] = useState(null);

  const cargar = useCallback(
    () =>
      estadoRespaldos()
        .then(({ data }) => { setEstado(data); setError(""); })
        .catch((err) => setError(erroresDe(err))),
    []
  );

  useEffect(() => { cargar(); }, [cargar]);

  const crear = async () => {
    setCreando(true);
    try {
      const { data } = await crearRespaldo();
      toast.success(`Respaldo creado (${tamano(data.bytes)})`);
      await cargar();
    } catch (err) {
      toast.error(erroresDe(err));
    } finally {
      setCreando(false);
    }
  };

  const bajar = async (r) => {
    setBajando(r.nombre);
    try {
      const { data } = await descargarRespaldo(r.nombre);
      descargar(data, r.nombre);
    } catch (err) {
      toast.error(err?.response?.status === 404 ? "Esa copia ya no existe." : "No se pudo descargar la copia.");
    } finally {
      setBajando(null);
    }
  };

  const respaldos = estado?.respaldos ?? [];
  const ultima = respaldos.find((r) => r.origen !== "seguridad");
  const disponible = estado?.disponible;

  return (
    <Sidebar mostrarSelectorSucursal={false}>
      <div className="mb-2 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-3 text-3xl font-bold text-[#1f1218] sm:text-4xl">
            <DatabaseBackup className="text-[#b5368f]" size={32} /> Respaldos
          </h1>
          <p className="mt-1 text-base text-gray-600">
            Copias de seguridad de toda la información del sistema. El servidor guarda una automáticamente cada 24 horas.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={() => ultima && setARestaurar(ultima)} disabled={!disponible || !ultima}
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg border-2 border-red-700 bg-white px-5 text-lg font-semibold text-red-700 hover:bg-red-50 disabled:cursor-not-allowed disabled:opacity-50">
            <History size={20} /> Restaurar la última copia
          </button>
          <button type="button" onClick={crear} disabled={!disponible || creando}
            className="flex min-h-11 cursor-pointer items-center gap-2 rounded-lg bg-[#b5368f] px-5 text-lg font-semibold text-white hover:bg-[#9c2d7b] disabled:cursor-not-allowed disabled:opacity-50">
            <Plus size={20} /> {creando ? "Creando respaldo..." : "Crear respaldo ahora"}
          </button>
        </div>
      </div>

      {error && <p role="alert" className="my-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-red-700">{error}</p>}
      {estado && !disponible && (
        <p role="alert" className="my-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-amber-900">{estado.motivo}</p>
      )}

      {!estado && !error ? (
        <p className="mt-4 text-gray-600">Cargando respaldos…</p>
      ) : estado && (
        <>
          <div className="mt-5 grid gap-4 sm:grid-cols-2">
            <div className={`flex items-start gap-3 rounded-xl border p-4 ${estado.automatico_al_dia ? "border-green-200 bg-green-50" : "border-amber-200 bg-amber-50"}`}>
              {estado.automatico_al_dia
                ? <CheckCircle2 className="mt-0.5 shrink-0 text-green-700" size={22} />
                : <AlertTriangle className="mt-0.5 shrink-0 text-amber-700" size={22} />}
              <div>
                <p className="font-semibold text-[#1f1218]">Copia automática</p>
                <p className="text-sm text-gray-700">
                  {estado.automatico_al_dia
                    ? `Al día: la última fue ${hace(estado.ultimo_automatico)} (${fecha(estado.ultimo_automatico)}).`
                    : estado.ultimo_automatico
                      ? `La última fue ${hace(estado.ultimo_automatico)}. Revisa que la tarea diaria del servidor esté activa.`
                      : "Todavía no hay copias automáticas. Revisa que la tarea diaria del servidor esté activa."}
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3 rounded-xl border border-gray-200 bg-white p-4">
              <DatabaseBackup className="mt-0.5 shrink-0 text-[#b5368f]" size={22} />
              <div>
                <p className="font-semibold text-[#1f1218]">Última copia</p>
                <p className="text-sm text-gray-700">
                  {ultima ? `${fecha(ultima.fecha)} · ${ultima.origen_nombre.toLowerCase()} · ${tamano(ultima.bytes)}` : "Aún no hay copias."}
                </p>
              </div>
            </div>
          </div>

          <div className="mt-5 overflow-x-auto rounded-xl border border-gray-200 bg-white">
            <table className="w-full min-w-[720px] text-left">
              <thead className="bg-[#f7e3f1] text-[#1f1218]">
                <tr>
                  {["Fecha", "Tipo", "Creada por", "Tamaño", "Acciones"].map((t) => <th key={t} className="px-4 py-3 font-semibold">{t}</th>)}
                </tr>
              </thead>
              <tbody>
                {respaldos.map((r) => (
                  <tr key={r.nombre} className="border-t border-gray-200">
                    <td className="px-4 py-3">
                      <span className="font-medium">{fecha(r.fecha)}</span>
                      <span className="block text-sm text-gray-500">{hace(r.fecha)}</span>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`whitespace-nowrap rounded-full px-3 py-1 text-sm font-medium ${COLOR_TIPO[r.origen]}`}>{r.origen_nombre}</span>
                    </td>
                    <td className="px-4 py-3">{r.creado_por || "—"}</td>
                    <td className="px-4 py-3">{tamano(r.bytes)}</td>
                    <td className="px-4 py-3">
                      <div className="flex gap-2">
                        <button type="button" onClick={() => bajar(r)} disabled={bajando === r.nombre}
                          className="flex min-h-11 cursor-pointer items-center gap-1 rounded-lg border border-gray-300 px-3 hover:bg-[#f7e3f1] disabled:opacity-60">
                          <Download size={16} /> {bajando === r.nombre ? "Bajando..." : "Descargar"}
                        </button>
                        <button type="button" onClick={() => setARestaurar(r)} disabled={!disponible}
                          className="flex min-h-11 cursor-pointer items-center gap-1 rounded-lg border border-gray-300 px-3 text-red-700 hover:bg-red-50 disabled:opacity-60">
                          <History size={16} /> Restaurar
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
                {respaldos.length === 0 && <tr><td colSpan="5" className="px-4 py-6 text-center text-gray-500">Aún no hay copias.</td></tr>}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-sm text-gray-500">
            Se guardan las últimas 14 copias automáticas, 20 manuales y 5 «antes de restaurar». Descarga una copia de vez en
            cuando y guárdala fuera del servidor: contiene datos de clientas y trabajadoras, no la compartas.
          </p>
        </>
      )}

      {aRestaurar && (
        <ModalRestaurar
          respaldo={aRestaurar}
          onCerrar={() => setARestaurar(null)}
          onListo={() => { setARestaurar(null); cargar(); }}
        />
      )}
    </Sidebar>
  );
}
