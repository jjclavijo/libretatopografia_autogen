"""
El ejemplo de la estación desvinculada (nbks/estacion_desvinculada.py) tiene
que seguir dando el resultado correcto, con la libreta en JXL y en RW5.
"""
import csv
import importlib.util
import math
from pathlib import Path

import pytest

from plano_y_direcciones import computo
from plano_y_direcciones.lectores import cargar_libreta

RAIZ = Path(__file__).parents[1]
DATOS = RAIZ / 'tests' / 'datos'
NOTEBOOK = RAIZ / 'nbks' / 'estacion_desvinculada.py'


def _correr_notebook(tmp_path, formato):
    src = NOTEBOOK.read_text()
    src = src.replace('value="JobXML (.jxl)"', f'value="{formato}"')
    src = src.replace('Path(mo.notebook_dir())', f'Path({str(NOTEBOOK.parent)!r})')
    copia = tmp_path / 'nb.py'
    copia.write_text(src)
    spec = importlib.util.spec_from_file_location('nb_tres', copia)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    _, defs = m.app.run()
    return defs


@pytest.mark.parametrize('formato', ['JobXML (.jxl)', 'RW5 (.rw5)'])
def test_vinculacion_por_helmert(tmp_path, formato):
    d = _correr_notebook(tmp_path, formato)
    assert d['error_e3'] < 0.005                    # E3 a menos de 5 mm
    assert abs(d['error_az_e3']) < 10               # cero del círculo a menos de 10"
    assert d['error_max_planta'] < 10               # mm, todos los puntos
    assert d['error_cortes']['A1'] < 0.02           # corte de direcciones
    assert d['error_cortes']['T1'] < 0.03
    assert [c[0] for c in d['cambios_jxl']] == ['300', '301']
    r = d['resultado_reseccion']                     # maqueta
    assert math.hypot(r['E'] - 5165, r['N'] - 9990) < 0.01


def test_jxl_original_no_se_modifica(tmp_path):
    d = _correr_notebook(tmp_path, 'JobXML (.jxl)')
    fb = d['fb']
    g = fb.xpath('PointRecord[Name="300" and Grid]/Grid')[0]
    assert float(g.findtext('East')) == 1000.0       # el corregido es una copia


def test_rw5_altura_de_reflector_de_la_orientacion():
    """Un LS antes del BK fija la altura del reflector de la visual a la orientación."""
    with open(DATOS / 'tres_estaciones_verdad.csv') as f:
        verdad = {r['Punto']: float(r['Cota']) for r in csv.DictReader(f)}
    fb, re = cargar_libreta(str(DATOS / 'tres_estaciones.rw5'))
    estaciones, _ = computo.calcular_libreta(fb, re)
    controles = [r for _, _, rs in estaciones for r in rs if r.get('clasificacion') == 'BackSight']
    assert controles
    for r in controles:
        assert abs(r['coordenada'][2] - verdad[r['nombre']]) < 0.02
