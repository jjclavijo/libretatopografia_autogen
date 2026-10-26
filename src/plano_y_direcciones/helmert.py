"""
Transformación de Helmert (semejanza) entre dos juegos de puntos.

    from plano_y_direcciones import helmert
    r = helmert.ajustar(puntos_libreta, puntos_gnss, modo='2D')
    r.funcion(e, n, z)        # -> (E, N, Z)
    r.funcion.inversa(E, N, Z)
    print(r.codigo)           # código Python autocontenido para copiar/pegar

Modos:
    'traslacion'  ΔE, ΔN (y ΔZ)                         >= 1 punto
    '2D-rigida'   giro + traslación en planta (escala 1) >= 2 puntos
    '2D'          giro + escala + traslación en planta    >= 2 puntos
    '3D-rigida'   giro 3D + traslación                    >= 3 puntos con cota
    '3D'          7 parámetros (giro 3D, escala, trasl.)  >= 3 puntos con cota

En los modos de planta la cota sólo se traslada (ΔZ medio) si usar_z=True,
o queda igual si usar_z=False.

Todo se calcula reducido a los centroides, así que no hay problemas
numéricos con coordenadas grandes (Gauss-Krüger, UTM).
"""

import inspect
import math
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np

MODOS = ('traslacion', '2D-rigida', '2D', '3D-rigida', '3D')
MINIMO_PUNTOS = {'traslacion': 1, '2D-rigida': 2, '2D': 2, '3D-rigida': 3, '3D': 3}
PARAMETROS = {'traslacion': 2, '2D-rigida': 3, '2D': 4, '3D-rigida': 6, '3D': 7}


# ---------------------------------------------------------------------------
# La función que se copia entre notebooks. TIENE que ser autocontenida:
# nada de imports ni nombres de este módulo (su fuente se copia tal cual).
# ---------------------------------------------------------------------------
def _hacer_transformacion(c, t, s, R, plano):
    """
    Helmert reducido a centroides:  X = t + s * R @ (x - c)

    c, t:  centroides de origen y destino (E, N, Z)
    s:     escala
    R:     rotación 3x3 (tupla de tuplas)
    plano: True -> E, N con el bloque 2x2 de R; la cota sólo se traslada
           (Z = z + t[2] - c[2]). False -> 3D completo.

    Devuelve transformar(e, n, z=None) -> (E, N, Z). Funciona con números,
    arrays de numpy o columnas de pandas. transformar.inversa hace la vuelta.
    """
    def transformar(e, n, z=None):
        de, dn = e - c[0], n - c[1]
        if plano:
            E = t[0] + s * (R[0][0] * de + R[0][1] * dn)
            N = t[1] + s * (R[1][0] * de + R[1][1] * dn)
            Z = None if z is None else z + (t[2] - c[2])
            return E, N, Z
        if z is None:
            raise ValueError("Helmert 3D: hace falta la cota")
        dz = z - c[2]
        E = t[0] + s * (R[0][0] * de + R[0][1] * dn + R[0][2] * dz)
        N = t[1] + s * (R[1][0] * de + R[1][1] * dn + R[1][2] * dz)
        Z = t[2] + s * (R[2][0] * de + R[2][1] * dn + R[2][2] * dz)
        return E, N, Z

    def inversa(E, N, Z=None):
        dE, dN = (E - t[0]) / s, (N - t[1]) / s
        if plano:
            e = c[0] + R[0][0] * dE + R[1][0] * dN
            n = c[1] + R[0][1] * dE + R[1][1] * dN
            z = None if Z is None else Z - (t[2] - c[2])
            return e, n, z
        if Z is None:
            raise ValueError("Helmert 3D: hace falta la cota")
        dZ = (Z - t[2]) / s
        e = c[0] + R[0][0] * dE + R[1][0] * dN + R[2][0] * dZ
        n = c[1] + R[0][1] * dE + R[1][1] * dN + R[2][1] * dZ
        z = c[2] + R[0][2] * dE + R[1][2] * dN + R[2][2] * dZ
        return e, n, z

    transformar.inversa = inversa
    transformar.parametros = {'c': c, 't': t, 's': s, 'R': R, 'plano': plano}
    return transformar


@dataclass
class Resultado:
    modo: str
    pares: list                 # [(nombre_origen, nombre_destino), ...] usados
    c: tuple
    t: tuple
    s: float
    R: tuple
    plano: bool
    usar_z: bool
    funcion: object = field(repr=False)
    residuos: list = field(repr=False)   # una fila (dict) por par usado
    etiqueta_origen: str = ''
    etiqueta_destino: str = ''

    # --- parámetros "legibles" -------------------------------------------
    @property
    def ppm(self):
        return (self.s - 1) * 1e6

    @property
    def giro(self):
        """Giro en planta, en grados, antihorario (de E hacia N)."""
        return math.degrees(math.atan2(self.R[1][0], self.R[0][0]))

    @property
    def giro_azimut(self):
        """Lo que hay que sumarle a un azimut del origen para el destino (horario)."""
        return -self.giro

    @property
    def traslacion_origen(self):
        """X = s R x + T  ->  T (traslación referida al origen de coordenadas)."""
        R = np.array(self.R)
        if self.plano:
            T = np.array(self.t[:2]) - self.s * R[:2, :2] @ np.array(self.c[:2])
            return (float(T[0]), float(T[1]), self.t[2] - self.c[2])
        T = np.array(self.t) - self.s * R @ np.array(self.c)
        return tuple(float(x) for x in T)

    @property
    def rms_planta(self):
        d = [r['d_planta'] for r in self.residuos]
        return math.sqrt(sum(x * x for x in d) / len(d)) if d else float('nan')

    @property
    def rms_z(self):
        d = [r['dZ'] for r in self.residuos if r['dZ'] is not None]
        return math.sqrt(sum(x * x for x in d) / len(d)) if d else float('nan')

    @property
    def redundancia(self):
        n_obs = 2 * len(self.pares) if self.plano else 3 * len(self.pares)
        return n_obs - PARAMETROS[self.modo]

    def codigo(self, nombre='helmert'):
        """Código Python autocontenido que define `nombre` = esta transformación."""
        return generar_codigo(self, nombre)

    def resumen(self):
        g = self.giro_azimut
        T = self.traslacion_origen
        lineas = [
            f"Helmert {self.modo}: {self.etiqueta_origen or 'origen'} -> {self.etiqueta_destino or 'destino'}",
            f"  puntos: {len(self.pares)}   redundancia: {self.redundancia}",
            f"  escala: {self.s:.9f}  ({self.ppm:+.1f} ppm)",
            f"  giro de azimut: {g:+.6f}°  ({_dms(g)})",
            f"  traslación (al origen): ΔE {T[0]:.4f}  ΔN {T[1]:.4f}  ΔZ {T[2]:.4f}",
            f"  rms planta: {self.rms_planta * 1000:.1f} mm   rms cota: {self.rms_z * 1000:.1f} mm",
        ]
        return '\n'.join(lineas)


def _dms(g):
    signo = '-' if g < 0 else ''
    cs = round(abs(g) * 360000)          # centésimas de segundo
    d, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    return f"{signo}{d}°{m:02d}'{cs / 100:05.2f}\""


# ---------------------------------------------------------------------------

def pares_comunes(origen, destino, equivalencias=None):
    """
    Pares (nombre_origen, nombre_destino): los que se llaman igual en los
    dos, más los de `equivalencias` ({nombre_origen: nombre_destino}).
    """
    equivalencias = equivalencias or {}
    pares = []
    usados = set()
    for o, d in equivalencias.items():
        if o in origen and d in destino:
            pares.append((o, d))
            usados.add(o)
    for o in origen:
        if o not in usados and o in destino and o not in equivalencias.values():
            pares.append((o, o))
    return pares


def _matrices(origen, destino, pares):
    P = np.array([[np.nan if v is None else v for v in origen[o]] for o, _ in pares], dtype=float)
    Q = np.array([[np.nan if v is None else v for v in destino[d]] for _, d in pares], dtype=float)
    return P, Q


def ajustar(origen, destino, pares=None, modo='2D', usar_z=True,
            etiqueta_origen='', etiqueta_destino=''):
    """
    origen, destino: {nombre: (E, N, Z)}  (Z puede ser None)
    pares: [(nombre_origen, nombre_destino), ...]; default: pares_comunes.
    """
    if modo not in MODOS:
        raise ValueError(f"modo {modo!r} desconocido (válidos: {', '.join(MODOS)})")
    if pares is None:
        pares = pares_comunes(origen, destino)
    pares = list(pares)
    if len(pares) < MINIMO_PUNTOS[modo]:
        raise ValueError(f"Helmert {modo} necesita al menos {MINIMO_PUNTOS[modo]} puntos "
                         f"(hay {len(pares)})")

    P, Q = _matrices(origen, destino, pares)
    plano = not modo.startswith('3D')

    if not plano:
        if np.isnan(P[:, 2]).any() or np.isnan(Q[:, 2]).any():
            raise ValueError("Helmert 3D: todos los puntos necesitan cota")

    cxy = P[:, :2].mean(axis=0)
    txy = Q[:, :2].mean(axis=0)

    con_z = ~np.isnan(P[:, 2]) & ~np.isnan(Q[:, 2])
    if (usar_z or not plano) and con_z.any():
        cz, tz = P[con_z, 2].mean(), Q[con_z, 2].mean()
    else:
        cz = tz = 0.0

    R = np.eye(3)
    s = 1.0

    if plano:
        p = P[:, :2] - cxy
        q = Q[:, :2] - txy
        sxx = (p ** 2).sum()
        num_a = (p[:, 0] * q[:, 0] + p[:, 1] * q[:, 1]).sum()
        num_b = (p[:, 0] * q[:, 1] - p[:, 1] * q[:, 0]).sum()
        if modo == 'traslacion':
            pass
        else:
            if sxx == 0:
                raise ValueError("Los puntos de origen coinciden: no se puede calcular el giro")
            theta = math.atan2(num_b, num_a)
            if modo == '2D':
                s = math.hypot(num_a, num_b) / sxx
            R[0, 0], R[0, 1] = math.cos(theta), -math.sin(theta)
            R[1, 0], R[1, 1] = math.sin(theta), math.cos(theta)
    else:
        c3 = np.array([*cxy, cz])
        t3 = np.array([*txy, tz])
        p = P - c3
        q = Q - t3
        S = q.T @ p / len(pares)
        U, D, Vt = np.linalg.svd(S)
        F = np.eye(3)
        if np.linalg.det(U) * np.linalg.det(Vt) < 0:
            F[2, 2] = -1
        R = U @ F @ Vt
        if modo == '3D':
            var_p = (p ** 2).sum() / len(pares)
            s = float(np.trace(np.diag(D) @ F) / var_p)

    c = (float(cxy[0]), float(cxy[1]), float(cz))
    t = (float(txy[0]), float(txy[1]), float(tz))
    Rt = tuple(tuple(float(x) for x in fila) for fila in R)

    f = _hacer_transformacion(c=c, t=t, s=float(s), R=Rt, plano=plano)

    return Resultado(modo=modo, pares=pares, c=c, t=t, s=float(s), R=Rt, plano=plano,
                     usar_z=usar_z, funcion=f,
                     residuos=residuos(f, origen, destino, pares),
                     etiqueta_origen=etiqueta_origen, etiqueta_destino=etiqueta_destino)


def residuos(f, origen, destino, pares):
    """
    Una fila por par: destino - f(origen). Sirve también para puntos de
    control (pares que no se usaron en el ajuste).
    """
    filas = []
    for o, d in pares:
        e, n, z = origen[o]
        E, N, Z = destino[d]
        try:
            fe, fn, fz = f(e, n, z)
        except ValueError:          # 3D y el punto no tiene cota
            fe, fn, fz = math.nan, math.nan, None
        dE, dN = E - fe, N - fn
        dZ = None if (Z is None or fz is None) else Z - fz
        filas.append({'origen': o, 'destino': d, 'dE': dE, 'dN': dN, 'dZ': dZ,
                      'd_planta': math.hypot(dE, dN)})
    return filas


def generar_codigo(res, nombre='helmert'):
    if not nombre.isidentifier():
        raise ValueError(f"{nombre!r} no es un nombre de variable válido")
    fuente = inspect.getsource(_hacer_transformacion)
    puntos = ', '.join(o if o == d else f'{o}->{d}' for o, d in res.pares)
    R = '(' + ',\n       '.join('(' + ', '.join(repr(x) for x in fila) + ')' for fila in res.R) + ')'
    cabecera = (
        f"# Helmert {res.modo}: {res.etiqueta_origen or 'origen'} -> {res.etiqueta_destino or 'destino'}\n"
        f"# {len(res.pares)} puntos: {puntos}\n"
        f"# escala {res.s:.9f} ({res.ppm:+.1f} ppm), giro de azimut {res.giro_azimut:+.6f}°, "
        f"rms planta {res.rms_planta * 1000:.1f} mm, rms cota {res.rms_z * 1000:.1f} mm\n"
        f"# generado el {datetime.now():%Y-%m-%d %H:%M} con plano_y_direcciones.helmert\n"
        f"# Uso: {nombre}(e, n, z) -> (E, N, Z);  {nombre}.inversa(E, N, Z)\n"
    )
    llamada = (
        f"{nombre} = _hacer_transformacion(\n"
        f"    c={res.c!r},\n"
        f"    t={res.t!r},\n"
        f"    s={res.s!r},\n"
        f"    R={R},\n"
        f"    plano={res.plano!r},\n"
        f")\n"
    )
    return cabecera + '\n' + fuente + '\n\n' + llamada
