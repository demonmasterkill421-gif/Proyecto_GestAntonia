// Tabla de trabajadores: conserva el desglose y añade consulta individual bajo demanda.
import { Fragment, useState } from 'react';
import { ChevronRight, UsersRound, Eye } from 'lucide-react';
import { formatoCLP } from '../services/reportesApi.js';
import ModalTrabajador from './ModalTrabajador.jsx';

const CLASE_ESTADO = { Inactiva: 'is-inactive', 'En otro local': 'is-other' };

// Desglose de la comisión: cuánto hizo en cada servicio y con qué %
function DetalleComision({ detalle }) {
  if (!detalle?.length) {
    return <p className="commission-note">Sin servicios registrados en el período.</p>;
  }
  const hayBase = detalle.some((d) => !d.porServicio);
  return (
    <>
      <table>
        <thead>
          <tr>
            <th>Servicio / producto</th>
            <th className="num">Cantidad</th>
            <th className="num">Ventas</th>
            <th className="num">% comisión</th>
            <th className="num">Comisión</th>
          </tr>
        </thead>
        <tbody>
          {/* Cada detalle ya viene agrupado por trabajadora, servicio y porcentaje. */}
          {detalle.map((d) => (
            <tr key={`${d.servicio}-${d.porcentaje}-${d.porServicio}`}>
              <td data-label="Servicio">{d.servicio}</td>
              <td className="num" data-label="Cantidad">{d.cantidad}</td>
              <td className="num" data-label="Ventas">{formatoCLP(d.ventas)}</td>
              <td className="num" data-label="% comisión">
                <span>
                  {d.porcentajeTexto}
                {!d.porServicio && <span className="base-flag" title="Ese servicio no tiene un % propio: se usó su comisión base">base</span>}
                </span>
              </td>
              <td className="num" data-label="Comisión">{formatoCLP(d.comision)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {hayBase && (
        <p className="commission-note">
          «base»: ese servicio no tiene un % propio para esta trabajadora y se usó su comisión base.
          Se configura en Especialistas → Editar.
        </p>
      )}
    </>
  );
}

export default function TablaTrabajadores({ trabajadores, filtros }) {
  // Guarda el ID abierto; null significa ninguna fila abierta.
  const [abierta, setAbierta] = useState(null);
  const [seleccionado, setSeleccionado] = useState(null);

  return (
    <section className="workers-section" aria-labelledby="workers-heading">
      <div className="workers-heading">
        <div className="workers-heading-icon" aria-hidden="true">
          <UsersRound size={21} strokeWidth={2.2} />
        </div>
        <h2 id="workers-heading">Reporte de trabajadores</h2>
      </div>
      <div className="workers-box">
        <div className="table-responsive">
          <table className="workers-table">
            <thead >
              <tr>
                <th >Trabajador</th>
                <th >Servicios</th>
                <th >Ventas</th>
                <th >Asistencia</th>
                <th >Horas trabajadas</th>
                <th >Comisión</th>
                <th >Estado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {/* Fragment agrupa la fila principal y su detalle sin agregar un div a la tabla. */}
              {trabajadores.length ? trabajadores.map((w) => (
                <Fragment key={w.id ?? w.nombre}>
                  <tr className="worker-row">
                    <td className="worker-name">
                      <button
                        type="button"
                        className="worker-toggle"
                        aria-expanded={abierta === w.id}
                        onClick={() => setAbierta(abierta === w.id ? null : w.id)}
                        title="Ver la comisión por servicio"
                      >
                        <ChevronRight size={16} />
                        {w.nombre}
                      </button>
                    </td>
                    <td data-label="Servicios">{w.servicios}</td>
                    <td data-label="Ventas">{formatoCLP(w.ventas)}</td>
                    <td data-label="Asistencia">{w.asistencia === null ? '—' : `${w.asistencia}%`}</td>
                    <td data-label="Horas trabajadas">{w.horas} h</td>
                    <td data-label="Comisión">{formatoCLP(w.comision)}</td>
                    <td data-label="Estado"><span className={`worker-status ${CLASE_ESTADO[w.estado] ?? ''}`}>{w.estado}</span></td>
                    <td data-label="Acciones"><button type="button" className="ga-worker-detail" onClick={() => setSeleccionado(w)}><Eye size={15} /> Detalle</button></td>
                  </tr>
                  {/* Solo se renderiza el detalle si coincide el ID abierto. */}
                  {abierta === w.id && (
                    <tr className="commission-detail">
                      <td colSpan="8">
                        <DetalleComision detalle={w.detalleComision} />
                      </td>
                    </tr>
                  )}
                </Fragment>
              )) : <tr><td colSpan="8" className="empty-row">No hay trabajadores registrados para la selección actual.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
      {seleccionado && <ModalTrabajador key={`${seleccionado.id}-${filtros.sucursal}-${filtros.desde}-${filtros.hasta}`} trabajador={seleccionado} filtros={filtros} cerrar={() => setSeleccionado(null)} />}
    </section>
  );
}
