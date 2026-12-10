import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { DatabaseBackup, HardDriveDownload, RotateCcw, ShieldAlert, X } from "lucide-react";

import { Sidebar } from "../../../components/Sidebar";
import { Boton } from "../../../components/Boton";
import { useTitulo } from "../../../hooks/useTitulo";
import { crearRespaldo, listarRespaldos, restaurarUltimo } from "../../../api/respaldos.api";

const ETIQUETA_TIPO = {
  manual: "Manual",
  auto: "Automático (24 h)",
  previo: "Previo a restaurar",
};

const COLOR_TIPO = {
  manual: "bg-[#f7e3f1] text-[#9c2d7b]",
  auto: "bg-emerald-100 text-emerald-700",
  previo: "bg-amber-100 text-amber-700",
};

const mensajeError = (err) => {
  const d = err?.response?.data;
  if (!d) return "No hay conexión con el servidor.";
  if (typeof d === "string") return `El servidor no respondió correctamente (error ${err.response.status}).`;
  return d.detail ?? "Ocurrió un error.";
};

function formatoFechaHora(iso) {
  if (!iso) return "—";
  const f = new Date(iso);
  if (Number.isNaN(f.getTime())) return iso;
  const dia = String(f.getDate()).padStart(2, "0");
  const mes = String(f.getMonth() + 1).padStart(2, "0");
  const hora = String(f.getHours()).padStart(2, "0");
  const min = String(f.getMinutes()).padStart(2, "0");
  return `${dia}/${mes}/${f.getFullYear()} ${hora}:${min}`;
}

export function Respaldos() {
  useTitulo("Respaldos");

  const [respaldos, setRespaldos] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [creando, setCreando] = useState(false);
  const [restaurando, setRestaurando] = useState(false);
  const [confirmando, setConfirmando] = useState(false);
  const [textoConfirmacion, setTextoConfirmacion] = useState("");

  const cargar = async () => {
    setCargando(true);
    try {
      setRespaldos(await listarRespaldos());
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setCargando(false);
    }
  };

  useEffect(() => {
    cargar();
  }, []);

  const ultimoRestaurable = respaldos.find((r) => r.tipo === "manual" || r.tipo === "auto");

  const onCrear = async () => {
    setCreando(true);
    try {
      await crearRespaldo();
      toast.success("Respaldo creado correctamente.");
      await cargar();
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setCreando(false);
    }
  };

  const onRestaurar = async () => {
    setRestaurando(true);
    try {
      const datos = await restaurarUltimo();
      toast.success(`Base de datos restaurada (${datos.restaurado}).`);
      cerrarModal();
      await cargar();
    } catch (err) {
      toast.error(mensajeError(err));
    } finally {
      setRestaurando(false);
    }
  };

  const cerrarModal = () => {
    setConfirmando(false);
    setTextoConfirmacion("");
  };

  return (
    <Sidebar fondo="bg-[#f1cfe4]">
      <div className="mx-auto max-w-4xl">
        <header className="mt-2 flex items-center gap-3">
          <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#d61f9a] to-[#a8238f] text-white shadow-md">
            <DatabaseBackup className="h-6 w-6" />
          </span>
          <div>
            <h1 className="text-2xl font-bold text-[#1f1218] sm:text-3xl">Respaldos</h1>
            <p className="text-sm text-[#6b4a5e] sm:text-base">
              Copias de seguridad de toda la información del sistema.
            </p>
          </div>
        </header>

        {/* Acciones */}
        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          <div className="rounded-3xl border border-[#e6b8d4] bg-white p-5 shadow-sm">
            <div className="flex items-center gap-2 text-[#1f1218]">
              <HardDriveDownload className="h-5 w-5 text-[#b5368f]" />
              <h2 className="text-lg font-bold">Crear un respaldo</h2>
            </div>
            <p className="mt-1 text-sm text-gray-600">
              Guarda ahora una copia del estado actual. Además, el sistema crea una copia automática
              cada 24 horas.
            </p>
            <Boton className="mt-4 w-full" onClick={onCrear} disabled={creando}>
              <HardDriveDownload className="h-5 w-5" />
              {creando ? "Creando respaldo…" : "Crear respaldo ahora"}
            </Boton>
          </div>

          <div className="rounded-3xl border border-amber-200 bg-amber-50 p-5 shadow-sm">
            <div className="flex items-center gap-2 text-amber-800">
              <RotateCcw className="h-5 w-5" />
              <h2 className="text-lg font-bold">Restaurar</h2>
            </div>
            <p className="mt-1 text-sm text-amber-800/90">
              Vuelve al <strong>último respaldo</strong>. Reemplaza los datos actuales; antes se guarda
              una copia de seguridad por si acaso.
            </p>
            <Boton
              variante="secundario"
              className="mt-4 w-full !border-amber-500 !text-amber-700 hover:!bg-amber-100"
              onClick={() => setConfirmando(true)}
              disabled={!ultimoRestaurable}
            >
              <RotateCcw className="h-5 w-5" />
              {ultimoRestaurable ? "Restaurar último respaldo" : "Aún no hay respaldos"}
            </Boton>
            {ultimoRestaurable && (
              <p className="mt-2 text-xs text-amber-700">
                Último: {formatoFechaHora(ultimoRestaurable.creado)} ({ultimoRestaurable.tamano_texto})
              </p>
            )}
          </div>
        </div>

        {/* Lista */}
        <div className="mt-6 overflow-hidden rounded-3xl border border-[#e6b8d4] bg-white shadow-sm">
          <div className="border-b border-[#f0dced] px-5 py-3">
            <h2 className="text-lg font-bold text-[#1f1218]">Historial de respaldos</h2>
          </div>

          {cargando ? (
            <p className="px-5 py-8 text-center text-gray-500">Cargando…</p>
          ) : respaldos.length === 0 ? (
            <p className="px-5 py-8 text-center text-gray-500">Todavía no hay respaldos.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-[#faf1f8] text-[#6b4a5e]">
                  <tr>
                    <th className="px-5 py-3 font-semibold">Fecha y hora</th>
                    <th className="px-5 py-3 font-semibold">Tipo</th>
                    <th className="px-5 py-3 font-semibold">Tamaño</th>
                  </tr>
                </thead>
                <tbody>
                  {respaldos.map((r) => (
                    <tr key={r.nombre} className="border-t border-[#f3e6f0]">
                      <td className="px-5 py-3 text-[#1f1218]">{formatoFechaHora(r.creado)}</td>
                      <td className="px-5 py-3">
                        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${COLOR_TIPO[r.tipo] ?? "bg-gray-100 text-gray-600"}`}>
                          {ETIQUETA_TIPO[r.tipo] ?? r.tipo}
                        </span>
                      </td>
                      <td className="px-5 py-3 text-gray-600">{r.tamano_texto}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Modal de confirmación de restauración */}
      {confirmando && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <div className="flex items-start gap-3">
              <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-amber-100 text-amber-600">
                <ShieldAlert className="h-6 w-6" />
              </span>
              <div className="flex-1">
                <h3 className="text-lg font-bold text-[#1f1218]">Restaurar la base de datos</h3>
                <p className="mt-1 text-sm text-gray-600">
                  Esto reemplaza <strong>todos los datos actuales</strong> por los del último respaldo
                  {ultimoRestaurable ? ` (${formatoFechaHora(ultimoRestaurable.creado)})` : ""}. No se puede
                  deshacer, aunque antes se guarda una copia de seguridad del estado actual.
                </p>
              </div>
              <button type="button" onClick={cerrarModal} className="text-gray-400 hover:text-gray-600" aria-label="Cerrar">
                <X className="h-5 w-5" />
              </button>
            </div>

            <label className="mt-4 block text-sm font-medium text-gray-700">
              Para continuar, escriba <span className="font-bold text-amber-700">RESTAURAR</span>:
              <input
                type="text"
                value={textoConfirmacion}
                onChange={(e) => setTextoConfirmacion(e.target.value)}
                className="mt-1 w-full rounded-lg border border-gray-300 px-3 py-2 outline-none focus:border-[#b5368f]"
                placeholder="RESTAURAR"
                autoFocus
              />
            </label>

            <div className="mt-5 flex justify-end gap-3">
              <Boton variante="neutro" onClick={cerrarModal} disabled={restaurando}>
                Cancelar
              </Boton>
              <Boton
                className="!bg-amber-600 hover:!bg-amber-700"
                onClick={onRestaurar}
                disabled={restaurando || textoConfirmacion.trim().toUpperCase() !== "RESTAURAR"}
              >
                {restaurando ? "Restaurando…" : "Sí, restaurar"}
              </Boton>
            </div>
          </div>
        </div>
      )}
    </Sidebar>
  );
}
