"""
Traducción de libretas RW5 (Carlson SurvCE / TDS) a JobXML.

Antes era el proyecto aparte `rw5_to_jobxml`. Uso:

    from plano_y_direcciones.lectores import rw5
    arbol = rw5.leer('libreta.rw5')          # lxml ElementTree con <JOBFile>
    arbol.write('libreta.jxl', ...)

o por línea de comando:  rw5-a-jxl libreta.rw5 -o libreta.jxl
"""

from copy import deepcopy
from importlib.resources import files
from os import path

from lxml import etree

from .parser import parse_rw5

# Registros de la plantilla que se conservan como cabecera del JobXML.
CABECERA = ('UnitsRecord', 'NoteRecord', 'CorrectionsRecord',
            'ProjectionRecord', 'CoordinateSystemRecord')

ENCODING_RW5 = 'latin-1'   # SurvCE escribe el '°' de los comentarios en latin-1


def _plantilla_default():
    return path.join(files('plano_y_direcciones'), 'data/template.JXL')


def leer_lineas(ruta, encoding=ENCODING_RW5):
    with open(ruta, encoding=encoding, errors='replace') as f:
        return f.readlines()


def rw5_a_jobxml(lineas, plantilla=None, nombre_trabajo=None, **kwargs_parser):
    """
    Arma un <JOBFile> completo: cabecera de la plantilla + los registros
    traducidos del RW5 dentro de <FieldBook>, y un <Reductions/> vacío.

    kwargs_parser se pasan a parse_rw5 (p.ej. oc_como_ingresado=False).
    """
    parser = etree.XMLParser(remove_blank_text=True)
    arbol = etree.parse(plantilla or _plantilla_default(), parser)
    job = arbol.getroot()
    fb = job.find('FieldBook')

    for r in list(fb):
        if r.tag not in CABECERA:
            fb.remove(r)

    ids = [int(r.get('ID'), 16) for r in fb if r.get('ID')]
    contador_inicial = max(ids, default=0) + 1

    registros = parse_rw5(lineas, contador_inicial=contador_inicial, **kwargs_parser)
    for r in list(registros):
        fb.append(r)

    if job.find('Reductions') is None:
        job.append(etree.Element('Reductions'))

    if nombre_trabajo is not None:
        job.set('jobName', nombre_trabajo)

    return arbol


def leer(ruta, plantilla=None, **kwargs_parser):
    """Lee un .rw5 y devuelve el ElementTree JobXML."""
    nombre = path.splitext(path.basename(ruta))[0]
    return rw5_a_jobxml(leer_lineas(ruta), plantilla, nombre, **kwargs_parser)


def escribir(arbol, salida):
    etree.indent(arbol, space='\t')
    arbol.write(salida, xml_declaration=True, encoding='UTF-8', pretty_print=True)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='rw5-a-jxl',
                                 description='Convierte una libreta RW5 a JobXML (JXL)')
    ap.add_argument('rw5')
    ap.add_argument('-o', '--salida', help='archivo .jxl (default: mismo nombre)')
    ap.add_argument('--plantilla', help='JXL cuya cabecera se usa (default: data/template.JXL)')
    ap.add_argument('--sin-oc-ingresado', action='store_true',
                    help='no escribir como KeyedIn las coordenadas de OC de puntos nuevos')
    a = ap.parse_args(argv)

    salida = a.salida or path.splitext(a.rw5)[0] + '.jxl'
    arbol = leer(a.rw5, a.plantilla, oc_como_ingresado=not a.sin_oc_ingresado)
    escribir(arbol, salida)
    print(f"Escrito {salida}")
