"""Excel de la pantalla de Comisiones, con el mismo estilo que el de Ventas (ventas/exportarExcel.py)."""
from datetime import datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Font

from gestantonia.seguridad_archivos import neutralizar_formulas
from ventas.exportarExcel import FORMATO_CLP, FORMATO_FECHA, _ajustar_anchos, _preparar_hoja

FORMATO_PCT = "0.0#%"


def _total(hoja, columna_etiqueta, valores):
    """Fila de total en negrita, dos filas bajo los datos. valores: {columna: monto}."""
    fila = hoja.max_row + 2
    etiqueta = hoja.cell(row=fila, column=columna_etiqueta, value="Total del período")
    etiqueta.font = Font(bold=True)
    for columna, monto in valores.items():
        celda = hoja.cell(row=fila, column=columna, value=monto)
        celda.font = Font(bold=True)
        celda.number_format = FORMATO_CLP


def construir_excel_comisiones(datos):
    """Dos hojas: Resumen (una fila por especialista) y Detalle (una por línea de venta)."""
    libro = Workbook()

    resumen = libro.active
    resumen.title = "Resumen"
    _preparar_hoja(resumen, ["Especialista", "Local", "Servicios", "Total vendido (CLP)", "Comisión (CLP)",
                             "Líneas con comisión base"])
    for e in datos["especialistas"]:
        resumen.append([e["nombre"], e["local"], e["servicios"], e["ventas"], e["comision"], e["lineasBase"]])
    for fila in resumen.iter_rows(min_row=2):
        fila[3].number_format = FORMATO_CLP
        fila[4].number_format = FORMATO_CLP
    resumen.auto_filter.ref = f"A1:F{resumen.max_row}"
    _total(resumen, 3, {4: datos["total"]["ventas"], 5: datos["total"]["comision"]})

    detalle = libro.create_sheet("Detalle")
    _preparar_hoja(detalle, ["Especialista", "Fecha", "Folio", "Local", "Servicio", "Cantidad",
                             "Monto base (CLP)", "% aplicado", "Comisión (CLP)", "Origen del %"])
    for e in datos["especialistas"]:
        for d in e["detalle"]:
            detalle.append([
                e["nombre"], datetime.fromisoformat(d["fecha"]).replace(tzinfo=None), d["folio"], d["local"],
                d["servicio"], d["cantidad"], d["montoBase"], d["porcentaje"] / 100, d["comision"],
                "Comisión base (sin % para el servicio)" if d["comisionBase"] else "% del servicio",
            ])
    for fila in detalle.iter_rows(min_row=2):
        fila[1].number_format = FORMATO_FECHA
        fila[6].number_format = FORMATO_CLP
        fila[7].number_format = FORMATO_PCT
        fila[8].number_format = FORMATO_CLP
    detalle.auto_filter.ref = f"A1:J{detalle.max_row}"
    _total(detalle, 6, {7: datos["total"]["ventas"], 9: datos["total"]["comision"]})

    _ajustar_anchos(resumen)
    _ajustar_anchos(detalle)

    salida = BytesIO()
    neutralizar_formulas(libro)  # los nombres escritos por las usuarias quedan como texto
    libro.save(salida)
    return salida.getvalue()
