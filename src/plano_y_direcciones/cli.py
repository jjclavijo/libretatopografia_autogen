"""
Línea de comando:

    plano-y-direcciones dibujar campo.jxl -o campo.dxf
    plano-y-direcciones dibujar campo.rw5 --fijar "ET2=2010.5,5003.2,49.87"
    plano-y-direcciones calcular campo.rw5 -o puntos.csv
    plano-y-direcciones rw5-a-jxl campo.rw5 -o campo.jxl
"""

import argparse
import csv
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


def _cmd_dibujar(a):
    from plano_y_direcciones.lectores import cargar_libreta
    from plano_y_direcciones import dibujo   # importa ezdxf

    fb, re = cargar_libreta(a.entrada)
    salida = a.salida or path.splitext(a.entrada)[0] + '.dxf'
    dibf = dibujo.dibujar_bolas if a.bolas else dibujo.dibujar
    dibujo.dibujar_fb_re(fb, re, salida, dibf=dibf, estado_inicial=_parse_fijar(a.fijar))
    print(f"Escrito {salida}")


def _cmd_calcular(a):
    from plano_y_direcciones.lectores import cargar_libreta
    from plano_y_direcciones import computo

    fb, re = cargar_libreta(a.entrada)
    registros = computo.procesar_libreta(fb, re, estado_inicial=_parse_fijar(a.fijar))

    f = open(a.salida, 'w', newline='') if a.salida else sys.stdout
    w = csv.writer(f)
    w.writerow(['id', 'nombre', 'codigo', 'tipo', 'estacion', 'E', 'N', 'Z'])
    for r in registros:
        c = r.get('coordenada') or r.get('llegada') or [None] * 3
        w.writerow([r.get('id'), r.get('nombre'), r.get('codigo'), r.get('tipo'),
                    r.get('estacion'), *c])
    if a.salida:
        f.close()
        print(f"Escrito {a.salida}")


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

    d = sub.add_parser('dibujar', help='recalcula la libreta y genera el DXF')
    d.add_argument('entrada', help='.jxl o .rw5')
    d.add_argument('-o', '--salida')
    d.add_argument('--bolas', action='store_true', help='láser como bolitas 3D')
    d.add_argument('--fijar', action='append', help=fijar_help)
    d.set_defaults(func=_cmd_dibujar)

    c = sub.add_parser('calcular', help='recalcula la libreta y escribe un CSV')
    c.add_argument('entrada', help='.jxl o .rw5')
    c.add_argument('-o', '--salida')
    c.add_argument('--fijar', action='append', help=fijar_help)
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
