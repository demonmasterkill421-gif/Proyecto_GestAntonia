// Límites del campo de fecha: desde el bloque de 30 minutos en curso hasta un año más
// (el servidor revisa lo mismo; aquí solo se evita elegir fechas imposibles en el calendario).
function aCampoFecha(fecha) {
  const d = new Date(fecha.getTime() - fecha.getTimezoneOffset() * 60000);
  return d.toISOString().slice(0, 16);
}
export function limitesDeFecha() {
  const ahora = new Date();
  const bloque = new Date(ahora);
  bloque.setMinutes(ahora.getMinutes() < 30 ? 0 : 30, 0, 0);
  const max = new Date(ahora);
  max.setFullYear(max.getFullYear() + 1);
  return { min: aCampoFecha(bloque), max: aCampoFecha(max) };
}

// "06:00", "06:30", … "23:00"
export function horasCada30(desde = "06:00", hasta = "23:00") {
  const aMin = (t) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));
  const lista = [];
  for (let m = aMin(desde); m <= aMin(hasta); m += 30) {
    lista.push(`${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);
  }
  return lista;
}
