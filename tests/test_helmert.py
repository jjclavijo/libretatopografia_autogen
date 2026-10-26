import math
from pathlib import Path

import numpy as np
import pytest

from plano_y_direcciones import helmert, exportar, computo
from plano_y_direcciones.transformar import transformer, transformar_registro, componer, traslacion
from plano_y_direcciones.lectores import (cargar_libreta, cargar_puntos, leer_coordenadas,
                                          coordenadas_a_estado)

DATOS = Path(__file__).parent / 'datos'

# Puntos locales y su imagen por un Helmert conocido, en coordenadas grandes
LOCAL = {
    'A': (1000.0, 1000.0, 10.0),
    'B': (1100.0, 1010.0, 12.0),
    'C': (1050.0, 1200.0, 9.0),
    'D': (980.0, 1150.0, 11.5),
}
S = 1 + 40e-6
GIRO = math.radians(25.0)          # antihorario
T = (6372000.0, 6163000.0, -30.0)


def _verdadera(e, n, z):
    E = T[0] + S * (math.cos(GIRO) * e - math.sin(GIRO) * n)
    N = T[1] + S * (math.sin(GIRO) * e + math.cos(GIRO) * n)
    return E, N, z + T[2]


DESTINO = {k: _verdadera(*v) for k, v in LOCAL.items()}


def _cerca(a, b, tol=1e-6):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def test_2d_recupera_parametros():
    r = helmert.ajustar(LOCAL, DESTINO, modo='2D')
    assert abs(r.ppm - 40) < 1e-3
    assert abs(r.giro - 25.0) < 1e-7
    assert r.rms_planta < 1e-6 and r.rms_z < 1e-6
    for k, v in LOCAL.items():
        assert _cerca(r.funcion(*v), DESTINO[k])


def test_2d_rigida_escala_1():
    r = helmert.ajustar(LOCAL, DESTINO, modo='2D-rigida')
    assert r.s == 1.0
    assert abs(r.giro - 25.0) < 1e-6
    assert r.rms_planta > 0.001        # los 40 ppm quedan como residuo


def test_3d_recupera():
    # rotación 3D pequeña alrededor de un eje inclinado
    eje = np.array([0.1, -0.2, 1.0]); eje /= np.linalg.norm(eje)
    a = math.radians(10)
    K = np.array([[0, -eje[2], eje[1]], [eje[2], 0, -eje[0]], [-eje[1], eje[0], 0]])
    Rv = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
    dst = {k: tuple(np.array(T) + 1.00002 * Rv @ np.array(v)) for k, v in LOCAL.items()}
    r = helmert.ajustar(LOCAL, dst, modo='3D')
    assert abs(r.s - 1.00002) < 1e-9
    assert np.allclose(np.array(r.R), Rv, atol=1e-9)
    for k, v in LOCAL.items():
        assert _cerca(r.funcion(*v), dst[k], 1e-6)
        assert _cerca(r.funcion.inversa(*dst[k]), v, 1e-6)


def test_inversa_2d():
    r = helmert.ajustar(LOCAL, DESTINO, modo='2D')
    for v in LOCAL.values():
        assert _cerca(r.funcion.inversa(*r.funcion(*v)), v, 1e-8)


def test_sin_cota():
    r = helmert.ajustar(LOCAL, DESTINO, modo='2D')
    E, N, Z = r.funcion(1000.0, 1000.0)
    assert Z is None and _cerca((E, N), DESTINO['A'][:2])


def test_pocos_puntos():
    with pytest.raises(ValueError):
        helmert.ajustar(LOCAL, DESTINO, pares=[('A', 'A')], modo='2D')


def test_equivalencias():
    dst = {'X' + k: v for k, v in DESTINO.items()}
    pares = helmert.pares_comunes(LOCAL, dst, {'A': 'XA', 'B': 'XB', 'C': 'XC'})
    assert pares == [('A', 'XA'), ('B', 'XB'), ('C', 'XC')]


def test_codigo_autocontenido():
    """El código generado se ejecuta sin imports y da lo mismo que la función."""
    r = helmert.ajustar(LOCAL, DESTINO, modo='2D')
    codigo = r.codigo('mi_helmert')
    assert 'import' not in codigo
    ns = {'__builtins__': __builtins__}
    exec(codigo, ns)
    f = ns['mi_helmert']
    for v in LOCAL.values():
        assert f(*v) == r.funcion(*v)
    # sirve con arrays / columnas
    e = np.array([v[0] for v in LOCAL.values()])
    n = np.array([v[1] for v in LOCAL.values()])
    E, N, _ = f(e, n, None)
    assert np.allclose(E, [DESTINO[k][0] for k in LOCAL])
    with pytest.raises(ValueError):
        r.codigo('no es nombre')


def test_transformer_no_muta():
    reg = {'tipo': 'AngleOnly', 'nombre': 'x', 'salida': [0, 0, 0], 'llegada': [1, 0, 0]}
    t = transformer(traslacion(10, 20, 1))
    nuevo = t(reg)
    assert reg['salida'] == [0, 0, 0]
    assert nuevo['salida'] == [10, 20, 1] and nuevo['llegada'] == [11, 20, 1]
    assert transformar_registro(traslacion(1, 1), {'coordenada': [0, 0, None]})['coordenada'] == [1, 1, None]
    assert componer(traslacion(1), traslacion(2))(0, 0, 0) == (3, 0, 0)


# ---------------------------------------------------------------------------
# Con los datos de ejemplo (gnss_ejemplo.csv es sintético, ver LEEME.md)
# ---------------------------------------------------------------------------

def test_ejemplo_rw5_gnss():
    fb, re = cargar_libreta(str(DATOS / 'Completo.rw5'))
    gnss = leer_coordenadas(str(DATOS / 'gnss_ejemplo.csv'))
    assert {r['nombre']: r['capa'] for r in gnss}['F1'] == 'LASER'

    fijar = coordenadas_a_estado(gnss, renombrar={'ET1': '1', 'ET2': '2'},
                                 solo=computo.nombres_estaciones_y_orientaciones(fb))
    assert set(fijar) == {'1', '2'}
    puntos, _ = computo.puntos_de_libreta(fb, re, fijar)
    g = {r['nombre']: r['coordenada'] for r in gnss}
    for n in ('5', '6', '291', '399', '490', '30'):          # control
        d = math.hypot(puntos[n][0] - g[n][0], puntos[n][1] - g[n][1])
        assert d < 0.03, (n, d)

    local = cargar_puntos(str(DATOS / 'Completo.rw5'))
    pares = helmert.pares_comunes(local, g, {'1': 'ET1', '2': 'ET2'})
    r = helmert.ajustar(local, g, pares, modo='2D')
    assert abs(r.giro_azimut - 31.5) < 0.02
    assert abs(r.ppm - 25) < 15
    assert r.rms_planta < 0.015


def test_cargar_puntos_promediando_y_por_codigo():
    rw5 = str(DATOS / 'Completo.rw5')
    fb, re = cargar_libreta(rw5)
    regs = [r for r in computo.procesar_libreta(fb, re)
            if 'id' in r and r['tipo'] == 'DirectReading' and r['codigo'] == 'BLACK']
    assert len(regs) > 1
    por_codigo = cargar_puntos(rw5, clave='codigo')
    esperado = np.mean([r['coordenada'] for r in regs], axis=0)
    assert np.allclose(por_codigo['BLACK'], esperado)
    # por nombre, promediar no cambia puntos medidos una sola vez ni los ingresados
    prom = cargar_puntos(rw5, promediar=True)
    normal = cargar_puntos(rw5)
    assert np.allclose(prom['5'], normal['5'])
    assert np.allclose(prom['1'], normal['1'])


def test_exportar_y_releer(tmp_path):
    fb, re = cargar_libreta(str(DATOS / 'Completo.rw5'))
    regs = computo.procesar_libreta(fb, re, transformer=transformer(traslacion(100, 200, 3)))
    regs += leer_coordenadas(str(DATOS / 'gnss_ejemplo.csv'))
    ruta = tmp_path / 'todo.csv'
    exportar.a_csv(regs, ruta)
    df = exportar.a_dataframe(regs)
    assert set(df['capa']) >= {'ESTACION', 'PRISMA', 'LASER', 'DIR', 'GNSS'}
    assert df.loc[df['capa'] == 'DIR', 'E'].isna().all()
    assert df.loc[df['capa'] == 'DIR', 'E_dir'].notna().all()
    assert df.loc[df['capa'] == 'ESTACION', 'E'].iloc[0] == pytest.approx(2020.263 + 100)

    vuelta = leer_coordenadas(str(ruta))        # las direcciones no tienen E/N: se saltean
    capas = {r['capa'] for r in vuelta}
    assert capas == {'PRISMA', 'LASER', 'GNSS'}
    assert len(vuelta) == (df['E'].notna()).sum()
    assert exportar.a_csv(regs[:3]).startswith('origen,capa,')
