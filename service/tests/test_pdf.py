"""El PDF se dibuja a partir del `.docx`: debe decir lo mismo que él."""

import io
import re
from dataclasses import replace

import pypdfium2
import pytest
from docx import Document

from app.reportes.generador import generar_informe_desde_datos, nombre_archivo_informe
from app.reportes.pdf import convertir_docx_a_pdf

from test_generador_informe import _datos_evaluacion_jasana


def _compacto(texto: str) -> str:
    """Sin espacios ni guiones: en el PDF cambian los cortes de renglón."""
    return re.sub(r"[\s\-\u00ad\ufffe\u0002]+", "", texto)


def _texto_pdf(contenido: bytes) -> str:
    pdf = pypdfium2.PdfDocument(contenido)
    paginas = [pagina.get_textpage().get_text_range() for pagina in pdf]
    total = len(paginas)
    return _compacto(
        "".join(re.sub(rf"Página \d+ de {total}", "", pagina) for pagina in paginas)
    )


@pytest.mark.parametrize("opciones", [{}, {"preliminar": True}, {"modo_revision": True}])
def test_pdf_contiene_todo_el_texto_del_docx(opciones):
    datos = replace(_datos_evaluacion_jasana(), empresa_nombre="Peñas & Hijos <Norte>")
    docx = generar_informe_desde_datos(datos, **{"modo_revision": False, **opciones})
    pdf = convertir_docx_a_pdf(docx, titulo="Informe")
    assert pdf[:5] == b"%PDF-"

    texto = _texto_pdf(pdf)
    documento = Document(io.BytesIO(docx))
    parrafos = [p.text for p in documento.paragraphs]
    parrafos += [c.text for t in documento.tables for f in t.rows for c in f.cells]
    for parrafo in parrafos:
        assert _compacto(parrafo) in texto, parrafo


def test_pdf_numera_las_paginas():
    docx = generar_informe_desde_datos(_datos_evaluacion_jasana(), modo_revision=False)
    pdf = pypdfium2.PdfDocument(convertir_docx_a_pdf(docx, titulo="Informe"))
    ultima = pdf[len(pdf) - 1].get_textpage().get_text_range()
    assert f"Página {len(pdf)} de {len(pdf)}" in ultima


def test_nombre_archivo_pdf():
    assert (
        nombre_archivo_informe("Grupo Modelo", preliminar=True, formato="pdf")
        == "Informe-prediagnostico-empresarial-Grupo-Modelo-PRELIMINAR.pdf"
    )
