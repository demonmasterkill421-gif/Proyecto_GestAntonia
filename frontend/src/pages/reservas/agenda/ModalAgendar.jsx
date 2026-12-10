// Ventana «Agendar»: se abre sobre la agenda (que sigue visible de fondo) con los dos pasos
// del agendamiento: 1) buscar o registrar a la clienta y 2) completar la nueva reserva.
import { useState } from "react";
import { ModalReservas } from "../comun/ModalReservas";
import { PanelBuscarCliente } from "../clientes/BuscarCliente";
import { FormNuevaReserva } from "../reserva/NuevaReserva";

// "2026-12-02T12:00" -> "miércoles 2 de diciembre, 12:00"
function textoInicio(inicio) {
  if (!inicio) return "";
  const d = new Date(inicio);
  const dia = d.toLocaleDateString("es-CL", { weekday: "long", day: "numeric", month: "long" });
  const hora = d.toLocaleTimeString("es-CL", { hour: "2-digit", minute: "2-digit" });
  return `${dia}, ${hora}`;
}

export function ModalAgendar({ especialista = "", nombreEspecialista = "", inicio = "", onCerrar, onCreada }) {
  const [clienteId, setClienteId] = useState(null);
  const detalle = [nombreEspecialista, textoInicio(inicio)].filter(Boolean).join(" · ");
  const paso = clienteId ? "Paso 2 de 2: datos de la reserva" : "Paso 1 de 2: buscar o registrar a la clienta";

  return (
    <ModalReservas titulo="Nueva reserva" subtitulo={detalle ? `${paso} · ${detalle}` : paso} onCerrar={onCerrar}>
      {clienteId ? (
        <FormNuevaReserva
          clienteId={clienteId}
          especialistaInicial={especialista ? String(especialista) : ""}
          inicioInicial={inicio}
          onCreada={onCreada}
          onCambiarCliente={() => setClienteId(null)}
        />
      ) : (
        <PanelBuscarCliente onElegir={setClienteId} />
      )}
    </ModalReservas>
  );
}
