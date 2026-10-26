"""
Lectores de libretas. Todos devuelven un ElementTree JobXML, así el
cálculo (computo) trabaja siempre sobre lo mismo.

    from plano_y_direcciones.lectores import cargar_libreta
    fb, re = cargar_libreta('campo.rw5')     # o .jxl

Para agregar un formato nuevo: escribir una función ruta -> ElementTree
y registrarla en LECTORES con su extensión.
"""

from os import path

from lxml import etree

from . import rw5
from .coordenadas import leer_coordenadas, agrupar, coordenadas_a_estado


def leer_jxl(ruta, **_):
    return etree.parse(ruta)


# extensión (en minúscula) -> función(ruta, **kwargs) -> ElementTree
LECTORES = {
    '.jxl': leer_jxl,
    '.xml': leer_jxl,
    '.rw5': rw5.leer,
}


def cargar_arbol(ruta, **kwargs):
    ext = path.splitext(ruta)[1].lower()
    try:
        lector = LECTORES[ext]
    except KeyError:
        raise ValueError(f"No sé leer archivos {ext!r} (conocidos: {', '.join(LECTORES)})")
    return lector(ruta, **kwargs)


def libreta_de_arbol(arbol):
    """(FieldBook, Reductions) de un JobXML. Reductions vacío si no tiene."""
    raiz = arbol.getroot() if hasattr(arbol, 'getroot') else arbol
    fb = raiz.find('FieldBook')
    if fb is None:
        raise ValueError("El archivo no tiene <FieldBook>")
    re = raiz.find('Reductions')
    if re is None:
        re = etree.Element('Reductions')
    return fb, re


def cargar_libreta(ruta, **kwargs):
    return libreta_de_arbol(cargar_arbol(ruta, **kwargs))
