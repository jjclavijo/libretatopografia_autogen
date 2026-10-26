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
from .coordenadas import (leer_coordenadas, agrupar, coordenadas_a_estado,
                          parse_equivalencias)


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


EXT_LISTADOS = ('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.ods')


def es_listado(ruta):
    return path.splitext(str(ruta))[1].lower() in EXT_LISTADOS


def cargar_puntos(ruta, columnas=None, orden=None, sep=None, estado_inicial=None,
                  clave='nombre', promediar=False):
    """
    {nombre: (E, N, Z)} de cualquier archivo: un listado de coordenadas
    (se queda con la primera aparición de cada nombre) o una libreta
    .jxl/.rw5 (se recalcula; ver computo.puntos_de_libreta).

    clave='codigo' identifica los puntos por código en vez de por nombre
    (y entonces se promedian todos los que tienen el mismo código).
    promediar=True promedia las mediciones repetidas de un mismo punto
    (sin contar las visuales de control BackSight).
    """
    ruta = str(ruta)
    if clave != 'nombre' or promediar:
        return _puntos_promediados(ruta, clave, columnas, orden, sep, estado_inicial)
    if es_listado(ruta):
        out = {}
        for r in leer_coordenadas(ruta, columnas=columnas, orden=orden, sep=sep):
            out.setdefault(r['nombre'], tuple(r['coordenada']))
        return out
    from plano_y_direcciones import computo
    fb, re = cargar_libreta(ruta)
    puntos, _ = computo.puntos_de_libreta(fb, re, estado_inicial)
    return puntos


def _promedio(coords):
    es = [c[0] for c in coords]
    ns = [c[1] for c in coords]
    zs = [c[2] for c in coords if c[2] is not None]
    return (sum(es) / len(es), sum(ns) / len(ns), (sum(zs) / len(zs)) if zs else None)


def _puntos_promediados(ruta, clave, columnas, orden, sep, estado_inicial):
    if clave not in ('nombre', 'codigo'):
        raise ValueError("clave tiene que ser 'nombre' o 'codigo'")
    grupos = {}

    def agregar(k, c):
        if k is None or c is None or c[0] is None or c[1] is None:
            return
        grupos.setdefault(str(k), []).append(tuple(c))

    if es_listado(ruta):
        for r in leer_coordenadas(ruta, columnas=columnas, orden=orden, sep=sep):
            agregar(r.get(clave), r['coordenada'])
    else:
        from plano_y_direcciones import computo
        fb, re = cargar_libreta(ruta)
        for r in computo.procesar_libreta(fb, re, estado_inicial=estado_inicial):
            if ('id' in r and r.get('tipo') == 'DirectReading'
                    and r.get('clasificacion') != 'BackSight' and not r.get('error')):
                agregar(r.get(clave), r.get('coordenada'))
        if clave == 'nombre':
            for n, c in computo.puntos_ingresados(fb).items():
                grupos[n] = [c]          # misma prioridad que en el cálculo: ingresado > medido

    return {k: _promedio(v) for k, v in grupos.items()}
