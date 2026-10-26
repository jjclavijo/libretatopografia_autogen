"""
Exportar registros (libreta recalculada y/o listados de coordenadas) a CSV.

Columnas:
    origen   'libreta' | 'csv'
    capa     PRISMA | LASER | DIR | ESTACION | GNSS ...
    id, nombre, codigo, tipo, estacion
    E, N, Z  coordenada del punto (vacío en las direcciones)
    E_dir, N_dir, Z_dir   en las direcciones (AngleOnly), el punto a 1 m
                          sobre la visual desde la estación (salida = estación)
"""

import csv
import io

COLUMNAS = ['origen', 'capa', 'id', 'nombre', 'codigo', 'tipo', 'estacion',
            'E', 'N', 'Z', 'E_dir', 'N_dir', 'Z_dir']

_CAPA_PRISMA = {'CustomPrism': 'PRISMA', 'DRTarget': 'LASER'}


def capa_de(registro):
    if registro.get('tipo') == 'Coordinates' and registro.get('origen') == 'csv':
        return registro.get('capa', 'GNSS')
    if registro.get('codigo') == 'Estacion' and 'id' not in registro:
        return 'ESTACION'
    if registro.get('tipo') == 'AngleOnly':
        return 'DIR'
    if registro.get('tipo') == 'DirectReading':
        return _CAPA_PRISMA.get(registro.get('prisma'), registro.get('prisma'))
    return registro.get('capa')


def fila(registro):
    c = registro.get('coordenada') or [None] * 3
    d = registro.get('llegada') if registro.get('tipo') == 'AngleOnly' else None
    d = d or [None] * 3
    return {
        'origen': 'csv' if registro.get('origen') == 'csv' else 'libreta',
        'capa': capa_de(registro),
        'id': registro.get('id'),
        'nombre': registro.get('nombre'),
        'codigo': registro.get('codigo'),
        'tipo': registro.get('tipo'),
        'estacion': registro.get('estacion'),
        'E': c[0], 'N': c[1], 'Z': c[2],
        'E_dir': d[0], 'N_dir': d[1], 'Z_dir': d[2],
    }


def filas(registros):
    return [fila(r) for r in registros]


def a_csv(registros, destino=None, decimales=4):
    """
    Escribe el CSV en `destino` (ruta o archivo abierto). Sin destino
    devuelve el texto (útil para mo.ui.download).
    """
    def fmt(v):
        return f'{v:.{decimales}f}' if isinstance(v, float) else ('' if v is None else v)

    buf = io.StringIO() if destino is None else None
    f = buf if buf is not None else (open(destino, 'w', newline='') if isinstance(destino, (str, bytes))
                                    or hasattr(destino, '__fspath__') else destino)
    try:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        for fl in filas(registros):
            w.writerow({k: fmt(v) for k, v in fl.items()})
    finally:
        if buf is None and f is not destino:
            f.close()
    return buf.getvalue() if buf is not None else None


def a_dataframe(registros):
    import pandas as pd
    return pd.DataFrame(filas(registros), columns=COLUMNAS)
