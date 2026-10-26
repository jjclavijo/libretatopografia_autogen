#!/usr/bin/env -S uv run --script
#
# /// script
# dependencies = ["ezdxf","pandas"]
# ///

# coding: utf-8

import pandas as pd
from pandas.errors import ParserError
import ezdxf
import sys
import argparse

parser = argparse.ArgumentParser()

parser.add_argument('ruta', metavar='Ruta de Archivo', type=str, nargs='+',
                    help='Rutas a cargar')
parser.add_argument('--salida', metavar='salida', type=str,
                    action='store',
                    help='Archivo_de_salida')

parser.add_argument('--norte', metavar='norte', type=str,
                    action='store', default='N',
                    help='Nombre de la columna norte')

parser.add_argument('--este', metavar='este', type=str,
                    action='store', default='E',
                    help='Nombre de la columna este')

parser.add_argument('--cota', metavar='cota', type=str,
                    action='store', default='Z',
                    help='Nombre de la columna cota')

parser.add_argument('--punto', metavar='punto', type=str,
                    action='store', default='PID',
                    help='Nombre de la columna punto')

parser.add_argument('--codigo', metavar='codigo', type=str,
                    action='store', default='TEXT',
                    help='Nombre de la columna codigo')

parser.add_argument('--base', metavar='base', type=str,
                    action='store',
                    help='Nombre de la columna base')

parser.add_argument('--alt_texto', metavar='alt_texto', type=str,
                    action='store', default=1,
                    help='Nombre de la columna base')

parser.add_argument('--ndecimal', metavar='alt_texto', type=int,
                    action='store', default=2,
                    help='Numero de decimales')

parser.add_argument('--x_escala', type=float,
                    action='store', default=1,
                    help='escala en el sentido de la x')

parser.add_argument('--y_escala', type=float,
                    action='store', default=1,
                    help='escala en el sentido de la y')

parser.add_argument('--z_escala', type=float,
                    action='store', default=1,
                    help='escala en el sentido de la z')

parser.add_argument('--z_offset', type=float,
                    action='store', default=0,
                    help='offset en cota')

parser.add_argument('--flat_z',
                    action='store_true',
                    help='Textos de cota con cota real')

parser.add_argument('--no_flat_c',
                    action='store_false',
                    help='Textos de codigo con cota real')

parser.add_argument('--no_flat_p',
                    action='store_false',
                    help='Textos de punto con cota real')

parser.add_argument('--no_flat_s',
                    action='store_false',
                    help='puntos con cota real')

def coords(row,x_escala=1,y_escala=1,z_escala=1):
    return row['E']*x_escala, row['N']*y_escala, row['Z']*z_escala

def Dibuja(df, Nombre, dwg, **kwargs):

    blq = dwg.blocks.new(Nombre)

    coords_args = kwargs.get('coords_args',{})

    for n,i in df.iterrows():
#        print i['Tipo_pto']
        pos2d = list(coords(i,**coords_args)[:2])+[0.0]
        pos3d = coords(i,**coords_args)
        blq.add_point(pos2d if kwargs.get('no_flat_s',True) else pos3d, dxfattribs={'layer': 'puntos', 'color': i['color']})
        #print pos3d
        if "CP" in i and isinstance(i.CP,str) and\
            'Reflectorless' in i['CP']:
            #Si hay constante de prisma y es reflectorless
            cotlay = 'cotas_NP'
        else:
            cotlay = 'cotas'

        blq.add_text( '%.{}f'.format(args.ndecimal) % i['Z'], dxfattribs={'insert': pos2d if kwargs.get('flat_z',False) else pos3d,
                                                   'layer': cotlay, 'height': args.alt_texto, 'width': 0.85, 'color': i['color']} )
        blq.add_text( str(i['PID']), dxfattribs={'insert': pos2d if kwargs.get('no_flat_p',True) else pos3d, 'layer': 'textos', 'height': args.alt_texto,
                                                 'width': 0.85, 'color': i['color']} )
        try:
            blq.add_text( i['TEXT'], dxfattribs={'insert': pos2d if kwargs.get('no_flat_c',True) else pos3d, 'layer': 'codigos', 'height': args.alt_texto,
                                                 'width': 0.85, 'color': i['color']} )
        except:
            pass
    return Nombre

if __name__ == '__main__':

    from sys import argv

    import hashlib

    args = parser.parse_args(argv[1:])

    if args.ruta is None:
        print('¿No querías parsear nada?')
        exit()

    # Calcular un hash para identificar los bloques.
    h = hashlib.md5()
    h.update(''.join(argv[1:]).encode())

    with open(args.ruta[0],'br') as f:
        h.update(f.read())

    m5pfx = h.hexdigest()[:8]

    try:
        df = pd.read_csv(args.ruta[0])
    except ParserError:
        df = pd.read_excel(args.ruta[0])

    if args.salida is None:
        salida = '.'.join(args.ruta[0].split('.')[:-1]+['dxf'])
        #Esto es con sys.path en realidad, pero bueh.
    else:
        salida = args.salida

    diccionario = {'N':args.norte,'E':args.este,'Z':args.cota,'PID':args.punto,'TEXT':args.codigo}

    print(df.reindex(columns=diccionario.values()))

    print(list(diccionario.keys()))

    columnas_nuevas = df.reindex(columns=diccionario.values()).values.transpose()

    df = df.assign( **dict(zip(diccionario.keys(),columnas_nuevas) ))

    df['Z'] = df.Z.fillna(0) #Aceptamos un listado sin Z pero le damos cota 0

    if args.z_offset != 0:
        df['Z'] = df.Z + args.z_offset

    if args.base is not None:
        gb = df.groupby(args.base)
        puntos = [gb.get_group(i) for i in gb.groups.keys()]
    else:
        puntos = [df]

    print(puntos[0].columns)

    #Aca habria que flexibilizar la eleccion de columnas y todo eso.
    for i in range(len(puntos)):
        df = puntos[i].copy()
        try: #VILLERO MAAAAL!!!!
            df['color'] = 1
            df.loc[puntos[i].Conf_Horz_Levt < 0.5,'color'] = 2
            df.loc[puntos[i].Conf_Horz_Levt < 0.25,'color'] = 3
        except:
            df['color'] = 3
        puntos[i] = df


    drawing = ezdxf.readfile('/home/javier/Templates/Estacion/ini.dxf')
    modelspace = drawing.modelspace()

    drawing.layers.new('puntos', dxfattribs={'color': 7})
    drawing.layers.new('textos', dxfattribs={'color': 7})
    drawing.layers.new('codigos', dxfattribs={'color': 7})
    drawing.layers.new('cotas', dxfattribs={'color': 7})
    drawing.layers.new('cotas_NP', dxfattribs={'color': 7})
    #drawing.layers.new('apoyo', dxfattribs={'color': 6})

    coords_args = {'x_escala':args.x_escala,'y_escala':args.y_escala,'z_escala':args.z_escala}
    kargs = vars(args)

    if args.base is not None:
        def baseId(i):
            base_id = puntos[i].iloc[0][args.base]
            if not isinstance(base_id,str):
                base_id = f'{base_id:.0f}'
            return base_id

        bloques = [Dibuja(puntos[i], f'{m5pfx}-{baseId(i)}', drawing,coords_args=coords_args,**kargs) for i in range(len(puntos))]
    else:
        bloques = [Dibuja(puntos[i], f'{m5pfx}', drawing,coords_args=coords_args,**kargs) for i in range(len(puntos))]

    for i in bloques:
        modelspace.add_blockref(i, (0,0,0))

    drawing.saveas(salida)
