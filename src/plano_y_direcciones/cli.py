"""
Línea de comando:

    plano-y-direcciones dibujar campo.jxl -o campo.dxf
    plano-y-direcciones dibujar campo.rw5 --fijar "ET2=2010.5,5003.2,49.87"
    plano-y-direcciones dibujar campo.jxl --csv gnss.csv --fijar-csv gnss.csv --equivalencia ET1=1
    plano-y-direcciones csv gnss.csv -o gnss.dxf
    plano-y-direcciones csv crudo.txt --orden PENZD
    plano-y-direcciones calcular campo.rw5 -o puntos.csv
    plano-y-direcciones rw5-a-jxl campo.rw5 -o campo.jxl
"""

import argparse
import sys
from os import path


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


def _cmd_dibujar(a):
    from plano_y_direcciones.lectores import cargar_libreta
    from plano_y_direcciones import dibujo   # importa ezdxf

    fb, re = cargar_libreta(a.entrada)
    salida = a.salida or path.splitext(a.entrada)[0] + '.dxf'
    dibf = dibujo.dibujar_bolas if a.bolas else dibujo.dibujar

    dwg = dibujo.iniciar_dibujo()
    if a.csv:
        dibujo.agregar_coordenadas(dwg, _grupos_csv(a.csv, a),
                                   capa=a.capa if a.forzar_capa else None)
    dibujo.dibujar_fb_re(fb, re, salida, dibf=dibf, estado_inicial=_fijar(a), dwg=dwg)
    print(f"Escrito {salida}")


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


def _cmd_csv(a):
    from plano_y_direcciones import dibujo   # importa ezdxf
    salida = a.salida or path.splitext(a.entrada[0])[0] + '.dxf'
    dibujo.dibujar_csv(_grupos_csv(a.entrada, a), salida,
                       capa=a.capa if a.forzar_capa else None)
    print(f"Escrito {salida}")


def _cmd_calcular(a):
    from plano_y_direcciones.lectores import cargar_libreta
    from plano_y_direcciones import computo

    from plano_y_direcciones import exportar

    fb, re = cargar_libreta(a.entrada)
    registros = computo.procesar_libreta(fb, re, estado_inicial=_fijar(a))
    for ruta in a.csv or []:
        registros += _leer_csv(ruta, a)

    if a.salida:
        exportar.a_csv(registros, a.salida)
        print(f"Escrito {a.salida}")
    else:
        exportar.a_csv(registros, sys.stdout)


def _cmd_rw5(a):
    from plano_y_direcciones.lectores import rw5
    argv = [a.rw5] + (['-o', a.salida] if a.salida else []) \
           + (['--plantilla', a.plantilla] if a.plantilla else []) \
           + (['--sin-oc-ingresado'] if a.sin_oc_ingresado else [])
    rw5.main(argv)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='plano-y-direcciones')
    sub = ap.add_subparsers(dest='cmd', required=True)

    fijar_help = 'fija la coordenada de un punto: NOMBRE=E,N,Z (se puede repetir)'

    # Opciones de lectura de listados de coordenadas
    opc_csv = argparse.ArgumentParser(add_help=False)
    g = opc_csv.add_argument_group('listados de coordenadas (CSV / Excel)')
    g.add_argument('--orden', help='archivo sin encabezado: letras por columna, p.ej. PNEZD, PENZD, NEZ (- ignora)')
    g.add_argument('--col', action='append',
                   help='columna a mano: campo=columna, campo en nombre|este|norte|cota|codigo (se puede repetir)')
    g.add_argument('--sep', help='separador (default: se detecta)')
    g.add_argument('--agrupar', help='columna para separar en bloques')
    g.add_argument('--capa', default='GNSS', type=str.upper, choices=['GNSS', 'PRISMA', 'LASER'],
                   help='capas para los puntos que no indiquen instrumento (default GNSS); '
                        'la columna Instrumento/Tipo del CSV, si existe, manda')
    g.add_argument('--equivalencia', action='append',
                   help='con --fijar-csv: NOMBRE_EN_CSV=NOMBRE_EN_LIBRETA (se puede repetir)')
    g.add_argument('--forzar-capa', action='store_true',
                   help='usar --capa para todos los puntos del CSV (ignora la columna Instrumento/Tipo)')

    d = sub.add_parser('dibujar', parents=[opc_csv], help='recalcula la libreta y genera el DXF')
    d.add_argument('entrada', help='.jxl o .rw5')
    d.add_argument('-o', '--salida')
    d.add_argument('--bolas', action='store_true', help='láser como bolitas 3D')
    d.add_argument('--fijar', action='append', help=fijar_help)
    d.add_argument('--fijar-csv', action='append',
                   help='listado de coordenadas cuyos puntos se fijan (p.ej. estaciones GNSS)')
    d.add_argument('--csv', action='append', help='listado de coordenadas a dibujar en el mismo DXF')
    d.set_defaults(func=_cmd_dibujar)

    k = sub.add_parser('csv', parents=[opc_csv], help='dibuja listados de coordenadas (GNSS)')
    k.add_argument('entrada', nargs='+', help='.csv / .txt / .xlsx')
    k.add_argument('-o', '--salida')
    k.set_defaults(func=_cmd_csv)

    c = sub.add_parser('calcular', parents=[opc_csv], help='recalcula la libreta y escribe un CSV')
    c.add_argument('entrada', help='.jxl o .rw5')
    c.add_argument('-o', '--salida')
    c.add_argument('--fijar', action='append', help=fijar_help)
    c.add_argument('--fijar-csv', action='append',
                   help='listado de coordenadas cuyos puntos se fijan (p.ej. estaciones GNSS)')
    c.add_argument('--csv', action='append', help='listado de coordenadas a agregar a la salida')
    c.set_defaults(func=_cmd_calcular)

    r = sub.add_parser('rw5-a-jxl', help='convierte RW5 a JobXML')
    r.add_argument('rw5')
    r.add_argument('-o', '--salida')
    r.add_argument('--plantilla')
    r.add_argument('--sin-oc-ingresado', action='store_true')
    r.set_defaults(func=_cmd_rw5)

    a = ap.parse_args(argv)
    a.func(a)


if __name__ == '__main__':
    main()
