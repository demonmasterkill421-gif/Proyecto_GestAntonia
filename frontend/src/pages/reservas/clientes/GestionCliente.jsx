// Corregir o eliminar los datos de una clienta (ley 21.719: derechos de rectificación y supresión · Edson).
// Recepción y administración corrigen nombre y teléfono. Solo la administradora elimina los datos:
// se borran nombre, teléfono y observación, y sus reservas pasadas quedan sin datos personales.
import { useState } from "react";
import toast from "react-hot-toast";
import { Pencil, Trash2 } from "lucide-react";
import { useAuth } from "../../../auth/AuthContext";
import { editarCliente, eliminarDatosCliente } from "../../../api/reservas.api";
import { BOTON_PELIGRO, BOTON_PRIMARIO, BOTON_SECUNDARIO, CAMPO, ETIQUETA, TEXTO_ERROR } from "../comun/estilos";

// La API responde { campo: ["mensaje"] } o { detail: "mensaje" }
const primerMensaje = (valor) => (Array.isArray(valor) ? valor[0] : valor);
const mensajeDe = (error) =>
  primerMensaje(error.response?.data?.detail) || "No se pudo guardar. Revise su conexión e intente de nuevo.";

export function GestionCliente({ cliente, onActualizada, onEliminada }) {
  const { usuario } = useAuth();
  const esAdmin = usuario?.rol === "ADMIN";

  const [editando, setEditando] = useState(false);
  const [nombre, setNombre] = useState(cliente.nombre);
  const [telefono, setTelefono] = useState(cliente.telefono);
  const [errores, setErrores] = useState({});
  const [guardando, setGuardando] = useState(false);
  const [confirmar, setConfirmar] = useState(false);

  const abrirEdicion = () => {
    setNombre(cliente.nombre);
    setTelefono(cliente.telefono);
    setErrores({});
    setEditando(true);
  };

  const guardar = async (e) => {
    e.preventDefault();
    setGuardando(true);
    setErrores({});
    try {
      const { data } = await editarCliente(cliente.id, { nombre, telefono });
      toast.success("Datos de la clienta actualizados");
      setEditando(false);
      onActualizada(data);
    } catch (error) {
      if (error.response?.status === 400 && (error.response.data?.nombre || error.response.data?.telefono)) {
        setErrores(error.response.data);
      } else {
        toast.error(mensajeDe(error));
      }
    } finally {
      setGuardando(false);
    }
  };

  const eliminar = async () => {
    setGuardando(true);
    try {
      await eliminarDatosCliente(cliente.id);
      toast.success("Se eliminaron los datos de la clienta");
      setConfirmar(false);
      onEliminada();
    } catch (error) {
      toast.error(mensajeDe(error));
      setConfirmar(false);
    } finally {
      setGuardando(false);
    }
  };

  return (
    <div className="mb-4">
      {editando ? (
        <form onSubmit={guardar} noValidate className="rounded-2xl border border-[#e6b8d4] bg-white p-4">
          <h4 className="mb-3 text-lg font-bold text-[#1f1218]">Corregir datos de la clienta</h4>
          <div className="mb-3">
            <label htmlFor="editar-nombre" className={ETIQUETA}>Nombre completo</label>
            <input id="editar-nombre" value={nombre} onChange={(e) => setNombre(e.target.value)} className={CAMPO} />
            {errores.nombre && <p className={TEXTO_ERROR}>{primerMensaje(errores.nombre)}</p>}
          </div>
          <div className="mb-4">
            <label htmlFor="editar-telefono" className={ETIQUETA}>Teléfono</label>
            <input id="editar-telefono" type="tel" maxLength={20} value={telefono} onChange={(e) => setTelefono(e.target.value)} className={CAMPO} />
            {errores.telefono && <p className={TEXTO_ERROR}>{primerMensaje(errores.telefono)}</p>}
          </div>
          <div className="flex flex-wrap gap-3">
            <button
              type="submit"
              disabled={guardando}
              className={BOTON_PRIMARIO}
            >
              {guardando ? "Guardando…" : "Guardar cambios"}
            </button>
            <button
              type="button"
              onClick={() => setEditando(false)}
              className={BOTON_SECUNDARIO}
            >
              Cancelar
            </button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={abrirEdicion}
            className={BOTON_SECUNDARIO}
          >
            <Pencil size={18} aria-hidden="true" /> Corregir datos
          </button>
          {esAdmin && (
            <button
              type="button"
              onClick={() => setConfirmar(true)}
              className="inline-flex h-11 cursor-pointer items-center gap-2 rounded-lg border border-red-300 bg-white px-4 text-base font-semibold text-red-700 transition hover:bg-red-50"
            >
              <Trash2 size={18} aria-hidden="true" /> Eliminar sus datos
            </button>
          )}
        </div>
      )}

      {confirmar && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4 backdrop-blur-sm" role="dialog" aria-modal="true"
             aria-labelledby="titulo-eliminar">
          <div className="w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl">
            <h2 id="titulo-eliminar" className="mb-3 text-2xl font-bold text-[#1f1218]">
              ¿Eliminar los datos de {cliente.nombre}?
            </h2>
            <p className="mb-2 text-gray-700">
              Úselo solo si la clienta lo pidió (ley 21.719). Se borrarán su nombre, su teléfono y la observación.
            </p>
            <p className="mb-5 text-gray-700">
              Sus reservas pasadas se conservan sin datos personales. <strong>No se puede deshacer.</strong>
            </p>
            <div className="flex flex-wrap justify-end gap-3">
              <button
                type="button"
                onClick={() => setConfirmar(false)}
                className={BOTON_SECUNDARIO}
              >
                Cancelar
              </button>
              <button
                type="button"
                onClick={eliminar}
                disabled={guardando}
                className={BOTON_PELIGRO}
              >
                {guardando ? "Eliminando…" : "Sí, eliminar datos"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
