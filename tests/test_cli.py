import csv
import io
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from plano_y_direcciones import cli, dibujo, helmert
from plano_y_direcciones.lectores import cargar_puntos

DATOS = Path(__file__).parent / 'datos'
RW5 = str(DATOS / 'Completo.rw5')


def _calcular(*args):
    buf = io.StringIO()
    with redirect_stdout(buf):
        cli.main(['calcular', RW5, *args])
    return list(csv.DictReader(io.StringIO(buf.getvalue())))


@pytest.mark.parametrize('cmd', [[], ['dibujar'], ['calcular'], ['csv'], ['rw5-a-jxl']])
def test_help(cmd, capsys):
    with pytest.raises(SystemExit) as e:
        cli.main([*cmd, '--help'])
    assert e.value.code == 0
    assert 'ejemplo' in capsys.readouterr().out


def test_filtros():
    todo = _calcular()
    sin_dir = _calcular('--sin-direcciones')
    solo_black = _calcular('--codigos', 'BLACK')
    sin_black = _calcular('--excluir-codigos', 'BLACK,XXX')
    assert any(f['tipo'] == 'AngleOnly' for f in todo)
    assert not any(f['tipo'] == 'AngleOnly' for f in sin_dir)
    assert {f['codigo'] for f in solo_black} == {'BLACK', 'Estacion'}   # la estación queda
    assert len(sin_black) == len(todo) - sum(f['codigo'] == 'BLACK' for f in todo)


def test_transformacion_desde_archivo(tmp_path):
    a = cargar_puntos(RW5)
    b = cargar_puntos(str(DATOS / 'gnss_ejemplo.csv'))
    r = helmert.ajustar(a, b, helmert.pares_comunes(a, b, {'1': 'ET1', '2': 'ET2'}), modo='2D')
    archivo = tmp_path / 'h.py'
    archivo.write_text(r.codigo('helmert_local_a_gk'))

    local = {f['nombre']: f for f in _calcular() if f['tipo'] == 'DirectReading'}
    gk = {f['nombre']: f for f in _calcular('--transformacion', str(archivo)) if f['tipo'] == 'DirectReading'}
    gk2 = _calcular('--transformacion', f'{archivo}:helmert_local_a_gk')
    E, N, _ = r.funcion(float(local['5']['E']), float(local['5']['N']), float(local['5']['Z']))
    assert float(gk['5']['E']) == pytest.approx(E, abs=5e-4)
    assert float(gk['5']['N']) == pytest.approx(N, abs=5e-4)
    assert len([f for f in gk2 if f['tipo'] == 'DirectReading']) >= len(gk)

    with pytest.raises(SystemExit):
        _calcular('--transformacion', f'{archivo}:no_existe')


def test_estilo_dxf(tmp_path):
    ezdxf = pytest.importorskip('ezdxf')
    antes = dict(dibujo.CONFIG)
    try:
        cli.main(['dibujar', RW5, '-o', str(tmp_path / 'a.dxf'), '--alto-texto', '0.2', '--decimales', '1'])
        doc = ezdxf.readfile(str(tmp_path / 'a.dxf'))
        textos = [e for i in doc.modelspace().query('INSERT')
                  for e in doc.blocks.get(i.dxf.name).query('TEXT')]
        assert {t.dxf.height for t in textos if not t.dxf.layer.upper().startswith('REL_DIR')} == {0.2}
        cotas = [t.dxf.text for t in textos if t.dxf.layer.upper().endswith('COTAS')]
        assert all(len(c.split('.')[1]) == 1 for c in cotas)
    finally:
        dibujo.CONFIG.clear()
        dibujo.CONFIG.update(antes)
