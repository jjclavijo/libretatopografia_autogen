"""
Tests del estado dinámico y del reprocesamiento.

Correr con:  uv run pytest
"""
from pathlib import Path

import pytest

from plano_y_direcciones import computo
from plano_y_direcciones import estado as es
from plano_y_direcciones.lectores import cargar_libreta, libreta_de_arbol, rw5

DATOS = Path(__file__).parent / 'datos'
JXL = DATOS / 'alto_avellaneda_SO.JXL'
RW5 = DATOS / 'Completo.rw5'


def _cerca(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


# ---------------------------------------------------------------------------
# estado.py
# ---------------------------------------------------------------------------

def _reg(nombre, coord, **kw):
    r = {'id': 'x', 'tipo': 'DirectReading', 'nombre': nombre, 'coordenada': coord,
         'estacion_id': 'e', 'clasificacion': 'Normal'}
    r.update(kw)
    return r


def test_actualizar_estado_no_muta():
    e0 = {}
    e1 = es.actualizar_estado(e0, _reg('A', [1, 2, 3]))
    assert e0 == {}
    assert e1['A'].coord == (1, 2, 3)
    assert e1['A'].origen == es.RECALCULADO


def test_politica_primera():
    e = es.actualizar_estado({}, _reg('A', [1, 2, 3], id='p1'))
    e = es.actualizar_estado(e, _reg('A', [9, 9, 9], id='p2'))
    assert e['A'].coord == (1, 2, 3)
    assert e['A'].registro_id == 'p1'


def test_forzado_no_se_pisa():
    e = es.estado_desde_coords({'A': (5, 5, 5)})
    e = es.actualizar_estado(e, _reg('A', [1, 2, 3]))
    assert e['A'].coord == (5, 5, 5)
    assert e['A'].origen == es.FORZADO


@pytest.mark.parametrize('reg', [
    _reg('A', [1, 2, 3], clasificacion='BackSight'),   # visual de control
    _reg('A', [1, 2, 3], tipo='AngleOnly'),
    _reg('A', [1, None, 3]),
    {'id': 'x', 'tipo': 'DirectReading', 'nombre': 'A', 'coordenada': [1, 2, 3]},  # sin estación
])
def test_registros_que_no_aportan(reg):
    assert es.actualizar_estado({}, reg) == {}


def test_politica_desconocida():
    e = es.actualizar_estado({}, _reg('A', [1, 2, 3]))
    with pytest.raises(NotImplementedError):
        es.actualizar_estado(e, _reg('A', [9, 9, 9]), politica='promedio')


# ---------------------------------------------------------------------------
# Poligonal sintética en RW5: la estación 3 se mide desde la 1.
# Sin estado dinámico la estación 3 no tiene coordenadas (no hay Reductions).
# ---------------------------------------------------------------------------

POLIGONAL = """\
SP,PN1,N 1000.0000,E 1000.0000,EL10.0000,--ET1
SP,PN2,N 1100.0000,E 1000.0000,EL10.0000,--REF
--P.C. mm Applied: 0.0000 (Reflectorless:foresight)
OC,OP1,N 1000.00000,E 1000.00000,EL10.000,--ET1
LS,HI1.5000,HR1.5000
BK,OP1,BP2,BS0.0000,BC0.0000
SS,OP1,FP3,AR90.0000,ZE90.0000,SD100.000000,--ET3
OC,OP3,N 9999.00000,E 9999.00000,EL99.000,--ET3
LS,HI1.4000,HR1.6000
BK,OP3,BP1,BS0.0000,BC0.0000
SS,OP3,FP4,AR90.0000,ZE90.0000,SD50.000000,--P4
OC,OP7,N 2000.00000,E 2000.00000,EL20.000,--ET7
LS,HI1.0000,HR1.0000
BK,OP7,BP1,BS0.0000,BC0.0000
SS,OP7,FP8,AR0.0000,ZE90.0000,SD10.000000,--P8
"""


@pytest.fixture
def poligonal():
    arbol = rw5.rw5_a_jobxml(POLIGONAL.splitlines())
    return libreta_de_arbol(arbol)


def _por_nombre(registros):
    return {r['nombre']: r for r in registros if r.get('codigo') != 'Estacion'}


def test_poligonal_propaga(poligonal):
    fb, re = poligonal
    estaciones, estado = computo.calcular_libreta(fb, re)
    regs = _por_nombre(r for _, _, rs in estaciones for r in rs)

    # 3: desde 1, orientado a 2 (norte), 90° -> este, 100 m, HI = HR
    assert _cerca(regs['3']['coordenada'], [1100, 1000, 10])
    # 4: desde 3 (recalculado, NO las coords 9999 del OC), orientado a 1
    #    (oeste), 90° -> norte, 50 m, HI 1.4 - HR 1.6
    assert _cerca(regs['4']['coordenada'], [1100, 1050, 9.8])
    assert estado['3'].origen == es.RECALCULADO


def test_poligonal_registro_estacion(poligonal):
    fb, re = poligonal
    estaciones, _ = computo.calcular_libreta(fb, re)
    reg_est = {r['nombre']: r for _, r, _ in estaciones}
    assert _cerca(reg_est['3']['coordenada'], [1100, 1000, 10])


def test_oc_de_punto_nuevo_es_ingresado(poligonal):
    fb, re = poligonal
    # el OC 7 no se había visto: se escribió como KeyedIn
    assert fb.xpath('PointRecord[Name="7" and Grid]')
    # el OC 3 sí se había medido: no se escribió
    assert not fb.xpath('PointRecord[Name="3" and Grid]')
    estaciones, _ = computo.calcular_libreta(fb, re)
    regs = _por_nombre(r for _, _, rs in estaciones for r in rs)
    # 7 orientado a 1: az = atan2(-1000, -1000) = 225°, AR0 -> 225°
    d = 10 / 2 ** 0.5
    assert _cerca(regs['8']['coordenada'], [2000 - d, 2000 - d, 20])


def test_bk_sin_pc_backsight(poligonal):
    fb, _ = poligonal
    # antes fallaba: no había --P.C. para el backsight
    assert len(fb.xpath('BackBearingRecord')) == 3


def test_fijar_estacion_reemplaza_ingresado(poligonal):
    fb, re = poligonal
    estaciones, _ = computo.calcular_libreta(fb, re, estado_inicial={'1': (1000, 1000, 11)})
    regs = _por_nombre(r for _, _, rs in estaciones for r in rs)
    # sube 1 m la estación 1 -> sube 1 m todo lo que cuelga de ella
    assert _cerca(regs['3']['coordenada'], [1100, 1000, 11])
    assert _cerca(regs['4']['coordenada'], [1100, 1050, 10.8])


# ---------------------------------------------------------------------------
# JXL real
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def jxl():
    return cargar_libreta(str(JXL))


def _reductions(re):
    out = {}
    for p in re.xpath('Point'):
        g = [p.findtext('Grid/' + k) for k in ('East', 'North', 'Elevation')]
        if all(g):
            out[p.findtext('ID')] = [float(x) for x in g]
    return out


def test_jxl_coincide_con_reductions(jxl):
    fb, re = jxl
    red = _reductions(re)
    registros = computo.procesar_libreta(fb, re)
    comparados = 0
    for r in registros:
        if r.get('tipo') == 'DirectReading' and r.get('id') in red and r.get('coordenada'):
            assert _cerca(r['coordenada'], red[r['id']], tol=1e-3), r['nombre']
            comparados += 1
    assert comparados > 900


def test_jxl_fijar_estacion_traslada(jxl):
    fb, re = jxl
    base, _ = computo.calcular_libreta(fb, re)
    mov, _ = computo.calcular_libreta(fb, re, estado_inicial={'1': (2010, 5020, 51)})
    # La estación 1 está orientada por azimut: mover la estación es una traslación pura
    (s0, e0, r0), (s1, e1, r1) = base[0], mov[0]
    assert s0 == s1 == '0000000a'
    assert _cerca(e1['coordenada'], [2010, 5020, 51])
    n = 0
    for a, b in zip(r0, r1):
        if a.get('tipo') == 'DirectReading' and a.get('coordenada'):
            assert _cerca([y - x for x, y in zip(a['coordenada'], b['coordenada'])], [10, 20, 1])
            n += 1
    assert n > 600


def test_jxl_resecciones_no_pisan(jxl):
    fb, re = jxl
    _, estado = computo.calcular_libreta(fb, re)
    # '7' se mide desde la estación 1 y después dos veces como visual
    # (BackSight) de la resección 857: se queda la de la estación 1.
    assert estado['7'].registro_id == '00000016'
    assert estado['181'].registro_id == '000000c4'


def test_politica_primera_en_poligonal():
    lineas = POLIGONAL.splitlines()
    i = lineas.index('SS,OP1,FP3,AR90.0000,ZE90.0000,SD100.000000,--ET3')
    lineas.insert(i + 1, 'SS,OP1,FP3,AR90.0000,ZE90.0000,SD100.500000,--ET3')
    fb, re = libreta_de_arbol(rw5.rw5_a_jobxml(lineas))
    estaciones, estado = computo.calcular_libreta(fb, re)
    regs = _por_nombre(r for _, _, rs in estaciones for r in rs)
    assert _cerca(estado['3'].coord, [1100, 1000, 10])           # la primera
    assert _cerca(regs['4']['coordenada'], [1100, 1050, 9.8])


# ---------------------------------------------------------------------------
# RW5 real
# ---------------------------------------------------------------------------

def test_rw5_completo():
    fb, re = cargar_libreta(str(RW5))
    assert len(fb.xpath('StationRecord')) == 3
    assert len(fb.xpath('PointRecord[StationID]')) == 663   # 661 SS + 2 BD
    ids = fb.xpath('*/@ID')
    assert len(ids) == len(set(ids)), "IDs repetidos"
    registros = computo.procesar_libreta(fb, re)
    sin = [r for r in registros if r.get('error')]
    assert not sin
    # primera visual (AngleOnly) del 1 hacia el 2: azimut ~230°14'51"
    from math import atan2, degrees
    d = next(r for r in registros if r.get('tipo') == 'AngleOnly')
    (x0, y0, _), (x1, y1, _) = d['salida'], d['llegada']
    assert abs(degrees(atan2(x1 - x0, y1 - y0)) % 360 - (230 + 14 / 60 + 51 / 3600)) < 1e-3
