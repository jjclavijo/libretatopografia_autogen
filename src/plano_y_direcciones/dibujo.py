import ezdxf
from math import pi
from importlib.resources import files
from os import path
import plano_y_direcciones.computo as pdco
import plano_y_direcciones.parse as pdpa
from hashlib import md5

from math import atan2,degrees

CONFIG = {'no_flat_s':True, 'ndecimal':3,
          'flat_z':False,
          'alt_texto':0.05,
          'alt_texto_dir':0.01,
          'elem_color':ezdxf.const.BYLAYER}

BLOQUEBOLA = 'bola'

def iniciar_dibujo():

    ini_path = path.join(files('plano_y_direcciones'),'data/ini.dxf')

    drawing = ezdxf.readfile(ini_path)

    drawing.layers.new('REL_PRISM_puntos', dxfattribs={'color': 7})
    drawing.layers.new('REL_PRISM_textos', dxfattribs={'color': 7})
    drawing.layers.new('REL_PRISM_codigos', dxfattribs={'color': 7})
    drawing.layers.new('REL_PRISM_cotas', dxfattribs={'color': 7})
    drawing.layers.new('REL_LAS_puntos', dxfattribs={'color': 7})
    drawing.layers.new('REL_LAS_textos', dxfattribs={'color': 7})
    drawing.layers.new('REL_LAS_codigos', dxfattribs={'color': 7})
    drawing.layers.new('REL_LAS_cotas', dxfattribs={'color': 7})
    drawing.layers.new('REL_DIR_lineas', dxfattribs={'color': 7})
    drawing.layers.new('REL_DIR_textos', dxfattribs={'color': 7})
    drawing.layers.new('REL_DIR_codigos', dxfattribs={'color': 7})
    drawing.layers.new('GNSS_puntos', dxfattribs={'color': 7})
    drawing.layers.new('GNSS_textos', dxfattribs={'color': 7})
    drawing.layers.new('GNSS_codigos', dxfattribs={'color': 7})
    drawing.layers.new('GNSS_cotas', dxfattribs={'color': 7})

    # La bola para marcar puntos.
    bola = drawing.blocks.new(BLOQUEBOLA)
    c = bola.add_circle([0,0,0],0.01,dxfattribs={'color': ezdxf.const.BYBLOCK})
    c = bola.add_circle([0,0,0],0.01,dxfattribs={'color': ezdxf.const.BYBLOCK})
    rx = ezdxf.math.Matrix44.x_rotate(pi/2)
    c.transform(rx)
    c = bola.add_circle([0,0,0],0.01,dxfattribs={'color': ezdxf.const.BYBLOCK})
    ry = ezdxf.math.Matrix44.y_rotate(pi/2)
    c.transform(ry)

    return drawing

_PROHIBIDOS_BLOQUE = '<>/\\":;?*|=`'

def nuevo_bloque(dibujo, nombre):
    hash = hex(dibujo.__hash__())[-4:]
    nombre = ''.join('_' if ch in _PROHIBIDOS_BLOQUE else ch for ch in str(nombre))
    base = '-'.join([hash,nombre])
    candidato, k = base, 1
    while candidato in dibujo.blocks:      # p.ej. dos listados que se llaman igual
        k += 1
        candidato = f'{base}-{k}'
    return dibujo.blocks.new(candidato)

def se_nueva_estacion(dibujo,nombre):

    bloque = nuevo_bloque(dibujo, nombre)

    return closure_prisma(bloque),closure_laser(bloque),closure_dir(bloque),closure_bolitas(bloque)

def closure_puntos(blq, P, T, C, D):
    """
    Punto + textos de cota, nombre y código, en las capas P, T, C, D.
    Es el estilo común de prisma, láser y GNSS. Si z es None se dibuja
    en z=0 y sin texto de cota.
    """
    def add_point(x,y,z,id,desc):
        pos2d = [x,y,0]
        pos3d = [x,y,0 if z is None else z]

        blq.add_point(pos2d if CONFIG.get('no_flat_s',True) else pos3d, dxfattribs={'layer': P, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK)})

        if z is not None:
            blq.add_text( '%.{}f'.format(CONFIG.get('ndecimal',2)) % z, dxfattribs={'insert': pos2d if CONFIG.get('flat_z',False) else pos3d, 'layer': C, 'height': CONFIG.get('alt_texto',0.5), 'width': 0.85, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK)} )
        blq.add_text( str(id), dxfattribs={'insert': pos2d if CONFIG.get('no_flat_p',True) else pos3d, 'layer': T, 'height': CONFIG.get('alt_texto',0.5),
                                                 'width': 0.85, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK)} )
        if desc is not None:
            blq.add_text( desc, dxfattribs={'insert': pos2d if CONFIG.get('no_flat_c',True) else pos3d, 'layer': D, 'height': CONFIG.get('alt_texto',0.5),
                                                 'width': 0.85, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK)} )
        return blq

    return add_point

def closure_prisma(blq):
    return closure_puntos(blq, 'rel_prism_puntos', 'rel_prism_textos',
                          'rel_prism_cotas', 'rel_prism_codigos')

def closure_laser(blq):
    return closure_puntos(blq, 'REL_LAS_puntos', 'REL_LAS_textos',
                          'REL_LAS_cotas', 'REL_LAS_codigos')

def closure_gnss(blq):
    return closure_puntos(blq, 'GNSS_puntos', 'GNSS_textos',
                          'GNSS_cotas', 'GNSS_codigos')

def closure_dir(blq):
    def add_dir(x0,y0,z0,x,y,z,id,desc):
        pos2d = [x,y,0]
        pos3d = [x,y,z]

        L = 'REL_DIR_lineas'
        T = 'REL_DIR_textos'
        D = 'REL_DIR_codigos'

        ini3d = [x0,y0,z0]
        des3d = [x,y,z]

        azimut = atan2(x-x0,y-y0)

        blq.add_line(ini3d,des3d, dxfattribs={'layer': L, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK)})

        blq.add_text( str(id), dxfattribs={'insert': pos2d if CONFIG.get('no_flat_p',True) else pos3d, 'layer': T, 'height': CONFIG.get('alt_texto_dir',CONFIG.get('alt_texto',0.5)),
                                                 'width': 0.85, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK),'rotation':azimut} )
        if desc is not None:
            blq.add_text( desc, dxfattribs={'insert': pos2d if CONFIG.get('no_flat_c',True) else pos3d, 'layer': D, 'height': CONFIG.get('alt_texto_dir',CONFIG.get('alt_texto',0.5)),
                                            'width': 0.85, 'color': CONFIG.get('elem_color',ezdxf.const.BYBLOCK), 'rotation':azimut} )
        return blq
    return add_dir


def closure_bolitas(blq):
    def add_las_point(x,y,z,id,desc):
        pos3d = [x,y,z]

        P = 'REL_LAS_puntos'

        blq.add_blockref(BLOQUEBOLA,pos3d,dxfattribs={'color':ezdxf.const.BYBLOCK,'layer':P})

        return blq
    return add_las_point

def _sin_coordenada(i):
    """Registros que no se pudieron calcular (p.ej. estación sin coordenadas)."""
    c = i.get('coordenada')
    return i.get('tipo') == 'DirectReading' and (c is None or None in c)

def dibujar(datos,nombre,dwg):

    pr,las,dd,_ = se_nueva_estacion(dwg,nombre)
    blq = None # MAL

    for i in datos:
        if _sin_coordenada(i):
            continue
        if i.get('tipo','Error') == 'DirectReading':
            if i.get('prisma','Error') == 'CustomPrism':
                blq = pr(*i['coordenada'],i['nombre'],i['codigo'])
            elif i.get('prisma','Error') == 'DRTarget':
                blq = las(*i['coordenada'],i['nombre'],i['codigo'])
        elif i.get('tipo','Error') == 'AngleOnly':
            if 'salida' in i:
                blq = dd(*i['salida'],*i['llegada'],i['nombre'],i['codigo'])

    return blq

def dibujar_bolas(datos,nombre,dwg):
    #OJO QUE A VECES CON PRISMA QUEREMOS BOLITAS TAMBIEN

    pr,las,dd,bo = se_nueva_estacion(dwg,nombre)
    blq = None # MAL

    for i in datos:
        print(i)
        if _sin_coordenada(i):
            continue
        if i.get('tipo','Error') == 'DirectReading':
            if i.get('prisma','Error') == 'CustomPrism':
                blq = pr(*i['coordenada'],i['nombre'],i['codigo'])
            elif i.get('prisma','Error') == 'DRTarget':
                blq = bo(*i['coordenada'],i['nombre'],i['codigo'])
        elif i.get('tipo','Error') == 'AngleOnly':
            if 'salida' in i:
                blq = dd(*i['salida'],*i['llegada'],i['nombre'],i['codigo'])

    return blq

from itertools import chain

def dibujar_fb_re(fb,re,outfile,filtro=None,dibf=dibujar,transformer=None,
                  estado_inicial=None,politica=pdco.es.POLITICA_DEFAULT,dwg=None):
    """
    Recalcula la libreta (computo.calcular_libreta, con estado dinámico)
    y dibuja un bloque por estación. Filtro y transformer se aplican al
    final, sobre lo ya calculado.

    dwg: dibujo ya iniciado (p.ej. con coordenadas GNSS agregadas con
         agregar_coordenadas). Si es None se inicia uno nuevo.

    Devuelve el estado final ({nombre: PuntoEstado}).
    """

    estaciones, estado = pdco.calcular_libreta(fb, re, estado_inicial, politica)

    if dwg is None:
        dwg = iniciar_dibujo()

    for s, reg_est, registros in estaciones:

        datos = pdco.aplicar_salida(reg_est, registros, filtro, transformer)

        blq = dibf(datos,s,dwg)

        if blq is None:
            print(f"{s} está vacía")
            continue
        else:
            print(f"{s} está llena")

        dwg.modelspace().add_blockref(blq.name,(0,0,0))

    dwg.saveas(outfile)

    return estado

CLOSURES_CAPA = {'GNSS': closure_gnss, 'PRISMA': closure_prisma, 'LASER': closure_laser}

def dibujar_coordenadas(datos,nombre,dwg,capa=None,laser_bolas=False):
    """
    Dibuja registros de coordenadas (lectores.coordenadas, tipo
    'Coordinates') con el mismo estilo que los puntos medidos.

    Cada registro va a las capas que diga registro['capa'] ('GNSS',
    'PRISMA' o 'LASER'; GNSS si no dice nada). `capa` fuerza una para todos.
    laser_bolas: los LASER como bolitas 3D (como dibujar_bolas).

    Devuelve el bloque, o None si no se dibujó nada.
    """
    blq = nuevo_bloque(dwg, nombre)
    funciones = {k: f(blq) for k, f in CLOSURES_CAPA.items()}
    if laser_bolas:
        funciones['LASER'] = closure_bolitas(blq)
    hay = False

    for i in datos:
        c = i.get('coordenada')
        if i.get('tipo') != 'Coordinates' or c is None or c[0] is None or c[1] is None:
            continue
        k = capa or i.get('capa') or 'GNSS'
        if k not in funciones:
            raise ValueError(f"Capa desconocida {k!r} (válidas: {', '.join(CLOSURES_CAPA)})")
        funciones[k](*c, i['nombre'], i.get('codigo'))
        hay = True

    return blq if hay else None

def agregar_coordenadas(dwg, grupos, filtro=None, transformer=None, dibf=dibujar_coordenadas,
                        capa=None):
    """
    Agrega a `dwg` un bloque por grupo. grupos = [(nombre, registros), ...]
    (ver lectores.coordenadas.agrupar). Filtro y transformer al final,
    igual que en dibujar_fb_re. `capa` fuerza la capa (ver dibujar_coordenadas).
    """
    for nombre, registros in grupos:
        datos = registros if filtro is None else filter(filtro, registros)
        if transformer is not None:
            datos = map(transformer, datos)
        blq = dibf(datos, nombre, dwg, capa=capa) if capa else dibf(datos, nombre, dwg)
        if blq is None:
            print(f"{nombre} está vacío")
            continue
        dwg.modelspace().add_blockref(blq.name,(0,0,0))
    return dwg

def dibujar_csv(grupos, outfile, filtro=None, transformer=None, dwg=None, capa=None):
    """Listado(s) de coordenadas -> DXF."""
    if dwg is None:
        dwg = iniciar_dibujo()
    agregar_coordenadas(dwg, grupos, filtro, transformer, capa=capa)
    dwg.saveas(outfile)
    return dwg

def dibujar_bolas_coords(datos,nombre,dwg):

    pr,las,dd,bo = se_nueva_estacion(dwg,nombre)
    blq = None # MAL

    for i in datos:
        blq = bo(*i,None,None)

    return blq

def dibujar_lista(datos,outfile,filtro=None,dibf=dibujar_bolas_coords):

    dwg = iniciar_dibujo()

    a = md5()
    for i in datos:
        a.update('{}'.format(i[0]).encode())
    a.hexdigest()

    s = a.hexdigest()

    blq = dibf(datos,s,dwg)

    if blq is None:
        print(f"{s} está vacía")
    else:
        print(f"{s} está llena")

    dwg.modelspace().add_blockref(blq.name,(0,0,0))

    dwg.saveas(outfile)

