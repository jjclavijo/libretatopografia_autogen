from pathlib import Path

import pytest

ezdxf = pytest.importorskip('ezdxf')

from plano_y_direcciones import dibujo
from plano_y_direcciones.lectores import cargar_libreta

DATOS = Path(__file__).parent / 'datos'


@pytest.mark.parametrize('archivo', ['alto_avellaneda_SO.JXL', 'Completo.rw5'])
def test_dibujar(tmp_path, archivo):
    fb, re = cargar_libreta(str(DATOS / archivo))
    salida = tmp_path / 'salida.dxf'
    estado = dibujo.dibujar_fb_re(fb, re, str(salida))
    assert salida.exists()
    assert estado
    doc = ezdxf.readfile(str(salida))
    assert len(doc.modelspace().query('INSERT')) >= 1


def _capas_de_puntos(ruta):
    doc = ezdxf.readfile(str(ruta))
    out = {}
    for ins in doc.modelspace().query('INSERT'):
        for e in doc.blocks.get(ins.dxf.name).query('POINT'):
            out[e.dxf.layer.upper()] = out.get(e.dxf.layer.upper(), 0) + 1
    return out


def test_capas_del_csv(tmp_path):
    from plano_y_direcciones.lectores import leer_coordenadas, agrupar
    grupos = agrupar(leer_coordenadas(str(DATOS / 'gnss_ejemplo.csv')), 'gnss')

    dibujo.dibujar_csv(grupos, str(tmp_path / 'a.dxf'))
    assert _capas_de_puntos(tmp_path / 'a.dxf') == {'GNSS_PUNTOS': 10, 'REL_LAS_PUNTOS': 1}  # F1 es Laser

    dibujo.dibujar_csv(grupos, str(tmp_path / 'b.dxf'), capa='PRISMA')                      # forzado
    assert _capas_de_puntos(tmp_path / 'b.dxf') == {'REL_PRISM_PUNTOS': 11}


def test_dibujar_csv_y_libreta_juntos(tmp_path):
    from plano_y_direcciones.lectores import leer_coordenadas, agrupar
    csv = tmp_path / 'gnss.csv'
    csv.write_text("P,E,N,Z,D\nG1,2000,5000,50,MOJON\nG2,2010,5010,,\n")
    grupos = agrupar(leer_coordenadas(str(csv)), 'gnss')

    salida = tmp_path / 'gnss.dxf'
    dibujo.dibujar_csv(grupos, str(salida))
    doc = ezdxf.readfile(str(salida))
    blq = doc.blocks.get(doc.modelspace().query('INSERT')[0].dxf.name)
    assert {e.dxf.layer for e in blq} == {'GNSS_puntos', 'GNSS_textos', 'GNSS_cotas', 'GNSS_codigos'}
    assert len(blq.query('TEXT[layer=="GNSS_cotas"]')) == 1    # G2 no tiene cota

    fb, re = cargar_libreta(str(DATOS / 'alto_avellaneda_SO.JXL'))
    dwg = dibujo.iniciar_dibujo()
    dibujo.agregar_coordenadas(dwg, grupos)
    salida2 = tmp_path / 'todo.dxf'
    dibujo.dibujar_fb_re(fb, re, str(salida2), dwg=dwg)
    doc = ezdxf.readfile(str(salida2))
    assert len(doc.modelspace().query('INSERT')) == 1 + 3   # gnss + 3 estaciones
