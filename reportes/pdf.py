"""Reporte en PDF (A4), con las mismas cifras de la pantalla y el Excel."""
from datetime import date
from html import escape
from io import BytesIO

from django.utils import timezone
from reportlab.graphics.shapes import Drawing, String, Line, Rect, Circle, PolyLine
from reportlab.pdfbase.pdfmetrics import stringWidth
from math import ceil, floor, log10
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table,
                                TableStyle)

# ESTUDIO: ReportLab construye un PDF en Django (no es captura de la página React).
MAGENTA = colors.HexColor("#B5368F")
ROSADO = colors.HexColor("#F7E3F1")
TINTA = colors.HexColor("#1F1218")
GRIS = colors.HexColor("#6B7280")
BORDE = colors.HexColor("#E6B8D4")

_base = getSampleStyleSheet()
TITULO = ParagraphStyle("t", parent=_base["Title"], textColor=MAGENTA, fontSize=20, spaceAfter=2, alignment=0)
SUB = ParagraphStyle("s", parent=_base["Normal"], textColor=GRIS, fontSize=9.5, spaceAfter=10)
H2 = ParagraphStyle("h2", parent=_base["Heading2"], textColor=TINTA, fontSize=13, spaceBefore=12, spaceAfter=6,
                    keepWithNext=1)
NORMAL = ParagraphStyle("n", parent=_base["Normal"], fontSize=9, leading=12)
NOTA = ParagraphStyle("nota", parent=NORMAL, textColor=GRIS, fontSize=8)
CELDA = ParagraphStyle("c", parent=NORMAL, fontSize=8.5, leading=10.5)
CELDA_DER = ParagraphStyle("cd", parent=CELDA, alignment=TA_RIGHT)


def _txt(valor):
    """Texto escrito por las usuarias (nombres de servicios, trabajadoras, locales) listo para un Paragraph:
    se escapan <, > y & para que reportlab no los lea como etiquetas (H-02, ES3)."""
    return escape(str(valor), quote=False)


def clp(valor):
    return "$" + f"{int(valor or 0):,}".replace(",", ".")


def _fecha(iso):
    return date.fromisoformat(iso).strftime("%d-%m-%Y")


# En PDF la variación también se muestra como porcentaje; en web servicios es diferencia absoluta.
def _variacion(actual, anterior):
    if not anterior:
        return "—"
    v = (actual - anterior) * 100 / anterior
    return f"{'+' if v >= 0 else ''}{v:.1f}%".replace(".", ",")


# ESTUDIO: genera una tabla con encabezado, filas, estilos y total opcional.
def _tabla(encabezado, filas, anchos, derecha=(), total=None):
    datos = [encabezado] + filas + ([total] if total else [])
    t = Table(datos, colWidths=anchos, repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), MAGENTA),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1 if not total else -2), [colors.white, colors.HexColor("#FBEEF6")]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, BORDE),
        ("TOPPADDING", (0, 0), (-1, -1), 3.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
    ]
    for c in derecha:
        estilo.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    if total:
        estilo += [("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"), ("BACKGROUND", (0, -1), (-1, -1), ROSADO)]
    if not filas:
        datos.insert(1, ["Sin datos en el período."] + [""] * (len(encabezado) - 1))
        t = Table(datos, colWidths=anchos)
        estilo.append(("SPAN", (0, 1), (-1, 1)))
    t.setStyle(TableStyle(estilo))
    return t


# Gráfico de líneas del PDF: usa los ingresos diarios del mismo diccionario.
def _escala(valores):
    bruto = max(1, max(valores, default=0) / 4)
    potencia = 10 ** floor(log10(bruto))
    paso = next(n * potencia for n in (1, 2, 2.5, 5, 10) if n * potencia >= bruto)
    return ceil(paso) * 4


def _grafico_lineas(diarias, ancho, maximo=None):
    """Cada bloque muestra como máximo siete días y comparte la escala de todo el período."""
    d = Drawing(ancho, 174)
    valores = [x["ganancias"] for x in diarias]
    if not valores:
        d.add(String(ancho / 2, 80, "Sin datos", textAnchor="middle", fillColor=GRIS, fontName="Helvetica", fontSize=9))
        return d
    maximo = maximo or _escala(valores)
    izq = max(65, stringWidth(clp(maximo), "Helvetica", 8) + 12)
    der, base, alto = ancho - 18, 30, 111
    for i in range(5):
        y = base + alto * i / 4
        d.add(Line(izq, y, der, y, strokeColor=BORDE, strokeWidth=.45))
        d.add(String(izq - 5, y - 3, clp(maximo * i / 4), textAnchor="end", fontName="Helvetica", fontSize=8, fillColor=GRIS))
    paso = (der - izq) / len(valores)
    puntos = [(izq + paso * (i + .5), base + alto * v / maximo) for i, v in enumerate(valores)]
    if len(puntos) > 1:
        d.add(PolyLine(puntos, strokeColor=MAGENTA, strokeWidth=1.6))
    for i, ((x, y), v) in enumerate(zip(puntos, valores)):
        d.add(Circle(x, y, 2.7, fillColor=MAGENTA, strokeColor=None))
        d.add(String(x, y + 8, clp(v), textAnchor="middle", fontName="Helvetica", fontSize=8, fillColor=TINTA))
        d.add(String(x, base - 13, date.fromisoformat(diarias[i]["fecha"]).strftime("%d/%m"), textAnchor="middle", fontName="Helvetica", fontSize=8, fillColor=GRIS))
    d.add(String(izq, 3, "Fecha de venta  |  Ingresos en CLP", fontName="Helvetica", fontSize=8, fillColor=GRIS))
    return d


def _bloques_diarios(e, diarias, ancho):
    escala = _escala([d["ganancias"] for d in diarias])
    for inicio in range(0, len(diarias), 7):
        bloque = diarias[inicio:inicio + 7]
        e.append(KeepTogether([Paragraph(f"{_fecha(bloque[0]['fecha'])} al {_fecha(bloque[-1]['fecha'])}", NOTA),
                               _grafico_lineas(bloque, ancho, escala)]))
    if not diarias:
        e.append(Paragraph("Sin datos en el período.", NOTA))
        return
    total = sum(d["ganancias"] for d in diarias)
    if total:
        maximo = max(d["ganancias"] for d in diarias)
        fechas = [ _fecha(d["fecha"]) for d in diarias if d["ganancias"] == maximo ]
        mayor = ", ".join(fechas[:3]) + (f" y otras {len(fechas)-3} fechas" if len(fechas)>3 else "")
        texto = f"Mayor ingreso diario: {clp(maximo)} ({mayor})."
    else:
        texto = "No se registraron ingresos positivos durante el período."
    e.append(Paragraph(f"Lectura: {texto} Promedio por día calendario: {clp(round(total / len(diarias)))}. "
                       f"Días con ingreso cero: {sum(d['ganancias'] == 0 for d in diarias)} de {len(diarias)}.", NORMAL))


def _entero(valor):
    return f"{int(round(valor)):,}".replace(",", ".")


def _grafico_barras(etiquetas, valores, ancho, formato=_entero, anotaciones=None):
    alto = max(58, 24 * len(etiquetas) + 28)
    d = Drawing(ancho, alto)
    if not etiquetas:
        d.add(String(ancho / 2, alto / 2, "Sin datos", textAnchor="middle", fillColor=GRIS, fontName="Helvetica", fontSize=9))
        return d
    textos = anotaciones or [formato(v) for v in valores]
    izquierda = min(160, ancho * .33)
    derecha = max(75, max(stringWidth(str(t), "Helvetica", 8) for t in textos) + 12)
    util = max(30, ancho - izquierda - derecha)
    maximo = max(1, max(valores, default=0))
    for i, (nombre, valor, texto) in enumerate(zip(etiquetas, valores, textos)):
        y = alto - 20 - i * 24
        nombre = str(nombre)
        while stringWidth(nombre, "Helvetica", 8) > izquierda - 8:
            nombre = nombre[:-2] + "…"
        d.add(String(izquierda - 6, y - 3, nombre, fontName="Helvetica", fontSize=8, textAnchor="end", fillColor=TINTA))
        longitud = util * valor / maximo
        if longitud:
            d.add(Rect(izquierda, y - 6, longitud, 12, fillColor=MAGENTA, strokeColor=None))
        d.add(String(izquierda + longitud + 5, y - 3, str(texto), fontName="Helvetica", fontSize=8, fillColor=TINTA))
    return d


def _pie_de_pagina(local, periodo):
    def dibujar(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(15 * mm, 10 * mm, f"GestAntonia · {local} · {periodo}")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Página {doc.page}")
        canvas.restoreState()
    return dibujar


# ESTUDIO: r viene de construir_reporte en views.py. Se arma una secuencia de elementos.
def construir_pdf_reporte(r):
    salida = BytesIO()
    periodo = r["periodo"]
    texto_periodo = f"{_fecha(periodo['desde'])} al {_fecha(periodo['hasta'])}"
    doc = SimpleDocTemplate(salida, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"Reporte {r['sucursal']['name']} {texto_periodo}", author="GestAntonia")
    ancho = doc.width - 12
    ind = r["indicadores"]
    e = []

    e.append(Paragraph("Reporte de gestión", TITULO))
    e.append(Paragraph(
        f"<b>{_txt(r['sucursal']['name'])}</b> · {texto_periodo} ({periodo['dias']} días) · generado el "
        f"{timezone.localtime():%d-%m-%Y %H:%M}. Solo ventas confirmadas.", SUB))

    # Indicadores con comparación
    e.append(_tabla(
        ["Indicador", "Este período", "Período anterior", "Variación"],
        [
            ["Ganancias", clp(ind["ganancias"]), clp(ind["gananciasAnterior"]),
             _variacion(ind["ganancias"], ind["gananciasAnterior"])],
            ["N° de ventas", ind["ventas"], ind["ventasAnterior"], _variacion(ind["ventas"], ind["ventasAnterior"])],
            ["Ticket promedio", clp(ind["ticketPromedio"]), clp(ind["ticketPromedioAnterior"]),
             _variacion(ind["ticketPromedio"], ind["ticketPromedioAnterior"])],
            ["Servicios realizados", ind["servicios"], ind["serviciosAnterior"],
             _variacion(ind["servicios"], ind["serviciosAnterior"])],
            ["Descuentos otorgados", clp(ind["descuentos"]), "", ""],
            ["Comisiones de las trabajadoras", clp(ind["comisiones"]), "", ""],
            ["Ventas anuladas", f"{ind['anuladas']} ({clp(ind['montoAnuladas'])})", "", ""],
        ],
        [ancho * 0.36, ancho * 0.22, ancho * 0.22, ancho * 0.2], derecha=(1, 2, 3)))
    e.append(Paragraph(
        f"Período anterior: {_fecha(periodo['anteriorDesde'])} al {_fecha(periodo['anteriorHasta'])}.", NOTA))

    e.append(Paragraph("Ganancias por día", H2))
    _bloques_diarios(e, r["gananciasDiarias"], ancho)

    # Se incluyen días de la semana presentes en el período, incluso si no tuvieron ventas.
    dias_presentes = {date.fromisoformat(d["fecha"]).weekday() for d in r["gananciasDiarias"]}
    semana = [d for i, d in enumerate(r["diasSemana"]) if i in dias_presentes]
    e.append(KeepTogether([
        Paragraph("Promedio de ganancias por día de la semana", H2),
        _grafico_barras([d["dia"] for d in semana], [d["promedio"] for d in semana], ancho, clp),
    ]))

    # El PDF muestra hasta 10 servicios en su gráfico y todos en la tabla.
    if semana and any(d["promedio"] for d in semana):
        mejor = max(d["promedio"] for d in semana)
        dias_mejor = ", ".join(d["dia"] for d in semana if d["promedio"] == mejor)
        e.append(Paragraph(f"Lectura: mayor promedio por día de la semana: {_txt(dias_mejor)} ({clp(mejor)}). "
                           "El promedio incluye días sin ventas dentro del rango.", NORMAL))
    else:
        e.append(Paragraph("Sin ingresos positivos para comparar por día de la semana.", NOTA))

    servicios = r["servicios"]
    e.append(KeepTogether([
        Paragraph("Servicios más pedidos", H2),
        _grafico_barras([s["nombre"] for s in servicios[:10]], [s["cantidad"] for s in servicios[:10]], ancho,
                        anotaciones=[f"{s['cantidad']} ({s['porcentaje']}%)" for s in servicios[:10]]),
    ]))
    e.append(_tabla(
        ["Servicio", "Tipo", "Cantidad", "% del total", "Ingresos"],
        [[Paragraph(_txt(s["nombre"]), CELDA), s["tipo"], s["cantidad"], f"{s['porcentaje']}%".replace(".", ","),
          clp(s["ingresos"])] for s in servicios],
        [ancho * 0.34, ancho * 0.22, ancho * 0.12, ancho * 0.14, ancho * 0.18], derecha=(2, 3, 4),
        total=["Total", "", ind["servicios"], "", clp(sum(s["ingresos"] for s in servicios))] if servicios else None))

    if servicios:
        lideres = [x for x in servicios if x["cantidad"] == servicios[0]["cantidad"]]
        nombres = ", ".join(x["nombre"] for x in lideres[:3]) + (" y otros" if len(lideres) > 3 else "")
        e.append(Paragraph(f"Lectura: mayor demanda: {_txt(nombres)} ({lideres[0]['cantidad']} unidades por servicio, "
                           f"{lideres[0]['porcentaje']}% del total cada uno). El gráfico muestra hasta 10 servicios.", NORMAL))

    # Trabajadoras y comisiones (con el desglose por servicio que pidió la clienta)
    e.append(Paragraph("Trabajadoras", H2))
    trab = r["trabajadores"]
    e.append(_tabla(
        ["Trabajadora", "Estado", "Días", "Horas", "Servicios", "Ventas", "Comisión"],
        [[Paragraph(_txt(t["nombre"]), CELDA), t["estado"], t["dias"], f"{t['horas']:.1f}".replace(".", ","),
          t["servicios"], clp(t["ventas"]), clp(t["comision"])] for t in trab],
        [ancho * 0.27, ancho * 0.13, ancho * 0.08, ancho * 0.1, ancho * 0.11, ancho * 0.15, ancho * 0.16],
        derecha=(2, 3, 4, 5, 6),
        total=["Total", "", "", "", sum(t["servicios"] for t in trab), clp(sum(t["ventas"] for t in trab)),
               clp(ind["comisiones"])] if trab else None))

    e.append(Paragraph("Comisiones por trabajador (CLP)", H2))
    orden = sorted(trab, key=lambda t: -t["comision"])
    for inicio in range(0, len(orden), 10):
        grupo = orden[inicio:inicio+10]
        e.append(_grafico_barras([t["nombre"] for t in grupo], [t["comision"] for t in grupo], ancho, clp))
    e.append(Paragraph(f"Total de comisiones del período: {clp(ind['comisiones'])}. "
                       "Las barras se comparan dentro de cada bloque; las etiquetas indican el monto exacto.", NORMAL))
    e.append(Paragraph("Comisiones por servicio", H2))
    filas = []
    for t in trab:
        for d in t["detalleComision"]:
            filas.append([Paragraph(_txt(t["nombre"]), CELDA), Paragraph(_txt(d["servicio"]), CELDA), d["cantidad"],
                          clp(d["ventas"]), d["porcentajeTexto"] + ("" if d["porServicio"] else " *"),
                          clp(d["comision"])])
    e.append(_tabla(["Trabajadora", "Servicio / producto", "Cant.", "Ventas", "%", "Comisión"], filas,
                    [ancho * 0.25, ancho * 0.3, ancho * 0.08, ancho * 0.13, ancho * 0.1, ancho * 0.14],
                    derecha=(2, 3, 4, 5)))
    e.append(Paragraph(
        "El % es el que tenía la trabajadora para ese servicio al registrar la venta. "
        "* Ese servicio no tenía un % propio y se usó su comisión base.", NOTA))

    e.append(KeepTogether([
        Paragraph("Métodos de pago", H2),
        _tabla(["Método", "N° ventas", "Monto", "%"],
               [[m["metodo"], m["ventas"], clp(m["monto"]), f"{m['porcentaje']}%".replace(".", ",")]
                for m in r["metodosPago"]],
               [ancho * 0.4, ancho * 0.2, ancho * 0.22, ancho * 0.18], derecha=(1, 2, 3)),
    ]))

    if r["productos"]:
        e.append(KeepTogether([
            Paragraph("Productos vendidos", H2),
            _tabla(["Producto", "Unidades", "Ingresos"],
                   [[Paragraph(_txt(p["nombre"]), CELDA), p["cantidad"], clp(p["ingresos"])] for p in r["productos"]],
                   [ancho * 0.6, ancho * 0.18, ancho * 0.22], derecha=(1, 2)),
        ]))

    e.append(KeepTogether([
        Paragraph("Comparación entre locales (mismo período)", H2),
        _tabla(["Local", "N° ventas", "Ganancias", "Servicios", "Ticket promedio", "Participación"],
               [[Paragraph(_txt(c["local"]), CELDA), c["ventas"], clp(c["ganancias"]), c["servicios"],
                 clp(c["ticketPromedio"]), f"{c['participacion']}%".replace(".", ",")]
                for c in r["comparativaLocales"]],
               [ancho * 0.3, ancho * 0.12, ancho * 0.16, ancho * 0.12, ancho * 0.16, ancho * 0.14],
               derecha=(1, 2, 3, 4, 5)),
    ]))

    # Construye el documento y entrega bytes a HttpResponse para la descarga.
    doc.build(e, onFirstPage=_pie_de_pagina(r["sucursal"]["name"], texto_periodo),
              onLaterPages=_pie_de_pagina(r["sucursal"]["name"], texto_periodo))
    return salida.getvalue()
