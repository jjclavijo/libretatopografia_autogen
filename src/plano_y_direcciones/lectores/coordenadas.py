"""
Listados de coordenadas (CSV / Excel), p.ej. puntos GNSS.

Devuelve registros con el mismo formato que computo.generar_registro, así
se dibujan con las mismas funciones y el mismo estilo:

    {'tipo': 'Coordinates', 'origen': 'csv', 'nombre': '12', 'codigo': 'MOJON',
     'coordenada': [E, N, Z], 'capa': 'GNSS', 'grupo': ..., 'extra': {...}}

Columnas: se reconocen por nombre (ver ALIAS, sin importar mayúsculas ni
acentos), se pueden indicar a mano con `columnas`, o, si el archivo no tiene
encabezado, por posición con `orden` (p.ej. 'PNEZD', 'PENZD', 'NEZ').

`capa` dice con qué estilo de capas se dibuja el punto: 'GNSS' (default),
'PRISMA' o 'LASER'. Se puede dar para todo el archivo (parámetro `capa`) o
por punto con una columna 'Instrumento' / 'Tipo' / 'Método' (o la letra T
en `orden`), con valores como GNSS, RTK, Prisma, Láser, Reflectorless...
"""

import unicodedata
import warnings
from os import path

import pandas as pd

CAMPOS = ('nombre', 'este', 'norte', 'cota', 'codigo', 'instrumento')

ALIAS = {
    'nombre': ('nombre', 'punto', 'pto', 'pid', 'pt', 'point', 'name', 'id', 'p', 'numero', 'num'),
    'este':   ('este', 'e', 'east', 'easting', 'x'),
    'norte':  ('norte', 'n', 'north', 'northing', 'y'),
    'cota':   ('cota', 'z', 'elevation', 'elev', 'el', 'h', 'altura', 'alt'),
    'codigo': ('codigo', 'code', 'cod', 'desc', 'descripcion', 'description', 'text', 'd'),
    'instrumento': ('instrumento', 'metodo', 'method', 'fuente', 'sensor', 'capa', 'tipo'),
}

# Letras para `orden` (archivos sin encabezado)
LETRAS = {'P': 'nombre', 'E': 'este', 'X': 'este', 'N': 'norte', 'Y': 'norte',
          'Z': 'cota', 'H': 'cota', 'D': 'codigo', 'C': 'codigo', 'T': 'instrumento'}

# Capas de dibujo (ver dibujo.CAPAS) y cómo se reconocen en la columna instrumento
CAPAS = ('GNSS', 'PRISMA', 'LASER')
CAPA_DEFAULT = 'GNSS'
_VALORES_CAPA = {
    'GNSS':   ('gnss', 'gps', 'rtk', 'ppk', 'static', 'estatico', 'glonass', 'g'),
    'PRISMA': ('prisma', 'prism', 'customprism', 'pr', 'reflector', 'et', 'estacion total', 'ts',
               'estacion'),   # 'ESTACION' es lo que escribe exportar.a_csv para las estaciones
    'LASER':  ('laser', 'drtarget', 'reflectorless', 'sin prisma', 'sp', 'np', 'rl', 'l'),
}


def normalizar_capa(valor, default=CAPA_DEFAULT):
    """'Láser' -> 'LASER', 'rtk' -> 'GNSS', ... ; vacío -> default."""
    if valor is None or (isinstance(valor, float) and valor != valor):
        return default
    v = _norm(valor)
    if not v:
        return default
    for capa, valores in _VALORES_CAPA.items():
        if v == capa.lower() or v in valores:
            return capa
    return None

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


def leer_coordenadas(ruta, columnas=None, orden=None, sep=None, grupo=None, capa=CAPA_DEFAULT):
    """
    Lee un listado de coordenadas y devuelve una lista de registros.

    columnas: {'nombre': 'Punto', 'este': 'X', ...} para forzar columnas.
    orden:    para archivos SIN encabezado, letras por posición
              (P nombre, E/X este, N/Y norte, Z/H cota, D/C código,
              T instrumento, '-' ignorar).
    sep:      separador; por defecto se detecta.
    grupo:    columna para separar en bloques (queda en registro['grupo']).
    capa:     'GNSS' | 'PRISMA' | 'LASER': capa de los puntos que no digan
              otra cosa en la columna de instrumento.
    """
    capa = normalizar_capa(capa)
    if capa is None:
        raise ValueError(f"capa desconocida (válidas: {', '.join(CAPAS)})")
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
    instrumentos = df[mapa['instrumento']] if 'instrumento' in mapa else [None] * len(df)
    desconocidos = set()
    usadas = set(mapa.values())
    extras = [c for c in df.columns if c not in usadas]

    registros = []
    for i in range(len(df)):
        if este[i] is None or norte[i] is None:
            continue    # filas vacías / sin coordenadas
        cod = codigos[i]
        cod = None if cod is None or (isinstance(cod, float) and cod != cod) or str(cod).strip() == '' else str(cod).strip()
        capa_i = normalizar_capa(instrumentos[i], default=capa)
        if capa_i is None:
            desconocidos.add(str(instrumentos[i]))
            capa_i = capa
        reg = {
            'tipo': 'Coordinates',
            'origen': 'csv',
            'nombre': str(nombres[i]).strip(),
            'codigo': cod,
            'coordenada': [este[i], norte[i], cota[i]],
            'capa': capa_i,
            'extra': {str(c): df[c].iloc[i] for c in extras},
        }
        if grupo is not None:
            reg['grupo'] = df[grupo].iloc[i]
        registros.append(reg)
    if desconocidos:
        warnings.warn(f"{path.basename(ruta)}: instrumento no reconocido {sorted(desconocidos)}, "
                      f"se usa la capa {capa}")
    return registros


def agrupar(registros, nombre_default='coordenadas'):
    """[(nombre_bloque, [registros...]), ...] según registro['grupo']."""
    grupos = {}
    for r in registros:
        g = r.get('grupo', nombre_default)
        g = nombre_default if g is None or (isinstance(g, float) and g != g) else str(g)
        grupos.setdefault(g, []).append(r)
    return list(grupos.items())


def coordenadas_a_estado(registros, renombrar=None, solo=None):
    """
    {nombre: (E, N, Z)} para usar como estado_inicial (p.ej. estaciones
    medidas con GNSS). Los puntos sin cota se descartan con un aviso.

    renombrar: {nombre_en_el_csv: nombre_en_la_libreta}
    solo:      si se da (un conjunto de nombres de la libreta), sólo se fijan
               esos puntos; p.ej. computo.nombres_estaciones_y_orientaciones(fb),
               así el resto del listado queda como control.
    """
    renombrar = renombrar or {}
    out = {}
    for r in registros:
        nombre = renombrar.get(r['nombre'], r['nombre'])
        if solo is not None and nombre not in solo:
            continue
        e, n, z = r['coordenada']
        if z is None:
            warnings.warn(f"Punto {r['nombre']} sin cota: no se usa para fijar")
            continue
        if nombre in out:
            warnings.warn(f"Punto {nombre} repetido en el listado: se usa el primero")
            continue
        out[nombre] = (e, n, z)
    return out


def parse_equivalencias(texto):
    """
    'ET1=1\\nET2 = 2' -> {'ET1': '1', 'ET2': '2'}. Ignora líneas vacías y
    lo que va después de '#'.
    """
    out = {}
    for linea in (texto or '').splitlines():
        linea = linea.split('#', 1)[0].strip()
        if not linea:
            continue
        if '=' not in linea:
            raise ValueError(f"Equivalencia mal formada: {linea!r} (se espera A=B)")
        a, b = (x.strip() for x in linea.split('=', 1))
        out[a] = b
    return out
