import { useEffect, useRef, useState } from 'react';
import { X, FileText } from 'lucide-react';
import toast from 'react-hot-toast';
import { BarrasIngresos } from './Graficos.jsx';
import { descargarTrabajadorPDF, obtenerTrabajador, formatoCLP, formatoFecha, mensajeDeDescarga } from '../services/reportesApi.js';
import '../mejorasDashboard.css';

const hora = valor => valor ? valor.slice(11, 16) : '—';
const numero = valor => Number(valor ?? 0).toLocaleString('es-CL', { maximumFractionDigits: 2 });

export default function ModalTrabajador({ trabajador, filtros, cerrar }) {
  const dialogo = useRef(null);
  const [datos, setDatos] = useState(null);
  const [error, setError] = useState('');
  const [intento, setIntento] = useState(0);
  const [pestana, setPestana] = useState('resumen');
  const [descargando, setDescargando] = useState(false);
  const { sucursal, desde, hasta } = filtros;

  useEffect(() => {
    const elemento = dialogo.current;
    const foco = document.activeElement;
    elemento.showModal();
    return () => {
      if (elemento.open) elemento.close();
      if (foco?.isConnected) foco.focus();
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    let activo = true;
    setDatos(null);
    setError('');
    obtenerTrabajador(trabajador.id, { sucursal, desde, hasta }, controller.signal)
      .then(resultado => { if (activo) setDatos(resultado); })
      .catch(err => { if (activo) setError(err.response?.data?.detail || 'No se pudo consultar el detalle.'); });
    return () => { activo = false; controller.abort(); };
  }, [trabajador.id, sucursal, desde, hasta, intento]);

  async function exportar() {
    if (!datos || descargando) return;
    setDescargando(true);
    try { toast.success(await descargarTrabajadorPDF(trabajador.id, { sucursal, desde, hasta })); }
    catch (err) { toast.error(await mensajeDeDescarga(err)); }
    finally { setDescargando(false); }
  }

  const t = datos?.trabajador;
  return (
    <dialog ref={dialogo} className="ga-worker-modal" aria-labelledby="ga-worker-title" onCancel={e => { e.preventDefault(); cerrar(); }} onClick={e => { if (e.target === e.currentTarget) { const b = e.currentTarget.getBoundingClientRect(); if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) cerrar(); } }}>
      <header className="ga-modal-header">
        <div><h2 id="ga-worker-title">Detalle de trabajador</h2><p>Reporte individual de rendimiento</p></div>
        <button className="ga-modal-close" type="button" onClick={cerrar} aria-label="Cerrar ventana" autoFocus><X size={22}/></button>
      </header>
      <div className="ga-modal-body">
        <div className="ga-worker-profile">
          <div className="ga-worker-avatar" aria-hidden="true">{trabajador.nombre.split(/\s+/).filter(Boolean).slice(0, 2).map(n => n[0]).join('').toUpperCase()}</div>
          <div><h3>{trabajador.nombre}</h3><p>{t?.cargo || trabajador.cargo || 'Trabajador'} · {datos?.sucursal.name || 'Sucursal seleccionada'}</p><p>{t?.estado || trabajador.estado}</p></div>
        </div>
        <p className="ga-modal-period">Período: {formatoFecha(desde)} – {formatoFecha(hasta)}</p>
        {error ? <div role="alert" className="ga-modal-error">{error} <button type="button" onClick={() => setIntento(n => n + 1)}>Reintentar</button></div> : !datos ? <p role="status">Cargando detalle del trabajador…</p> : <>
          <nav className="ga-modal-tabs" aria-label="Secciones del detalle">
            {['resumen','servicios','asistencia'].map(p => <button key={p} type="button" aria-pressed={pestana === p} onClick={() => setPestana(p)}>{p[0].toUpperCase() + p.slice(1)}</button>)}
          </nav>
          {pestana === 'resumen' && <>
            <div className="ga-modal-kpis">
              {[
                ['Ventas generadas', formatoCLP(t.ventas)], ['Servicios realizados', t.servicios],
                ['Horas trabajadas', `${numero(t.horas)} h`], ['Comisión total', formatoCLP(t.comision)],
                ['Días con asistencia', t.dias], ['Comisión base actual', `${numero(t.comisionBase)}%`],
              ].map(([label, valor]) => <article key={label}><span>{label}</span><strong>{valor}</strong></article>)}
            </div>
            <h3>Rendimiento económico diario</h3>
            <BarrasIngresos data={datos.gananciasDiarias} label="Ventas diarias atribuidas al trabajador" />
            <p className="ga-income-note">Ventas atribuidas al trabajador, con descuentos aplicados. No equivalen a utilidad neta.</p>
            <p><strong>Servicio más realizado:</strong> {datos.serviciosMasRealizados.length ? datos.serviciosMasRealizados.map(s => `${s.nombre} (${s.cantidad})`).join(', ') : 'Sin servicios registrados'}</p>
          </>}
          {pestana === 'servicios' && <>
            <h3>Servicios, productos y comisiones</h3>
            {!t.detalleComision.length ? <p>Sin servicios o productos registrados en el período.</p> : <div className="ga-modal-table-wrap"><table className="ga-modal-table"><thead><tr><th>Servicio / producto</th><th>Cantidad</th><th>Ventas</th><th>% comisión</th><th>Comisión</th></tr></thead><tbody>{t.detalleComision.map((d, i) => <tr key={i}><td>{d.servicio}</td><td>{d.cantidad}</td><td>{formatoCLP(d.ventas)}</td><td>{d.porcentajeTexto}{!d.porServicio && ' (base)'}</td><td>{formatoCLP(d.comision)}</td></tr>)}</tbody><tfoot><tr><th colSpan={2}>Total atribuido</th><td>{formatoCLP(t.ventas)}</td><td>—</td><td>{formatoCLP(t.comision)}</td></tr></tfoot></table></div>}
            <p className="ga-income-note">Base: se utilizó la comisión base al no existir una específica. En ventas antiguas sin porcentaje guardado se usa la base actual.</p>
          </>}
          {pestana === 'asistencia' && <>
            <h3>Historial de asistencia</h3><p>{t.dias} días con registro · {numero(t.horas)} horas trabajadas</p>
            {!datos.asistencias.length ? <p>Sin registros de asistencia para el período.</p> : <div className="ga-modal-table-wrap"><table className="ga-modal-table"><thead><tr><th>Fecha</th><th>Entrada</th><th>Inicio colación</th><th>Fin colación</th><th>Salida</th><th>Horas</th><th>Estado</th></tr></thead><tbody>{datos.asistencias.map(a => <tr key={a.fecha}><td>{formatoFecha(a.fecha)}</td><td>{hora(a.entrada)}</td><td>{hora(a.inicioColacion)}</td><td>{hora(a.finColacion)}</td><td>{hora(a.salida)}</td><td>{a.horas == null ? '—' : numero(a.horas)}</td><td>{a.estado}</td></tr>)}</tbody></table></div>}
            <p className="ga-income-note">Las horas descuentan la colación cuando corresponde. Un registro sin entrada o salida no tiene horas definitivas. El porcentaje de asistencia sigue pendiente de jornadas programadas.</p>
          </>}
        </>}
      </div>
      <footer className="ga-modal-footer"><button type="button" className="ga-worker-detail" onClick={cerrar}>Cerrar</button><button type="button" className="ga-modal-export" onClick={exportar} disabled={!datos || descargando}><FileText size={17}/>{descargando ? 'Generando…' : 'Exportar PDF'}</button></footer>
    </dialog>
  );
}
