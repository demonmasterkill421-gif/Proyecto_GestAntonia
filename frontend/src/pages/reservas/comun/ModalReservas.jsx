import { useEffect, useRef } from "react";
import { X } from "lucide-react";

// Ventana modal con el mismo diseño que las de Inventario y Asistencia: se abre sobre la pantalla,
// que sigue visible de fondo (oscurecida y difuminada). Se cierra con la X, con Escape o con onCerrar.
export function ModalReservas({ titulo, subtitulo, onCerrar, children, ancho = "max-w-2xl" }) {
  const ventana = useRef(null);

  // Abre la ventana al aparecer. No se cierra en la limpieza: en modo estricto React monta dos veces
  // y el evento «close» cerraría la ventana recién abierta; al desmontar, el navegador la quita sola.
  useEffect(() => {
    const modal = ventana.current;
    if (modal && !modal.open) modal.showModal();
  }, []);

  return (
    <dialog
      ref={ventana}
      onClose={onCerrar}
      onCancel={(e) => { e.preventDefault(); onCerrar(); }}
      aria-labelledby="titulo-modal-reservas"
      className={`fixed inset-0 m-auto max-h-[90vh] w-11/12 ${ancho} overflow-y-auto rounded-3xl bg-white p-0 text-[#1f1218] shadow-2xl backdrop:bg-black/40 backdrop:backdrop-blur-sm`}
    >
      <div className="sticky top-0 z-10 border-b border-[#f0cfe3] bg-white px-6 py-5">
        <div className="flex items-center gap-3">
          <h2 id="titulo-modal-reservas" className="text-2xl font-bold text-[#1f1218]">{titulo}</h2>
          <button
            type="button"
            onClick={onCerrar}
            aria-label="Cerrar"
            className="ml-auto cursor-pointer rounded-full p-2 text-[#1f1218] hover:bg-[#f7e3f1] hover:text-[#b5368f]"
          >
            <X size={24} />
          </button>
        </div>
        {subtitulo && <p className="mt-1 text-base text-[#9c2d7b]">{subtitulo}</p>}
      </div>
      <div className="p-6">{children}</div>
    </dialog>
  );
}
