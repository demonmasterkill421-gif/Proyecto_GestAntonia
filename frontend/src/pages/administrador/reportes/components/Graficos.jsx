import { ChartNoAxesColumnIncreasing, Scissors } from 'lucide-react';
import { formatoCLP } from '../services/reportesApi.js';

// H01: con más de un mes de datos las etiquetas no caben bajo cada barra.
// Se muestra una etiqueta cada cierto número de días (máximo 15) y con día/mes.
const MAX_ETIQUETAS = 15;

export function GraficoGanancias({ data }) {
  const max = Math.max(1, ...data.map((d) => d.ganancias));
  const largo = data.length > 31;
  const paso = Math.ceil(data.length / MAX_ETIQUETAS);
  return (
    <section className="report-panel chart-panel" aria-labelledby="ganancias-heading">
      <div className="chart-heading">
        <div className="chart-heading-icon" aria-hidden="true">
          <ChartNoAxesColumnIncreasing size={23} strokeWidth={2.3} />
        </div>
        <div className="chart-heading-copy">
          <h2 id="ganancias-heading" >Ganancias por día</h2>
          <p className="panel-description">Total diario del período seleccionado</p>
        </div>
      </div>
      {data.length ? (
        <div className="bar-chart" role="img" aria-label="Gráfico de barras con ganancias por cada día"
          style={largo ? { gap: 2 } : undefined}>
          {data.map((dia, i) => {
            const altura = Math.max(7, Math.round((dia.ganancias / max) * 100));
            const [, mes, diaMes] = dia.fecha.split('-');
            const mostrar = !largo || i % paso === 0;
            const etiqueta = largo ? `${Number(diaMes)}/${Number(mes)}` : Number(diaMes);
            return (
              <div className="bar-slot" key={dia.fecha} title={`${dia.fecha}: ${formatoCLP(dia.ganancias)}`}>
                <div className="bar-track">
                  <div className="bar-total" style={{ height: `${altura}%` }}>
                    <div className="bar-highlight" />
                    <div className="bar-light" />
                  </div>
                </div>
                <span className="bar-tick" style={largo ? { whiteSpace: 'nowrap' } : undefined}>
                  {mostrar ? etiqueta : '\u00a0'}
                </span>
              </div>
            );
          })}
        </div>
      ) : <div className="panel-empty">No hay servicios o ventas registradas para ese período.</div>}
    </section>
  );
}

export function GraficoServicios({ data }) {
  return (
    <section className="report-panel service-panel" aria-labelledby="servicios-heading">
      <div className="chart-heading">
        <div className="chart-heading-icon" aria-hidden="true">
          <Scissors size={23} strokeWidth={2.3} />
        </div>
        <div className="chart-heading-copy">
          <h2 id="servicios-heading" >Servicios realizados</h2>
          <p className="panel-description">Distribución de los servicios más solicitados</p>
        </div>
      </div>
      {data.length ? (
        <div className="services-list">
          {data.map((servicio) => (
            <div className="service-item" key={servicio.nombre}>
              <span className="service-title">{servicio.nombre}</span>
              <div className="service-track">
                <span  style={{ width: `${servicio.porcentaje}%` }} />
              </div>
              <span className="service-percent">{servicio.porcentaje}%</span>
            </div>
          ))}
        </div>
      ) : <div className="panel-empty">No hay servicios o ventas registradas para ese período.</div>}
    </section>
  );
}
