import warnings

import pytest

from plano_y_direcciones import computo
from plano_y_direcciones.lectores import (leer_coordenadas, agrupar, coordenadas_a_estado,
                                          libreta_de_arbol, rw5)


def _archivo(tmp_path, nombre, texto, encoding='utf-8'):
    p = tmp_path / nombre
    p.write_text(texto, encoding=encoding)
    return str(p)


def test_formato_csv_2_dxf(tmp_path):
    # el formato que usaba el viejo csv_2_dxf.py
    r = leer_coordenadas(_archivo(tmp_path, 'a.csv',
        "PID,N,E,Z,TEXT,Conf_Horz_Levt\n"
        "1,5000.10,2000.20,50.30,MOJON,0.012\n"
        "2,5001.00,2001.00,50.00,,0.4\n"))
    assert [x['nombre'] for x in r] == ['1', '2']
    assert r[0]['coordenada'] == [2000.20, 5000.10, 50.30]
    assert r[0]['codigo'] == 'MOJON'
    assert r[1]['codigo'] is None
    assert r[0]['extra'] == {'Conf_Horz_Levt': '0.012'}
    assert r[0]['tipo'] == 'Coordinates'


def test_castellano_punto_y_coma_coma_decimal(tmp_path):
    r = leer_coordenadas(_archivo(tmp_path, 'b.csv',
        "Punto;Este;Norte;Cota;Código\n"
        "E1;2000,5;5000,25;49,9;ESTACION\n"))
    assert r[0]['nombre'] == 'E1'
    assert r[0]['coordenada'] == [2000.5, 5000.25, 49.9]
    assert r[0]['codigo'] == 'ESTACION'


def test_sin_encabezado_pnezd_por_defecto(tmp_path):
    ruta = _archivo(tmp_path, 'c.csv',
        "1,5000.10,2000.20,50.30,MOJON\n"
        "2,5001.00,2001.00,50.00,ARBOL\n")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter('always')
        r = leer_coordenadas(ruta)
    assert any('PNEZD' in str(x.message) for x in w)
    assert len(r) == 2                                   # la primera fila no se pierde
    assert r[0]['coordenada'] == [2000.20, 5000.10, 50.30]


def test_orden_explicito(tmp_path):
    r = leer_coordenadas(_archivo(tmp_path, 'd.txt',
        "1 2000.20 5000.10 50.30 MOJON\n"), orden='PENZD', sep=r'\s+')
    assert r[0]['coordenada'] == [2000.20, 5000.10, 50.30]
    assert r[0]['codigo'] == 'MOJON'


def test_orden_con_columna_ignorada(tmp_path):
    r = leer_coordenadas(_archivo(tmp_path, 'e.csv', "1,xx,2000,5000\n"), orden='P-EN')
    assert r[0]['coordenada'] == [2000.0, 5000.0, None]


def test_columnas_a_mano_y_sin_cota(tmp_path):
    r = leer_coordenadas(_archivo(tmp_path, 'f.csv',
        "nro,coordX,coordY\n7,2000,5000\n,,\n"),
        columnas={'nombre': 'nro', 'este': 'coordX', 'norte': 'coordY'})
    assert len(r) == 1                                   # fila vacía descartada
    assert r[0]['coordenada'] == [2000.0, 5000.0, None]


def test_sin_este_norte_da_error(tmp_path):
    with pytest.raises(ValueError):
        leer_coordenadas(_archivo(tmp_path, 'g.csv', "foo,bar\nhola,chau\n"))


def test_agrupar(tmp_path):
    r = leer_coordenadas(_archivo(tmp_path, 'h.csv',
        "P,E,N,Z,base\n1,0,0,0,B1\n2,1,1,1,B2\n3,2,2,2,B1\n"), grupo='base')
    g = dict(agrupar(r))
    assert [x['nombre'] for x in g['B1']] == ['1', '3']
    assert list(dict(agrupar(leer_coordenadas(_archivo(tmp_path, 'i.csv', "P,E,N\n1,0,0\n")),
                            nombre_default='gnss'))) == ['gnss']


def test_fijar_estacion_desde_csv(tmp_path):
    """Estación medida con GNSS fija el reprocesamiento de la libreta."""
    from test_estado import POLIGONAL, _por_nombre, _cerca
    gnss = leer_coordenadas(_archivo(tmp_path, 'gnss.csv',
        "P,E,N,Z\n1,1000,1000,11\n9,0,0,\n"))
    with warnings.catch_warnings(record=True):
        warnings.simplefilter('always')
        fijar = coordenadas_a_estado(gnss)
    assert fijar == {'1': (1000.0, 1000.0, 11.0)}       # el 9 no tiene cota
    fb, re = libreta_de_arbol(rw5.rw5_a_jobxml(POLIGONAL.splitlines()))
    estaciones, _ = computo.calcular_libreta(fb, re, estado_inicial=fijar)
    regs = _por_nombre(r for _, _, rs in estaciones for r in rs)
    assert _cerca(regs['4']['coordenada'], [1100, 1050, 10.8])
