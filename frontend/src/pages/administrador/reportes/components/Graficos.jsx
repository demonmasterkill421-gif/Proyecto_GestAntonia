// ESTUDIO: gráficos hechos con HTML + CSS + React, no Chart.js.
import { ChartNoAxesColumnIncreasing, Scissors } from 'lucide-react';
import { formatoCLP } from '../services/reportesApi.js';
import '../mejorasDashboard.css';

// Escala legible con cuatro intervalos; no se inventan ingresos para días sin ventas.
export function escalaIngresos(data) {
  const max = Math.max(0, ...data.map(d => Number(d.ganancias) || 0));
  const bruto = Math.max(1, max / 4);
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const paso = ([1, 2, 2.5, 5, 10].find(n => n * potencia >= bruto) || 10) * potencia;
  return Math.max(4, Math.ceil(paso) * 4);
}

export function BarrasIngresos({ data = [], label = 'Ingresos diarios de ventas confirmadas' }) {
  if (!data.length) return <p className="ga-chart-empty">No hay datos en el período.</p>;
  const max = escalaIngresos(data);
  const ticks = [max, max * .75, max * .5, max * .25, 0];
  return (
    <div className="ga-income-chart" role="group" aria-label={label}>
      <div className="ga-income-legend"><span /> Ingresos diarios (CLP)</div>
      <div className="ga-income-layout">
        <div className="ga-income-axis" aria-hidden="true">
          {ticks.map((v, i) => <span key={i} style={{top: `${i * 25}%`}}>{formatoCLP(v)}</span>)}
        </div>
        <div className="ga-income-scroll" tabIndex={0} aria-label="Gráfico desplazable por fecha">
          <div className="ga-income-plot" style={{gridTemplateColumns: `repeat(${data.length}, minmax(88px, 1fr))`}}>
            <div className="ga-income-gridlines" aria-hidden="true">
              {ticks.map((_, i) => <span key={i} style={{top: `${i * 25}%`}} />)}
            </div>
            {data.map(dia => {
              const valor = Math.max(0, Number(dia.ganancias) || 0);
              const altura = valor / max * 100;
              const fecha = dia.fecha.slice(8, 10) + '/' + dia.fecha.slice(5, 7);
              return <div className="ga-income-day" key={dia.fecha} title={`${dia.fecha}: ${formatoCLP(valor)}`}>
                <div className="ga-income-track">
                  <div className="ga-income-bar" style={{height: `${altura}%`}} />
                  <span className="ga-income-value" style={{bottom: `${altura}%`}}>{formatoCLP(valor)}</span>
                </div>
                <span className="ga-income-date">{fecha}</span>
              </div>;
            })}
          </div>
        </div>
      </div>
      <p className="ga-income-note">Fecha de venta · Desliza horizontalmente para ver todos los días.</p>
    </div>
  );
}

export function GraficoGanancias({ data }) {
  return (
    <section className="report-panel chart-panel ga-income-panel" aria-labelledby="ganancias-heading">
      <div className="chart-heading">
        <div className="chart-heading-icon" aria-hidden="true"><ChartNoAxesColumnIncreasing size={23} strokeWidth={2.3} /></div>
        <div className="chart-heading-copy">
          <h2 id="ganancias-heading">Ganancias por día</h2>
          <p className="panel-description">Ingresos diarios de ventas confirmadas (CLP)</p>
        </div>
      </div>
      <BarrasIngresos data={data} />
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
                {/* El porcentaje que llega del backend define el ancho de la barra. */}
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
