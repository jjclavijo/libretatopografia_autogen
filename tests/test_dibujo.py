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
