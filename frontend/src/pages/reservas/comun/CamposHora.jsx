// Selectores de fecha y hora más cómodos que el reloj del navegador (que mostraba AM/PM y minuto a minuto):
// la hora se elige de una lista de bloques de 30 minutos en formato de 24 horas (09:00, 09:30, …).
import { horasCada30, limitesDeFecha } from "./fechas";

// Una hora (para el horario de la especialista). valor "" = sin definir.
export function SelectorHora({ id, valor, onCambiar, className, vacio = "Sin definir", desde, hasta }) {
  const opciones = horasCada30(desde, hasta);
  if (valor && !opciones.includes(valor)) opciones.push(valor); // horarios antiguos con otros minutos
  opciones.sort();
  return (
    <select id={id} value={valor} onChange={(e) => onCambiar(e.target.value)} className={className}>
      <option value="">{vacio}</option>
      {opciones.map((h) => (
        <option key={h} value={h}>{h}</option>
      ))}
    </select>
  );
}

// Fecha + hora de una reserva. valor y onCambiar usan "AAAA-MM-DDTHH:MM" (igual que antes).
// La fecha va desde hoy hasta un año más; las horas que ya pasaron hoy aparecen deshabilitadas.
export function CampoFechaHora({ id, valor, onCambiar, className }) {
  const { min, max } = limitesDeFecha();
  const fecha = valor ? valor.slice(0, 10) : "";
  const hora = valor ? valor.slice(11, 16) : "";
  const opciones = horasCada30("08:00", "21:00");
  if (hora && !opciones.includes(hora)) { opciones.push(hora); opciones.sort(); }
  const esHoy = fecha === min.slice(0, 10);
  const yaPaso = (h) => esHoy && h < min.slice(11, 16);

  const cambiar = (nuevaFecha, nuevaHora) => {
    if (!nuevaFecha) return onCambiar("");
    onCambiar(`${nuevaFecha}T${nuevaHora || ""}`);
  };

  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <input
        id={id}
        type="date"
        aria-label="Fecha"
        min={min.slice(0, 10)}
        max={max.slice(0, 10)}
        value={fecha}
        onChange={(e) => cambiar(e.target.value, hora)}
        className={className}
      />
      <select
        id={`${id}-hora`}
        aria-label="Hora"
        value={hora}
        onChange={(e) => cambiar(fecha || min.slice(0, 10), e.target.value)}
        className={className}
      >
        <option value="">Elige la hora</option>
        {opciones.map((h) => (
          <option key={h} value={h} disabled={yaPaso(h)}>
            {h}{yaPaso(h) ? " (ya pasó)" : ""}
          </option>
        ))}
      </select>
    </div>
  );
}
