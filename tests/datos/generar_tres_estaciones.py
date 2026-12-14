"""
Genera el ejemplo sintético de tres estaciones, con la estación 3 desvinculada.

    uv run python tests/datos/generar_tres_estaciones.py

Escribe en esta carpeta:
    tres_estaciones.rw5          libreta de campo (formato SurvCE)
    tres_estaciones.jxl          la misma, traducida a JobXML con lectores.rw5
    tres_estaciones_verdad.csv   coordenadas verdaderas de todo (para comprobar)

Escenario (marco "obra", metros):
  E1   estación con coordenadas cargadas, orientada a REF (también cargada).
  E2   medida desde E1 (poligonal), orientada a E1.
  E3   DESVINCULADA: en campo no se sabía dónde estaba. Se cargaron coordenadas
       supuestas 300 = (1000, 1000, 100) y una orientación supuesta 301 al
       "norte" de 300, con el círculo horizontal en 0 hacia 301. En realidad
       E3 está en otro lugar y ese "norte" apunta a un azimut cualquiera.
  C1..C4  puntos comunes con prisma, medidos desde E1/E2 y también desde E3.
  L..     detalle con láser, propio de cada estación.
  A1, T1  antena y torre: sólo direcciones, sin distancia (AngleOnly).
"""
import csv
import math
import random
import sys
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parents[1] / 'src'))

from plano_y_direcciones.lectores import rw5  # noqa: E402

random.seed(20261214)

# --------------------------------------------------------------------------
# Verdad
# --------------------------------------------------------------------------
VERDAD = {
    # nombre: (E, N, Z, rol)
    'E1':  (5000.000, 10000.000, 20.000, 'estacion'),
    'REF': (4990.000, 10180.000, 21.000, 'referencia'),
    'E2':  (5085.000, 10055.000, 20.800, 'estacion'),
    'E3':  (5165.000,  9990.000, 19.600, 'estacion'),
    'C1':  (5120.000, 10030.000, 20.300, 'comun'),
    'C2':  (5135.000,  9960.000, 19.900, 'comun'),
    'C3':  (5150.000, 10045.000, 20.700, 'comun'),
    'C4':  (5110.000,  9985.000, 20.050, 'comun'),
    'L11': (5020.000, 10015.000, 20.150, 'detalle'),
    'L12': (5045.000, 10012.000, 20.250, 'detalle'),
    'L13': (5048.000, 10040.000, 20.400, 'detalle'),
    'L14': (5022.000, 10043.000, 20.300, 'detalle'),
    'L21': (5070.000, 10080.000, 21.100, 'detalle'),
    'L22': (5100.000, 10085.000, 21.300, 'detalle'),
    'L23': (5105.000, 10070.000, 21.000, 'detalle'),
    'L31': (5180.000, 10010.000, 19.800, 'detalle'),
    'L32': (5205.000, 10015.000, 19.700, 'detalle'),
    'L33': (5210.000,  9975.000, 19.450, 'detalle'),
    'L34': (5185.000,  9965.000, 19.500, 'detalle'),
    'L35': (5195.000,  9990.000, 19.600, 'detalle'),
    'A1':  (5100.000, 10140.000, 45.000, 'direccion'),
    'T1':  (5230.000,  9925.000, 38.000, 'direccion'),
}

# Orientación real del círculo de E3: el "0" que en campo se tomó como norte
# apunta en realidad a este azimut.
AZIMUT_CERO_E3 = 63 + 17 / 60 + 25 / 3600
E3_SUPUESTA = (1000.000, 1000.000, 100.000)
OR_E3_SUPUESTA = (1000.000, 1100.000, 100.000)

HI = {'E1': 1.550, 'E2': 1.480, 'E3': 1.620}
HR_PRISMA = 1.800

SIGMA_ANG = 3.0      # segundos
SIGMA_CEN = 5.0      # segundos
SIGMA_DIST = (0.002, 2e-6)   # 2 mm + 2 ppm


def azimut(de, a):
    return math.degrees(math.atan2(a[0] - de[0], a[1] - de[1])) % 360


def dms(grados):
    """Formato RW5 DDD.MMSS con segundos enteros (como lo lee lectores.rw5)."""
    grados %= 360
    s = round(grados * 3600)
    g, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{g % 360}.{m:02d}{s:02d}"


def observacion(est, pto, hi, hr, circulo_cero, con_distancia=True):
    E, N, Z = VERDAD[est][:3]
    p = VERDAD[pto][:3]
    dh = math.hypot(p[0] - E, p[1] - N)
    dv = (p[2] + hr) - (Z + hi)
    sd = math.hypot(dh, dv)
    ar = azimut((E, N), p) - circulo_cero + random.gauss(0, SIGMA_ANG) / 3600
    ze = math.degrees(math.atan2(dh, dv)) + random.gauss(0, SIGMA_CEN) / 3600
    sd += random.gauss(0, SIGMA_DIST[0] + SIGMA_DIST[1] * sd)
    sd_txt = f"{sd:.4f}" if con_distancia else ""
    return f"AR{dms(ar)},ZE{dms(ze)},SD{sd_txt}"


def estacion(lineas, nombre_rw5, est, back_rw5, back_verdad, circulo_cero,
             prismas, laser, direcciones, back_check=False):
    hi = HI[est]
    lineas.append('--P.C. mm Applied: 0.0000 (Prism:backsight)')
    E, N, Z = VERDAD[est][:3] if est != 'E3' else E3_SUPUESTA
    lineas.append(f"OC,OP{nombre_rw5},N {N:.4f},E {E:.4f},EL{Z:.4f},--{est}")
    lineas.append(f"LS,HI{hi:.4f},HR{HR_PRISMA:.4f}")
    lineas.append(f"BK,OP{nombre_rw5},BP{back_rw5},BS0.0000,BC0.0000")
    if back_check:
        lineas.append(f"BD,OP{nombre_rw5},FP{back_rw5},"
                      f"{observacion(est, back_verdad, hi, HR_PRISMA, circulo_cero)},--control")
    lineas.append('--P.C. mm Applied: 0.0000 (Prism:foresight)')
    lineas.append(f"LS,HI{hi:.4f},HR{HR_PRISMA:.4f}")
    for p in prismas:
        lineas.append(f"SS,OP{nombre_rw5},FP{p},{observacion(est, p, hi, HR_PRISMA, circulo_cero)},--{p}")
    lineas.append('--P.C. mm Applied: 0.0000 (Reflectorless:foresight)')
    lineas.append(f"LS,HI{hi:.4f},HR0.0000")
    for p in laser:
        lineas.append(f"SS,OP{nombre_rw5},FP{p},{observacion(est, p, hi, 0.0, circulo_cero)},--detalle")
    for p in direcciones:
        lineas.append(f"SS,OP{nombre_rw5},FP{p},"
                      f"{observacion(est, p, hi, 0.0, circulo_cero, con_distancia=False)},--{p}")


def agregar_reductions(arbol):
    """
    Lo que la colectora habría calculado en campo (como un JXL de Survey Pro):
    un <Point> por nombre en <Reductions>. Los de E3 quedan en el marco
    supuesto, como pasaría en la realidad.
    """
    from lxml import etree
    from plano_y_direcciones import computo
    from plano_y_direcciones.lectores import libreta_de_arbol

    fb, _ = libreta_de_arbol(arbol)
    raiz = arbol.getroot()
    re = raiz.find('Reductions')
    estaciones, _ = computo.calcular_libreta(fb, re)

    vistos = set()

    def punto(id_, nombre, codigo, metodo, e, n, z):
        if nombre in vistos:
            return
        vistos.add(nombre)
        p = etree.SubElement(re, 'Point')
        for tag, val in (('ID', id_), ('Name', nombre), ('Code', codigo or ''),
                         ('SurveyMethod', metodo), ('Classification', 'Normal')):
            etree.SubElement(p, tag).text = val
        g = etree.SubElement(p, 'Grid')
        etree.SubElement(g, 'North').text = f"{n:.4f}"
        etree.SubElement(g, 'East').text = f"{e:.4f}"
        etree.SubElement(g, 'Elevation').text = f"{z:.4f}"

    for pr in fb.xpath('PointRecord[Grid]'):
        punto(pr.get('ID'), pr.findtext('Name'), pr.findtext('Code'), 'KeyedIn',
              float(pr.findtext('Grid/East')), float(pr.findtext('Grid/North')),
              float(pr.findtext('Grid/Elevation')))
    for _, _, regs in estaciones:
        for r in regs:
            if r['tipo'] == 'DirectReading' and r.get('clasificacion') != 'BackSight':
                punto(r['id'], r['nombre'], r['codigo'], 'Fix', *r['coordenada'])


def main():
    l = ['JB,NMtres_estaciones,DT12-14-2026,TM09:00:00',
         'MO,AD0,UN2,SF1.00000000,EC0,EO0.0,AU0']
    # Puntos cargados: E1 y REF (vinculadas); 300 y 301 (supuestas, E3)
    for n, (e, nn, z) in (('E1', VERDAD['E1'][:3]), ('REF', VERDAD['REF'][:3]),
                          ('300', E3_SUPUESTA), ('301', OR_E3_SUPUESTA)):
        cod = {'E1': 'ESTACION', 'REF': 'REFERENCIA', '300': 'E3 SUPUESTA',
               '301': 'NORTE SUPUESTO E3'}[n]
        l.append(f"SP,PN{n},N {nn:.4f},E {e:.4f},EL{z:.4f},--{cod}")

    cero_e1 = azimut(VERDAD['E1'], VERDAD['REF'])
    cero_e2 = azimut(VERDAD['E2'], VERDAD['E1'])

    estacion(l, 'E1', 'E1', 'REF', 'REF', cero_e1,
             prismas=['E2', 'C1', 'C4'], laser=['L11', 'L12', 'L13', 'L14'],
             direcciones=['A1', 'T1'], back_check=True)
    estacion(l, 'E2', 'E2', 'E1', 'E1', cero_e2,
             prismas=['C1', 'C2', 'C3', 'C4'], laser=['L21', 'L22', 'L23'],
             direcciones=['A1'], back_check=True)
    estacion(l, '300', 'E3', '301', None, AZIMUT_CERO_E3,
             prismas=['C1', 'C2', 'C3', 'C4'], laser=['L31', 'L32', 'L33', 'L34', 'L35'],
             direcciones=['A1', 'T1'])

    (AQUI / 'tres_estaciones.rw5').write_text('\r\n'.join(l) + '\r\n', encoding='latin-1')

    arbol = rw5.leer(str(AQUI / 'tres_estaciones.rw5'))
    agregar_reductions(arbol)
    arbol.getroot().set('TimeStamp', '2026-12-14T09:00:00')
    rw5.escribir(arbol, str(AQUI / 'tres_estaciones.jxl'))

    with open(AQUI / 'tres_estaciones_verdad.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['Punto', 'Este', 'Norte', 'Cota', 'Rol'])
        for n, (e, nn, z, rol) in VERDAD.items():
            w.writerow([n, f"{e:.4f}", f"{nn:.4f}", f"{z:.4f}", rol])
    print(f"Escrito tres_estaciones.rw5 / .jxl / _verdad.csv  "
          f"(azimut real del cero de E3: {dms(AZIMUT_CERO_E3)})")


if __name__ == '__main__':
    main()
