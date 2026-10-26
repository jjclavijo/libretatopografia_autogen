"""
Listados de coordenadas (CSV / Excel), p.ej. puntos GNSS.

Devuelve registros con el mismo formato que computo.generar_registro, así
se dibujan con las mismas funciones y el mismo estilo:

    {'tipo': 'Coordinates', 'origen': 'csv', 'nombre': '12', 'codigo': 'MOJON',
     'coordenada': [E, N, Z], 'grupo': ..., 'extra': {columnas que sobran}}

Columnas: se reconocen por nombre (ver ALIAS, sin importar mayúsculas ni
acentos), se pueden indicar a mano con `columnas`, o, si el archivo no tiene
encabezado, por posición con `orden` (p.ej. 'PNEZD', 'PENZD', 'NEZ').
"""

import unicodedata
import warnings
from os import path

import pandas as pd

CAMPOS = ('nombre', 'este', 'norte', 'cota', 'codigo')

ALIAS = {
    'nombre': ('nombre', 'punto', 'pto', 'pid', 'pt', 'point', 'name', 'id', 'p', 'numero', 'num'),
    'este':   ('este', 'e', 'east', 'easting', 'x'),
    'norte':  ('norte', 'n', 'north', 'northing', 'y'),
    'cota':   ('cota', 'z', 'elevation', 'elev', 'el', 'h', 'altura', 'alt'),
    'codigo': ('codigo', 'code', 'cod', 'desc', 'descripcion', 'description', 'text', 'd'),
}

# Letras para `orden` (archivos sin encabezado)
LETRAS = {'P': 'nombre', 'E': 'este', 'X': 'este', 'N': 'norte', 'Y': 'norte',
          'Z': 'cota', 'H': 'cota', 'D': 'codigo', 'C': 'codigo'}

ORDEN_DEFAULT = 'PNEZD'   # el export más común de las colectoras


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode()
    return s.strip().lower()


def _leer_tabla(ruta, sep=None, con_encabezado=True):
    ext = path.splitext(ruta)[1].lower()
    header = 0 if con_encabezado else None
    if ext in ('.xls', '.xlsx', '.xlsm', '.ods'):
        return pd.read_excel(ruta, header=header, dtype=str)
    return pd.read_csv(ruta, sep=sep, engine='python', header=header, dtype=str,
                       skipinitialspace=True, encoding_errors='replace')


def _a_float(serie):
    """Acepta coma decimal. Vacíos -> None."""
    def conv(v):
        if v is None or (isinstance(v, float) and v != v):
            return None
        v = str(v).strip().replace(' ', '')
        if not v:
            return None
        if ',' in v and '.' not in v:
            v = v.replace(',', '.')
        return float(v)
    return [conv(v) for v in serie]


def _mapear_por_nombre(df, columnas):
    """{campo: columna_del_df} según `columnas` explícitas y ALIAS."""
    normalizadas = {_norm(c): c for c in df.columns}
    mapa = {}
    for campo in CAMPOS:
        if columnas and campo in columnas:
            col = columnas[campo]
            if col not in df.columns:
                raise ValueError(f"No existe la columna {col!r} (hay: {list(df.columns)})")
            mapa[campo] = col
            continue
        for alias in ALIAS[campo]:
            if alias in normalizadas and normalizadas[alias] not in mapa.values():
                mapa[campo] = normalizadas[alias]
                break
    return mapa


def _mapear_por_orden(df, orden):
    orden = orden.upper()
    if len(orden) > len(df.columns):
        raise ValueError(f"orden {orden!r} tiene más columnas que el archivo ({len(df.columns)})")
    mapa = {}
    for letra, col in zip(orden, df.columns):
        if letra in ('-', '_'):
            continue    # columna a ignorar
        if letra not in LETRAS:
            raise ValueError(f"Letra desconocida en orden: {letra!r} (válidas: {''.join(LETRAS)} y '-')")
        mapa[LETRAS[letra]] = col
    return mapa


def _parece_numero(s):
    try:
        float(str(s).replace(',', '.'))
        return True
    except ValueError:
        return False


def leer_coordenadas(ruta, columnas=None, orden=None, sep=None, grupo=None):
    """
    Lee un listado de coordenadas y devuelve una lista de registros.

    columnas: {'nombre': 'Punto', 'este': 'X', ...} para forzar columnas.
    orden:    para archivos SIN encabezado, letras por posición
              (P nombre, E/X este, N/Y norte, Z/H cota, D/C código, '-' ignorar).
    sep:      separador; por defecto se detecta.
    grupo:    columna para separar en bloques (queda en registro['grupo']).
    """
    if orden is not None:
        df = _leer_tabla(ruta, sep, con_encabezado=False)
        mapa = _mapear_por_orden(df, orden)
    else:
        df = _leer_tabla(ruta, sep, con_encabezado=True)
        mapa = _mapear_por_nombre(df, columnas)
        if 'este' not in mapa or 'norte' not in mapa:
            if all(_parece_numero(c) or _norm(c) in ('', 'nan') for c in list(df.columns)[1:3]):
                warnings.warn(f"{path.basename(ruta)}: sin encabezado reconocible, uso orden {ORDEN_DEFAULT}")
                df = _leer_tabla(ruta, sep, con_encabezado=False)
                mapa = _mapear_por_orden(df, ORDEN_DEFAULT)
            else:
                raise ValueError(
                    f"No encuentro columnas de Este/Norte en {list(df.columns)}. "
                    "Indicalas con columnas={'este': ..., 'norte': ...} o usá orden='PNEZD'.")

    if grupo is not None and grupo not in df.columns:
        raise ValueError(f"No existe la columna de grupo {grupo!r}")

    este = _a_float(df[mapa['este']])
    norte = _a_float(df[mapa['norte']])
    cota = _a_float(df[mapa['cota']]) if 'cota' in mapa else [None] * len(df)
    nombres = df[mapa['nombre']] if 'nombre' in mapa else [str(i + 1) for i in range(len(df))]
    codigos = df[mapa['codigo']] if 'codigo' in mapa else [None] * len(df)
    usadas = set(mapa.values())
    extras = [c for c in df.columns if c not in usadas]

    registros = []
    for i in range(len(df)):
        if este[i] is None or norte[i] is None:
            continue    # filas vacías / sin coordenadas
        cod = codigos[i]
        cod = None if cod is None or (isinstance(cod, float) and cod != cod) or str(cod).strip() == '' else str(cod).strip()
        reg = {
            'tipo': 'Coordinates',
            'origen': 'csv',
            'nombre': str(nombres[i]).strip(),
            'codigo': cod,
            'coordenada': [este[i], norte[i], cota[i]],
            'extra': {str(c): df[c].iloc[i] for c in extras},
        }
        if grupo is not None:
            reg['grupo'] = df[grupo].iloc[i]
        registros.append(reg)
    return registros


def agrupar(registros, nombre_default='coordenadas'):
    """[(nombre_bloque, [registros...]), ...] según registro['grupo']."""
    grupos = {}
    for r in registros:
        g = r.get('grupo', nombre_default)
        g = nombre_default if g is None or (isinstance(g, float) and g != g) else str(g)
        grupos.setdefault(g, []).append(r)
    return list(grupos.items())


def coordenadas_a_estado(registros):
    """
    {nombre: (E, N, Z)} para usar como estado_inicial (p.ej. estaciones
    medidas con GNSS). Los puntos sin cota se descartan con un aviso.
    """
    out = {}
    for r in registros:
        e, n, z = r['coordenada']
        if z is None:
            warnings.warn(f"Punto {r['nombre']} sin cota: no se usa para fijar")
            continue
        if r['nombre'] in out:
            warnings.warn(f"Punto {r['nombre']} repetido en el listado: se usa el primero")
            continue
        out[r['nombre']] = (e, n, z)
    return out
