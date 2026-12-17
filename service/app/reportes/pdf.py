"""Versión PDF del informe, dibujada a partir del `.docx` ya armado.

El `.docx` es la única fuente del contenido: este módulo recorre sus párrafos,
tablas e imágenes y los pasa a PDF con reportlab, así los dos formatos nunca
dicen cosas distintas. No es un convertidor general de Word: cubre lo que usa
`scripts/generar_plantilla_base.py` (estilos, negritas, cursivas, colores,
sombreado, reglas inferiores, saltos de página, imágenes y tablas simples).
Si la plantilla empieza a usar algo más, hay que agregarlo aquí.

Se descartó LibreOffice porque obligaría a cambiar el servicio a Docker y no
es viable con el CPU y la memoria del plan gratuito de Render.
"""

import io
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.document import Document as DocxDocumentType
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.table import Table as TablaDocx
from docx.text.paragraph import Paragraph as ParrafoDocx
from docx.text.run import Run
from reportlab.lib.colors import HexColor, black
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    HRFlowable,
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from . import estilos

# Carlito es la equivalente libre de Calibri (mismas medidas de letra). No va en
# `fonts/` porque ahí la tomaría `grafica.py` y cambiaría la letra de las gráficas.
CARPETA_FUENTES = Path(__file__).resolve().parent / "fuentes_pdf"
FUENTE = "Carlito"
_VARIANTES = {
    FUENTE: "Carlito-Regular.ttf",
    f"{FUENTE}-Bold": "Carlito-Bold.ttf",
    f"{FUENTE}-Italic": "Carlito-Italic.ttf",
    f"{FUENTE}-BoldItalic": "Carlito-BoldItalic.ttf",
}
for _nombre, _archivo in _VARIANTES.items():
    pdfmetrics.registerFont(TTFont(_nombre, str(CARPETA_FUENTES / _archivo)))
pdfmetrics.registerFontFamily(
    FUENTE,
    normal=FUENTE,
    bold=f"{FUENTE}-Bold",
    italic=f"{FUENTE}-Italic",
    boldItalic=f"{FUENTE}-BoldItalic",
)

ALTO_LINEA_FUENTE = 1.22  # interlineado sencillo de Calibri/Carlito en Word
ALINEACIONES = {
    WD_ALIGN_PARAGRAPH.CENTER: TA_CENTER,
    WD_ALIGN_PARAGRAPH.JUSTIFY: TA_JUSTIFY,
    WD_ALIGN_PARAGRAPH.RIGHT: TA_RIGHT,
}


@dataclass(frozen=True)
class _Letra:
    tamano: float
    negritas: bool
    cursiva: bool
    color: str


class _CanvasNumerado(Canvas):
    """Guarda las páginas para poder escribir "Página X de Y" al final,
    cuando ya se sabe cuántas son."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._paginas: list[dict] = []

    def showPage(self):
        self._paginas.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._paginas)
        for pagina in self._paginas:
            self.__dict__.update(pagina)
            self.setFont(FUENTE, 9)
            self.setFillColor(HexColor(f"#{estilos.COLOR_TEXTO_TENUE_HEX}"))
            self.drawCentredString(self._pagesize[0] / 2, 40, f"Página {self._pageNumber} de {total}")
            super().showPage()
        super().save()


def convertir_docx_a_pdf(contenido_docx: bytes, titulo: str) -> bytes:
    documento = Document(io.BytesIO(contenido_docx))
    seccion = documento.sections[0]
    salida = io.BytesIO()
    plantilla = SimpleDocTemplate(
        salida,
        pagesize=(seccion.page_width.pt, seccion.page_height.pt),
        # El marco de reportlab agrega 6 pt de relleno por lado.
        leftMargin=seccion.left_margin.pt - 6,
        rightMargin=seccion.right_margin.pt - 6,
        topMargin=seccion.top_margin.pt - 6,
        bottomMargin=seccion.bottom_margin.pt - 6,
        title=titulo,
        author="LFHE Laboratorio de Factores Humanos y Ergonomía Tlajomulco",
        lang="es-MX",
    )
    plantilla.build(_elementos(documento), canvasmaker=_CanvasNumerado)
    return salida.getvalue()


def _elementos(documento: DocxDocumentType) -> list:
    elementos: list = []
    for bloque in documento.iter_inner_content():
        if isinstance(bloque, TablaDocx):
            # El título de una tabla no debe quedar solo al final de la página.
            if elementos and isinstance(elementos[-1], Paragraph):
                elementos[-1].keepWithNext = 1
            elementos.append(_tabla(bloque))
            elementos.append(Spacer(1, 6))
        else:
            elementos.extend(_parrafo(bloque))
    return elementos


def _heredado(estilo, leer, defecto):
    """Valor de un estilo de Word, subiendo por sus estilos base."""
    while estilo is not None:
        valor = leer(estilo)
        if valor is not None:
            return valor
        estilo = estilo.base_style
    return defecto


def _letra_de_estilo(estilo) -> _Letra:
    tamano = _heredado(estilo, lambda e: e.font.size, None)
    color = _heredado(estilo, lambda e: e.font.color.rgb, estilos.COLOR_TEXTO)
    return _Letra(
        tamano=tamano.pt if tamano is not None else 11,
        negritas=_heredado(estilo, lambda e: e.font.bold, False),
        cursiva=_heredado(estilo, lambda e: e.font.italic, False),
        color=str(color),
    )


def _marcado_run(run: Run, base: _Letra) -> str:
    texto = escape(run.text).replace("\n", "<br/>")
    if not texto:
        return ""
    fuente = run.font
    tamano = fuente.size.pt if fuente.size is not None else base.tamano
    color = str(fuente.color.rgb) if fuente.color.rgb is not None else base.color
    atributos = f'size="{tamano:g}" color="#{color}"'
    sombreado = run._r.find(f"{qn('w:rPr')}/{qn('w:shd')}")
    if sombreado is not None and sombreado.get(qn("w:fill"), "auto") != "auto":
        atributos += f' backColor="#{sombreado.get(qn("w:fill"))}"'
    texto = f"<font {atributos}>{texto}</font>"
    if fuente.bold or (fuente.bold is None and base.negritas):
        texto = f"<b>{texto}</b>"
    if fuente.italic or (fuente.italic is None and base.cursiva):
        texto = f"<i>{texto}</i>"
    return texto


def _estilo_parrafo(parrafo: ParrafoDocx, base: _Letra) -> ParagraphStyle:
    formato = parrafo.paragraph_format

    def valor(nombre: str, defecto):
        directo = getattr(formato, nombre)
        if directo is not None:
            return directo
        return _heredado(parrafo.style, lambda e: getattr(e.paragraph_format, nombre), defecto)

    def puntos(nombre: str) -> float:
        medida = valor(nombre, None)
        return medida.pt if medida is not None else 0

    tamanos = [r.font.size.pt for r in parrafo.runs if r.font.size is not None and r.text]
    tamano = max(tamanos) if tamanos else base.tamano
    interlineado = valor("line_spacing", 1.0)
    if not isinstance(interlineado, float):  # medida fija en vez de múltiplo
        interlineado = 1.0
    es_vineta = parrafo.style.name == "List Bullet"
    return ParagraphStyle(
        "parrafo",
        fontName=FUENTE,
        fontSize=tamano,
        leading=tamano * ALTO_LINEA_FUENTE * interlineado,
        textColor=HexColor(f"#{base.color}"),
        alignment=ALINEACIONES.get(valor("alignment", None), TA_LEFT),
        spaceBefore=puntos("space_before"),
        spaceAfter=puntos("space_after"),
        keepWithNext=1 if valor("keep_with_next", False) else 0,
        leftIndent=18 if es_vineta else 0,
        bulletIndent=4 if es_vineta else 0,
        allowWidows=0,
        allowOrphans=0,
    )


def _parrafo(parrafo: ParrafoDocx) -> list:
    if any(br.get(qn("w:type")) == "page" for br in parrafo._p.iter(qn("w:br"))):
        return [PageBreak()]

    base = _letra_de_estilo(parrafo.style)
    estilo = _estilo_parrafo(parrafo, base)

    imagenes = [_imagen(parrafo, dibujo) for dibujo in parrafo._p.iter(qn("wp:inline"))]
    if imagenes:
        return imagenes

    marcado = "".join(_marcado_run(r, base) for r in parrafo.runs)
    if not marcado.strip():
        # Renglón en blanco. Se usa un párrafo y no un Spacer para conservar
        # "mantener con el siguiente" en el bloque de la firma.
        return [Paragraph("&nbsp;", estilo)]

    vineta = "•" if parrafo.style.name == "List Bullet" else None
    regla = parrafo._p.find(f"{qn('w:pPr')}/{qn('w:pBdr')}/{qn('w:bottom')}")
    if regla is None:
        return [Paragraph(marcado, estilo, bulletText=vineta)]

    espacio_despues = estilo.spaceAfter
    estilo.spaceAfter = 0
    estilo.keepWithNext = 1
    linea = HRFlowable(
        width="100%",
        thickness=int(regla.get(qn("w:sz"))) / 8,  # Word mide el borde en octavos de punto
        color=HexColor(f"#{regla.get(qn('w:color'))}"),
        spaceBefore=float(regla.get(qn("w:space"), 0)),
        spaceAfter=espacio_despues,
    )
    linea.keepWithNext = 1
    return [Paragraph(marcado, estilo), linea]


def _imagen(parrafo: ParrafoDocx, dibujo) -> Image:
    extension = dibujo.find(qn("wp:extent"))
    blip = next(dibujo.iter(qn("a:blip")))
    datos = parrafo.part.related_parts[blip.get(qn("r:embed"))].blob
    emu_por_punto = 12700
    imagen = Image(
        io.BytesIO(datos),
        width=int(extension.get("cx")) / emu_por_punto,
        height=int(extension.get("cy")) / emu_por_punto,
        hAlign="CENTER",
    )
    imagen.keepWithNext = 1  # la figura va siempre junto a su pie
    return imagen


def _tabla(tabla: TablaDocx) -> Table:
    comandos = [
        ("GRID", (0, 0), (-1, -1), 0.5, black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5.4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5.4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    filas = []
    for i, fila in enumerate(tabla.rows):
        celdas = []
        for j, celda in enumerate(fila.cells):
            celdas.append([p for parrafo in celda.paragraphs for p in _parrafo(parrafo)])
            fondo = celda._tc.find(f"{qn('w:tcPr')}/{qn('w:shd')}")
            if fondo is not None:
                comandos.append(
                    ("BACKGROUND", (j, i), (j, i), HexColor(f"#{fondo.get(qn('w:fill'))}"))
                )
        filas.append(celdas)
    anchos = [celda.width.pt for celda in tabla.rows[0].cells]
    return Table(filas, colWidths=anchos, repeatRows=1, hAlign="CENTER", style=TableStyle(comandos))
