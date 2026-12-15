"""PDF del trabajador seleccionado. Comparte los componentes del PDF general."""
from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph
from django.utils import timezone
from .pdf import (TITULO, SUB, H2, NORMAL, NOTA, CELDA, _txt, _tabla, _fecha,
                  _pie_de_pagina, _bloques_diarios, clp)


def construir_pdf_trabajador(r):
    t = r['trabajador']
    p = r['periodo']
    periodo = f"{_fecha(p['desde'])} al {_fecha(p['hasta'])}"
    local = r['sucursal']['name']
    salida = BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=A4, leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=14*mm, bottomMargin=16*mm,
                            title=f"Reporte individual - {t['nombre']}", author='GestAntonia')
    ancho = doc.width - 12
    e = [Paragraph('Reporte individual de rendimiento', TITULO),
         Paragraph(f"<b>{_txt(t['nombre'])}</b> · {_txt(t['cargo'] or 'Trabajador')} · {_txt(t['estado'])}", NORMAL),
         Paragraph(f"{_txt(local)} · {periodo} · generado el {timezone.localtime():%d-%m-%Y %H:%M}", SUB),
         Paragraph('Resumen del período', H2),
         _tabla(['Indicador', 'Valor'], [
             ['Ventas atribuidas (con descuento)', clp(t['ventas'])],
             ['Servicios realizados', t['servicios']],
             ['Comisión total', clp(t['comision'])],
             ['Comisión base actual', f"{t['comisionBase']}%"],
             ['Horas trabajadas', f"{t['horas']} h"],
             ['Días con registro de asistencia', t['dias']],
         ], [ancho*.65, ancho*.35], derecha=(1,)),
         Paragraph('Solo ventas confirmadas. Los ingresos atribuidos no representan utilidad neta. El porcentaje de asistencia requiere jornadas programadas.', NOTA),
         Paragraph('Rendimiento económico diario (CLP)', H2)]
    _bloques_diarios(e, r['gananciasDiarias'], ancho)
    if r['serviciosMasRealizados']:
        e.append(Paragraph('Servicio(s) más realizado(s): ' + _txt(', '.join(f"{s['nombre']} ({s['cantidad']})" for s in r['serviciosMasRealizados'])), NORMAL))
    e.append(Paragraph('Servicios, productos y comisiones', H2))
    e.append(_tabla(['Servicio / producto','Cant.','Ventas','% comisión','Comisión'],
                    [[Paragraph(_txt(d['servicio']), CELDA), d['cantidad'], clp(d['ventas']),
                      d['porcentajeTexto'] + ('' if d['porServicio'] else ' *'), clp(d['comision'])] for d in t['detalleComision']],
                    [ancho*.34, ancho*.10, ancho*.20, ancho*.16, ancho*.20], derecha=(1,2,3,4),
                    total=['Total','',clp(t['ventas']),'',clp(t['comision'])] if t['detalleComision'] else None))
    e.append(Paragraph('* Base: no se utilizó un porcentaje específico del servicio. En ventas antiguas sin porcentaje guardado se utiliza la comisión base actual.', NOTA))
    e.append(Paragraph('Historial de asistencia', H2))
    def hora(x): return x[11:16] if x else '—'
    e.append(_tabla(['Fecha','Entrada','Inicio col.','Fin col.','Salida','Horas','Estado'],
                    [[_fecha(a['fecha']), hora(a['entrada']), hora(a['inicioColacion']), hora(a['finColacion']), hora(a['salida']),
                      '—' if a['horas'] is None else f"{a['horas']:.2f}", Paragraph(_txt(a['estado']), CELDA)] for a in r['asistencias']],
                    [ancho*x for x in (.16,.12,.14,.13,.12,.12,.21)], derecha=(5,)))
    e.append(Paragraph('Las horas descuentan la colación registrada. Sin entrada o salida no se informa un total definitivo.', NOTA))
    pie = _pie_de_pagina(local, periodo)
    doc.build(e, onFirstPage=pie, onLaterPages=pie)
    return salida.getvalue()
