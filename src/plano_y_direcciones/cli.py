"""
Línea de comando de plano-y-direcciones. Ver `plano-y-direcciones --help`.
"""

import argparse
import runpy
import sys
from os import path

FMT = argparse.RawDescriptionHelpFormatter

DESCRIPCION = """\
Reprocesa libretas de estación total y genera DXF.

Lee la libreta (JobXML .jxl de Survey Pro / Trimble, o .rw5 de Carlson SurvCE,
que se traduce en memoria), RECALCULA todos los puntos desde las lecturas
crudas (ángulos, distancias, alturas de instrumento y reflector) y dibuja un
bloque por estación.

Recálculo
  Las estaciones se procesan en orden. Cuando una estación o su orientación es
  un punto calculado antes en la misma libreta (poligonal), se usa esa
  coordenada recalculada, no la que guardó la colectora. Para cada estación y
  orientación la coordenada sale, en este orden de prioridad, de:
    1. forzado      --fijar / --fijar-csv (reemplaza todo)
    2. ingresado    punto cargado en la colectora (KeyedIn, con Grid)
    3. recalculado  medido antes en esta misma libreta
    4. calculado    lo que guardó la colectora (Reductions del JXL)
  Si un punto se midió varias veces, vale la primera medición. Las visuales
  de control a la orientación (BackSight) no definen puntos.

DXF
  Plantilla data/ini.dxf (metros, ángulos topográficos). Un bloque por
  estación y uno por listado de coordenadas, con capas por instrumento:
    REL_PRISM_{puntos,textos,cotas,codigos}  medido con prisma
    REL_LAS_{...}                            láser (sin prisma)
    REL_DIR_{lineas,textos,codigos}          direcciones sin distancia (tramo de 1 m)
    GNSS_{puntos,textos,cotas,codigos}       listados de coordenadas
  Cada punto lleva textos de nombre, código y cota.

Comandos (cada uno tiene su --help):
  dibujar     libreta -> DXF
  calcular    libreta -> CSV de coordenadas recalculadas
  csv         listado(s) de coordenadas -> DXF
  rw5-a-jxl   RW5 -> JobXML
"""

EJEMPLOS = """\
ejemplos:
  plano-y-direcciones dibujar campo.jxl
  plano-y-direcciones dibujar campo.rw5 -o plano.dxf --bolas
  plano-y-direcciones dibujar campo.jxl --fijar "E2=5085.0,10055.0,20.8"
  plano-y-direcciones dibujar campo.rw5 --fijar-csv gnss.csv --equivalencia ET1=1 --csv gnss.csv
  plano-y-direcciones dibujar campo.jxl --codigos BORDE,ARBOL --sin-direcciones
  plano-y-direcciones dibujar campo.jxl --transformacion helmert_a_obra.py
  plano-y-direcciones calcular campo.jxl -o puntos.csv
  plano-y-direcciones csv gnss.csv --capa prisma --forzar-capa
  plano-y-direcciones rw5-a-jxl campo.rw5
"""

EPILOGO_DIBUJAR = """\
fijar coordenadas:
  --fijar NOMBRE=E,N,Z reemplaza la coordenada de un punto (típicamente una
  estación o su orientación) antes del recálculo; todo lo que se midió desde
  ahí se mueve. --fijar-csv toma esos puntos de un listado (p.ej. estaciones
  medidas con GNSS); si en el listado se llaman distinto, --equivalencia
  NOMBRE_EN_CSV=NOMBRE_EN_LIBRETA. --fijar gana sobre --fijar-csv.

filtros y transformación (se aplican al final, después de recalcular todo,
así un punto filtrado igual sirve como estación u orientación):
  --codigos / --excluir-codigos   por código del punto (separados por coma)
  --sin-direcciones               no dibuja las direcciones sin distancia
  --transformacion ARCHIVO.py[:FUNCION]
      Aplica una función f(e, n, z) -> (E, N, Z) a todo lo dibujado. Sirve el
      código que genera nbks/helmert.py guardado en un archivo. Si el archivo
      define una sola función, no hace falta nombrarla. --inversa usa
      FUNCION.inversa. --transformar-csv la aplica también a los --csv.

ejemplos:
  plano-y-direcciones dibujar campo.jxl
  plano-y-direcciones dibujar campo.rw5 -o plano.dxf --bolas --alto-texto 0.10
  plano-y-direcciones dibujar campo.jxl --fijar "E2=5085.0,10055.0,20.8"
  plano-y-direcciones dibujar campo.rw5 --fijar-csv gnss.csv --equivalencia ET1=1 --equivalencia ET2=2
  plano-y-direcciones dibujar campo.jxl --csv gnss.csv --capa prisma
  plano-y-direcciones dibujar campo.jxl --excluir-codigos AUX,PRUEBA --sin-direcciones
  plano-y-direcciones dibujar campo.jxl --transformacion helmert_dia2_a_dia1.py
"""

EPILOGO_CALCULAR = """\
Columnas de salida: origen, capa, id, nombre, codigo, tipo, estacion, E, N, Z
y, para direcciones sin distancia, E_dir, N_dir, Z_dir (un punto a 1 m en la
dirección, desde la estación). El CSV se puede volver a leer como listado.

ejemplos:
  plano-y-direcciones calcular campo.jxl -o puntos.csv
  plano-y-direcciones calcular campo.rw5 --csv gnss.csv -o todo.csv
  plano-y-direcciones calcular campo.jxl --transformacion helmert.py --inversa > local.csv
"""

EPILOGO_CSV = """\
Columnas reconocidas por nombre (sin importar mayúsculas ni acentos):
  nombre  P, Punto, PID, Nombre, Name...     este   E, Este, X, East
  norte   N, Norte, Y, North                 cota   Z, Cota, H, Elevation
  codigo  D, Código, Desc, Text              instrumento  Tipo, Instrumento, Método
Sin encabezado: --orden con una letra por columna (P nombre, E/X este, N/Y
norte, Z/H cota, D/C código, T instrumento, - ignorar); si no se reconoce
encabezado se asume PNEZD. Acepta coma decimal.

La columna de instrumento (GNSS/RTK, Prisma, Láser/Reflectorless) decide las
capas de cada punto; --capa es el valor para los que no la tienen y
--forzar-capa lo impone a todos.

ejemplos:
  plano-y-direcciones csv gnss.csv
  plano-y-direcciones csv crudo.txt --orden PENZD --sep '\\s+'
  plano-y-direcciones csv puntos.xlsx --col nombre=Pto --col cota=H --agrupar Base
  plano-y-direcciones csv dia1.csv dia2.csv -o todo.dxf --capa prisma --forzar-capa
"""

EPILOGO_RW5 = """\
Escribe un JobXML con la cabecera de data/template.JXL y los registros del
RW5. Un OC de un punto que no apareció antes se escribe como punto cargado
(KeyedIn); si ya se había medido, lo calcula el recálculo.

ejemplo:
  plano-y-direcciones rw5-a-jxl campo.rw5 -o campo.jxl
"""


# ---------------------------------------------------------------------------

def _parse_fijar(valores):
    """['ET2=E,N,Z', ...] -> {'ET2': (E, N, Z)}"""
    out = {}
    for v in valores or []:
        try:
            nombre, coords = v.split('=', 1)
            e, n, z = (float(x) for x in coords.split(','))
        except ValueError:
            raise SystemExit(f"--fijar mal formado: {v!r} (se espera NOMBRE=E,N,Z)")
        out[nombre.strip()] = (e, n, z)
    return out


def _lista(valores):
    """['A,B', 'C'] -> {'A', 'B', 'C'}"""
    return {x.strip() for v in valores or [] for x in v.split(',') if x.strip()}


def _leer_csv(ruta, a):
    from plano_y_direcciones.lectores import leer_coordenadas
    columnas = {}
    for v in a.col or []:
        campo, _, col = v.partition('=')
        if not col:
            raise SystemExit(f"--col mal formado: {v!r} (se espera campo=columna)")
        columnas[campo.strip()] = col.strip()
    return leer_coordenadas(ruta, columnas=columnas or None, orden=a.orden,
                            sep=a.sep, grupo=a.agrupar, capa=a.capa)


def _grupos_csv(rutas, a):
    from plano_y_direcciones.lectores import agrupar
    grupos = []
    for ruta in rutas:
        nombre = path.splitext(path.basename(ruta))[0]
        grupos.extend(agrupar(_leer_csv(ruta, a), nombre_default=nombre))
    return grupos


def _fijar(a):
    """estado_inicial a partir de --fijar-csv y --fijar (el explícito gana)."""
    from plano_y_direcciones.lectores import coordenadas_a_estado, parse_equivalencias
    renombrar = parse_equivalencias('\n'.join(a.equivalencia or []))
    fijar = {}
    for ruta in a.fijar_csv or []:
        for n, c in coordenadas_a_estado(_leer_csv(ruta, a), renombrar=renombrar).items():
            fijar.setdefault(n, c)
    fijar.update(_parse_fijar(a.fijar))
    return fijar


def _filtro(a):
    """Filtro de registros según --codigos, --excluir-codigos y --sin-direcciones."""
    incluir, excluir = _lista(a.codigos), _lista(a.excluir_codigos)
    if not (incluir or excluir or a.sin_direcciones):
        return None

    def filtro(r):
        if a.sin_direcciones and r.get('tipo') == 'AngleOnly':
            return False
        cod = r.get('codigo')
        if incluir and cod not in incluir:
            return False
        return cod not in excluir

    return filtro


def _cargar_transformacion(a):
    """--transformacion ARCHIVO.py[:FUNCION] -> transformer de registros (o None)."""
    if not a.transformacion:
        return None
    from plano_y_direcciones.transformar import transformer
    ruta, _, nombre = a.transformacion.partition(':')
    if not path.exists(ruta) and ':' in a.transformacion:      # p.ej. C:\...
        ruta, nombre = a.transformacion, ''
    if not path.exists(ruta):
        raise SystemExit(f"--transformacion: no existe {ruta!r}")
    ns = runpy.run_path(ruta)
    if nombre:
        if nombre not in ns:
            raise SystemExit(f"--transformacion: {ruta} no define {nombre!r}")
        f = ns[nombre]
    else:
        publicas = {k: v for k, v in ns.items()
                    if callable(v) and not k.startswith('_') and not isinstance(v, type)}
        con_inversa = [v for v in publicas.values() if hasattr(v, 'inversa')]
        if len(con_inversa) == 1:            # lo que genera nbks/helmert.py
            f = con_inversa[0]
        elif len(publicas) == 1:
            f = next(iter(publicas.values()))
        else:
            raise SystemExit(f"--transformacion: {ruta} define {sorted(publicas)}; "
                             f"elegí una con {ruta}:FUNCION")
    if a.inversa:
        if not hasattr(f, 'inversa'):
            raise SystemExit("--inversa: la función no tiene .inversa")
        f = f.inversa
    return transformer(f)


def _configurar_dibujo(a):
    from plano_y_direcciones import dibujo
    if a.alto_texto is not None:
        dibujo.CONFIG['alt_texto'] = a.alto_texto
    if a.alto_texto_dir is not None:
        dibujo.CONFIG['alt_texto_dir'] = a.alto_texto_dir
    if a.decimales is not None:
        dibujo.CONFIG['ndecimal'] = a.decimales
    return dibujo


# ---------------------------------------------------------------------------

def _cmd_dibujar(a):
    from plano_y_direcciones.lectores import cargar_libreta
    dibujo = _configurar_dibujo(a)

    fb, re = cargar_libreta(a.entrada)
    salida = a.salida or path.splitext(a.entrada)[0] + '.dxf'
    dibf = dibujo.dibujar_bolas if a.bolas else dibujo.dibujar
    t = _cargar_transformacion(a)

    dwg = dibujo.iniciar_dibujo()
    if a.csv:
        dibujo.agregar_coordenadas(dwg, _grupos_csv(a.csv, a),
                                   transformer=t if a.transformar_csv else None,
                                   capa=a.capa if a.forzar_capa else None)
    dibujo.dibujar_fb_re(fb, re, salida, filtro=_filtro(a), dibf=dibf, transformer=t,
                         estado_inicial=_fijar(a), dwg=dwg)
    print(f"Escrito {salida}")


def _cmd_calcular(a):
    from plano_y_direcciones.lectores import cargar_libreta
    from plano_y_direcciones import computo, exportar

    fb, re = cargar_libreta(a.entrada)
    t = _cargar_transformacion(a)
    registros = computo.procesar_libreta(fb, re, filtro=_filtro(a), transformer=t,
                                         estado_inicial=_fijar(a))
    for ruta in a.csv or []:
        regs = _leer_csv(ruta, a)
        registros += [t(r) for r in regs] if (t and a.transformar_csv) else regs

    if a.salida:
        exportar.a_csv(registros, a.salida)
        print(f"Escrito {a.salida}")
    else:
        exportar.a_csv(registros, sys.stdout)


def _cmd_csv(a):
    dibujo = _configurar_dibujo(a)
    salida = a.salida or path.splitext(a.entrada[0])[0] + '.dxf'
    dibujo.dibujar_csv(_grupos_csv(a.entrada, a), salida,
                       capa=a.capa if a.forzar_capa else None)
    print(f"Escrito {salida}")


def _cmd_rw5(a):
    from plano_y_direcciones.lectores import rw5
    argv = [a.rw5] + (['-o', a.salida] if a.salida else []) \
           + (['--plantilla', a.plantilla] if a.plantilla else []) \
           + (['--sin-oc-ingresado'] if a.sin_oc_ingresado else [])
    rw5.main(argv)


# ---------------------------------------------------------------------------

def _parser():
    ap = argparse.ArgumentParser(prog='plano-y-direcciones', description=DESCRIPCION,
                                 epilog=EJEMPLOS, formatter_class=FMT)
    sub = ap.add_subparsers(dest='cmd', required=True, metavar='COMANDO')

    # --- grupos de opciones compartidas -----------------------------------
    opc_csv = argparse.ArgumentParser(add_help=False)
    g = opc_csv.add_argument_group('listados de coordenadas (CSV / TXT / Excel)')
    g.add_argument('--orden', metavar='LETRAS',
                   help='archivo sin encabezado: una letra por columna, p.ej. PNEZD, PENZD, NEZ')
    g.add_argument('--col', action='append', metavar='CAMPO=COLUMNA',
                   help='indicar una columna a mano; CAMPO: nombre, este, norte, cota, codigo, '
                        'instrumento (repetible)')
    g.add_argument('--sep', help='separador (por defecto se detecta)')
    g.add_argument('--agrupar', metavar='COLUMNA', help='un bloque por cada valor de esta columna')
    g.add_argument('--capa', default='GNSS', type=str.upper, choices=['GNSS', 'PRISMA', 'LASER'],
                   help='capas de los puntos que no dicen instrumento (default: GNSS)')
    g.add_argument('--forzar-capa', action='store_true',
                   help='usar --capa para todos los puntos, ignorando la columna de instrumento')

    opc_recalculo = argparse.ArgumentParser(add_help=False)
    g = opc_recalculo.add_argument_group('recálculo')
    g.add_argument('--fijar', action='append', metavar='NOMBRE=E,N,Z',
                   help='fijar la coordenada de un punto (estación u orientación) antes de '
                        'recalcular (repetible)')
    g.add_argument('--fijar-csv', action='append', metavar='LISTADO',
                   help='fijar los puntos de un listado de coordenadas (repetible)')
    g.add_argument('--equivalencia', action='append', metavar='CSV=LIBRETA',
                   help='nombre en el listado = nombre en la libreta, para --fijar-csv (repetible)')

    opc_salida = argparse.ArgumentParser(add_help=False)
    g = opc_salida.add_argument_group('filtros y transformación')
    g.add_argument('--codigos', action='append', metavar='C1,C2',
                   help='sólo puntos con estos códigos (la estación siempre se incluye)')
    g.add_argument('--excluir-codigos', action='append', metavar='C1,C2',
                   help='sin los puntos con estos códigos')
    g.add_argument('--sin-direcciones', action='store_true',
                   help='sin las direcciones medidas sin distancia')
    g.add_argument('--transformacion', metavar='ARCHIVO.py[:FUNCION]',
                   help='aplicar f(e, n, z) -> (E, N, Z) definida en un archivo (p.ej. el código '
                        'que genera nbks/helmert.py)')
    g.add_argument('--inversa', action='store_true', help='usar la inversa de --transformacion')
    g.add_argument('--transformar-csv', action='store_true',
                   help='aplicar --transformacion también a los listados de --csv')

    opc_dxf = argparse.ArgumentParser(add_help=False)
    g = opc_dxf.add_argument_group('estilo del DXF')
    g.add_argument('--alto-texto', type=float, metavar='M',
                   help='alto de los textos de puntos en metros (default 0.05)')
    g.add_argument('--alto-texto-dir', type=float, metavar='M',
                   help='alto de los textos de direcciones (default 0.01)')
    g.add_argument('--decimales', type=int, metavar='N', help='decimales de la cota (default 3)')

    # --- dibujar -----------------------------------------------------------
    d = sub.add_parser('dibujar', parents=[opc_recalculo, opc_salida, opc_dxf, opc_csv],
                       formatter_class=FMT,
                       help='recalcula una libreta (.jxl / .rw5) y genera el DXF',
                       description='Recalcula la libreta y genera el DXF: un bloque por '
                                   'estación (y uno por listado de --csv).',
                       epilog=EPILOGO_DIBUJAR)
    d.add_argument('entrada', help='libreta .jxl o .rw5')
    d.add_argument('-o', '--salida', help='DXF de salida (default: mismo nombre que la entrada)')
    d.add_argument('--bolas', action='store_true',
                   help='dibujar los puntos láser como bolitas 3D en vez de punto + textos')
    d.add_argument('--csv', action='append', metavar='LISTADO',
                   help='agregar un listado de coordenadas al mismo DXF (repetible)')
    d.set_defaults(func=_cmd_dibujar)

    # --- calcular ----------------------------------------------------------
    c = sub.add_parser('calcular', parents=[opc_recalculo, opc_salida, opc_csv],
                       formatter_class=FMT,
                       help='recalcula una libreta y escribe un CSV',
                       description='Recalcula la libreta y escribe las coordenadas en CSV.',
                       epilog=EPILOGO_CALCULAR)
    c.add_argument('entrada', help='libreta .jxl o .rw5')
    c.add_argument('-o', '--salida', help='CSV de salida (default: salida estándar)')
    c.add_argument('--csv', action='append', metavar='LISTADO',
                   help='agregar un listado de coordenadas a la salida (repetible)')
    c.set_defaults(func=_cmd_calcular)

    # --- csv ---------------------------------------------------------------
    k = sub.add_parser('csv', parents=[opc_csv, opc_dxf], formatter_class=FMT,
                       help='dibuja listados de coordenadas (GNSS) en un DXF',
                       description='Dibuja uno o más listados de coordenadas con el mismo '
                                   'estilo que la libreta.',
                       epilog=EPILOGO_CSV)
    k.add_argument('entrada', nargs='+', help='.csv / .txt / .xlsx')
    k.add_argument('-o', '--salida', help='DXF de salida (default: nombre del primer listado)')
    k.set_defaults(func=_cmd_csv)

    # --- rw5-a-jxl ---------------------------------------------------------
    r = sub.add_parser('rw5-a-jxl', formatter_class=FMT, help='convierte RW5 a JobXML',
                       description='Traduce una libreta RW5 (SurvCE) a JobXML.',
                       epilog=EPILOGO_RW5)
    r.add_argument('rw5', help='libreta .rw5')
    r.add_argument('-o', '--salida', help='JXL de salida (default: mismo nombre)')
    r.add_argument('--plantilla', help='JXL cuya cabecera se usa (default: data/template.JXL)')
    r.add_argument('--sin-oc-ingresado', action='store_true',
                   help='no escribir como KeyedIn las coordenadas de OC de puntos nuevos')
    r.set_defaults(func=_cmd_rw5)
    return ap


def main(argv=None):
    a = _parser().parse_args(argv)
    a.func(a)


if __name__ == '__main__':
    main()
