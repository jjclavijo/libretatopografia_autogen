"""
Estado de una sesión de la GUI: archivos cargados (libretas, listados,
transformaciones), opciones de generación (las mismas del comando
`plano-y-direcciones dibujar`), líneas de regresión y el último DXF.

No sabe nada de HTTP: el servidor (servidor.py) sólo traduce pedidos a
métodos de `Sesion`. Todo lo que dibuja pasa por las mismas funciones que el
CLI (cli._filtro, cli._fijar, cli._cargar_transformacion, dibujo.*).
"""

import argparse
import contextlib
import copy
import io
import itertools
import math
import os
import re as _re
import tempfile
import threading
import warnings
from os import path

import numpy as np
from lxml import etree

from plano_y_direcciones import cli, computo, dibujo, helmert, vincular
from plano_y_direcciones import estado as es
from plano_y_direcciones import parse as pa
from plano_y_direcciones.lectores import (EXT_LISTADOS, LECTORES, cargar_arbol,
                                          leer_coordenadas, libreta_de_arbol)

# El CONFIG de dibujo es global del módulo: se restaura antes de cada DXF.
CONFIG_ORIGINAL = dict(dibujo.CONFIG)
_LOCK_DIBUJO = threading.Lock()

CAPA_REGRESION = 'REGRESION'
CAPA_EXTENSION = 'REL_DIR_EXTENDIDAS'    # direcciones estiradas hasta un corte
CAPA_ESQUINA = 'ESQUINAS'                # punto + nombre de cada esquina
TIPOS_OPERACION = ('extender', 'esquina')

# Opciones de `dibujar` que en la GUI no son texto libre
NO_EN_GUI = {'help', 'entrada', 'salida'}
OPCIONES_LISTADO = {'csv', 'fijar_csv'}         # -> ids de listados cargados
OPCION_TRANSFORMACION = 'transformacion'       # -> id de una transformación cargada


def _parser_dibujar():
    ap = cli._parser()
    return ap._subparsers._group_actions[0].choices['dibujar']


def describir_opciones():
    """
    Las opciones del comando `dibujar`, sacadas del mismo argparse del CLI,
    para que la GUI arme el formulario. Así siempre son las mismas.
    """
    d = _parser_dibujar()
    grupos = []
    for g in d._action_groups:
        items = []
        for a in g._group_actions:
            if a.dest in NO_EN_GUI:
                continue
            if isinstance(a, argparse._StoreTrueAction):
                tipo = 'flag'
            elif a.dest in OPCIONES_LISTADO:
                tipo = 'listados'
            elif a.dest == OPCION_TRANSFORMACION:
                tipo = 'transformacion'
            elif isinstance(a, argparse._AppendAction):
                tipo = 'lista'
            elif a.choices:
                tipo = 'opcion'
            elif a.type in (int, float):
                tipo = 'numero'
            else:
                tipo = 'texto'
            items.append({'dest': a.dest, 'opcion': a.option_strings[0] if a.option_strings else a.dest,
                          'ayuda': (a.help or '') % {'default': a.default} if a.help else '',
                          'tipo': tipo, 'metavar': a.metavar,
                          'choices': list(a.choices) if a.choices else None,
                          'default': a.default if not isinstance(a.default, (list, tuple)) else list(a.default),
                          'entero': a.type is int})
        if items:
            titulo = {'options': 'general', 'positional arguments': 'general'}.get(g.title, g.title)
            grupos.append({'titulo': titulo, 'opciones': items})
    return grupos


def opciones_default():
    d = _parser_dibujar()
    a = d.parse_args(['x'])
    out = {k: v for k, v in vars(a).items() if k not in NO_EN_GUI and k != 'func'}
    out['transformacion_funcion'] = ''
    return out


class Archivo:
    _ids = itertools.count(1)

    def __init__(self, nombre, ruta, tipo):
        self.id = f"a{next(self._ids)}"
        self.nombre = nombre
        self.base = path.splitext(nombre)[0]
        self.ruta = ruta
        self.tipo = tipo              # 'libreta' | 'listado' | 'transformacion'
        self.visible = True
        self.arbol = None
        self.historial = []           # bytes del XML antes de cada edición
        self.editado = False
        if tipo == 'libreta':
            self.arbol = cargar_arbol(ruta)
            libreta_de_arbol(self.arbol)          # valida que tenga FieldBook

    @property
    def fb_re(self):
        return libreta_de_arbol(self.arbol)

    def guardar_historial(self):
        self.historial.append(etree.tostring(self.arbol))
        del self.historial[:-50]
        self.editado = True

    def deshacer(self):
        if not self.historial:
            raise ValueError("No hay nada para deshacer")
        self.arbol = etree.ElementTree(etree.fromstring(self.historial.pop()))
        self.editado = bool(self.historial)

    def xml_bytes(self):
        a = etree.ElementTree(etree.fromstring(etree.tostring(self.arbol)))
        etree.indent(a, space="\t")
        return etree.tostring(a, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    def resumen(self):
        return {'id': self.id, 'nombre': self.nombre, 'tipo': self.tipo, 'visible': self.visible,
                'editado': self.editado, 'deshacer': len(self.historial)}


def _f(x, nd=4):
    if x is None:
        return None
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else round(x, nd)


def _capa_registro(r):
    t = r.get('tipo')
    if r.get('codigo') == 'Estacion' and 'id' not in r:
        return 'ESTACION'
    if t == 'AngleOnly':
        return 'DIR'
    if t == 'Coordinates':
        return r.get('capa') or 'GNSS'
    return {'CustomPrism': 'PRISMA', 'DRTarget': 'LASER'}.get(r.get('prisma'), 'PRISMA')


def calcular_con_detalle(fb, re, estado_inicial=None, politica=es.POLITICA_DEFAULT):
    """
    Lo mismo que computo.calcular_libreta (mismo orden y mismas funciones),
    pero guarda además, por estación, de dónde salió la coordenada de la
    estación y de la orientación (las fuentes de parse.buscar_datos_estacion
    con el estado de ese momento). La GUI lo necesita para mostrar el origen.
    """
    if estado_inicial and not all(isinstance(v, es.PuntoEstado) for v in estado_inicial.values()):
        estado = es.estado_desde_coords(estado_inicial)
    else:
        estado = dict(estado_inicial or {})
    cache = {}
    estaciones, detalle = [], {}
    for s in [x.attrib['ID'] for x in fb.xpath('StationRecord[@ID]')]:
        pids = fb.xpath(f'PointRecord[StationID[text()="{s}"]]/@ID')
        if not pids:
            continue
        reg_est = computo.registro_de_estacion(s, pids[0], fb, re, estado, cache)
        pr = pa.registro_por_id(fb, 'PointRecord', pids[0], cache)[0]
        _h, _v, _d, _t, e, o = pa.lectura_a_hvdPkt(pr)
        f_est, f_or, angol, altura = pa.buscar_datos_estacion(e, o, fb, re, estado, cache)
        detalle[s] = {'fuentes_estacion': f_est, 'fuentes_orientacion': f_or,
                      'lectura_orientacion': angol, 'altura': altura, 'backbearing_id': o}
        registros, estado = computo.procesar_estacion(s, fb, re, estado, politica, cache)
        estaciones.append((s, reg_est, registros))
    return estaciones, estado, detalle


def _origen(fuentes):
    for k in pa.PRIORIDAD:
        if k in fuentes:
            return k, fuentes[k]
    if 'azimuth' in fuentes:
        return 'azimut', None
    return None, None


class Sesion:
    def __init__(self, directorio=None):
        self._tmp = tempfile.TemporaryDirectory(prefix='toposerver-') if directorio is None else None
        self.dir = directorio or self._tmp.name
        self.archivos = {}
        self.opciones = opciones_default()
        self.lineas = []               # [{id, nombre, capa, metodo, claves}]
        self._ids_lineas = itertools.count(1)
        self.operaciones = []          # [{id, tipo, a, b, nombre}] (ver aplicar_operacion)
        self._ids_ops = itertools.count(1)
        self.lock = threading.RLock()
        self.version = 0
        self.dxf = None
        self.vista = {'entidades': [], 'puntos': [], 'lineas': [], 'operaciones': [], 'rectas': []}
        self.puntos = {}
        self.calculos = {}             # archivo_id -> (estaciones, estado, detalle)
        self.avisos = []
        self.error = None

    # --- archivos ---------------------------------------------------------

    def agregar_archivo(self, nombre, contenido: bytes):
        nombre = path.basename(nombre) or 'archivo'
        ext = path.splitext(nombre)[1].lower()
        if ext in LECTORES:
            tipo = 'libreta'
        elif ext in EXT_LISTADOS:
            tipo = 'listado'
        elif ext == '.py':
            tipo = 'transformacion'
        else:
            raise ValueError(f"No sé qué hacer con {ext!r}: libretas {', '.join(LECTORES)}, "
                             f"listados {', '.join(EXT_LISTADOS)} o transformaciones .py")
        with self.lock:
            d = tempfile.mkdtemp(dir=self.dir)
            ruta = path.join(d, nombre)
            with open(ruta, 'wb') as f:
                f.write(contenido)
            a = Archivo(nombre, ruta, tipo)
            self.archivos[a.id] = a
            if tipo == 'listado':          # un listado nuevo se dibuja (--csv) por defecto
                self.opciones['csv'] = list(self.opciones.get('csv') or []) + [a.id]
            elif tipo == 'transformacion' and not self.opciones.get('transformacion'):
                self.opciones['transformacion'] = a.id
            self.regenerar()
            return a

    def agregar_transformacion(self, codigo, nombre='transformacion.py'):
        if not nombre.endswith('.py'):
            nombre += '.py'
        return self.agregar_archivo(nombre, codigo.encode('utf-8'))

    def archivo(self, aid, tipo=None):
        try:
            a = self.archivos[aid]
        except KeyError:
            raise KeyError(f"No existe el archivo {aid}")
        if tipo and a.tipo != tipo:
            raise ValueError(f"{a.nombre} no es {tipo}")
        return a

    def quitar_archivo(self, aid):
        with self.lock:
            self.archivo(aid)
            del self.archivos[aid]
            for k in OPCIONES_LISTADO:
                self.opciones[k] = [x for x in (self.opciones.get(k) or []) if x != aid] or None
            if self.opciones.get('transformacion') == aid:
                self.opciones['transformacion'] = None
            self.regenerar()

    def set_visible(self, aid, visible):
        with self.lock:
            self.archivo(aid).visible = bool(visible)
            self.regenerar()

    # --- opciones ---------------------------------------------------------

    def set_opciones(self, nuevas):
        with self.lock:
            base = opciones_default()
            tipos = {o['dest']: o for g in describir_opciones() for o in g['opciones']}
            for k, v in nuevas.items():
                if k not in base:
                    continue
                o = tipos.get(k)
                if o and o['tipo'] == 'numero':
                    v = None if v in ('', None) else (int(v) if o['entero'] else float(v))
                elif o and o['tipo'] == 'flag':
                    v = bool(v)
                elif o and o['tipo'] in ('lista', 'listados'):
                    if isinstance(v, str):
                        v = [x.strip() for x in v.splitlines() if x.strip()]
                    v = list(v) or None
                elif v == '':
                    v = None
                self.opciones[k] = v
            self.regenerar()

    def _namespace(self):
        """Las opciones como el Namespace que arma argparse en el CLI."""
        o = dict(self.opciones)
        ns = argparse.Namespace(**{k: v for k, v in o.items() if k != 'transformacion_funcion'})
        for k in OPCIONES_LISTADO:
            ids = o.get(k) or []
            setattr(ns, k, [self.archivos[i].ruta for i in ids
                            if i in self.archivos and self.archivos[i].tipo == 'listado'] or None)
        t = o.get('transformacion')
        if t and t in self.archivos:
            fn = (o.get('transformacion_funcion') or '').strip()
            ns.transformacion = self.archivos[t].ruta + (f':{fn}' if fn else '')
        else:
            ns.transformacion = None
        if ns.capa:
            ns.capa = ns.capa.upper()
        return ns

    # --- cálculo y DXF ----------------------------------------------------

    def libretas(self, solo_visibles=False):
        return [a for a in self.archivos.values()
                if a.tipo == 'libreta' and (a.visible or not solo_visibles)]

    def regenerar(self):
        with self.lock:
            avisos = []
            try:
                with warnings.catch_warnings(record=True) as w, \
                        contextlib.redirect_stdout(io.StringIO()):
                    warnings.simplefilter('always')
                    self._construir()
                avisos = sorted({str(x.message) for x in w})
                self.error = None
            except SystemExit as e:              # errores de los helpers del CLI
                self.error = str(e)
            except Exception as e:               # noqa: BLE001 - se muestra en la GUI
                self.error = f"{type(e).__name__}: {e}"
            self.avisos = avisos
            self.version += 1
            return self.error

    def _construir(self):
        a = self._namespace()
        with _LOCK_DIBUJO:
            dibujo.CONFIG.clear()
            dibujo.CONFIG.update(CONFIG_ORIGINAL)
            cli._configurar_dibujo(a)
            try:
                t = cli._cargar_transformacion(a)
                filtro = cli._filtro(a)
                fijar = cli._fijar(a)
                dibf = dibujo.dibujar_bolas if a.bolas else dibujo.dibujar
                dwg = dibujo.iniciar_dibujo()
                msp = dwg.modelspace()
                bloques, puntos, calculos = {}, {}, {}

                # listados (--csv), cada uno con su archivo de origen
                for aid in self.opciones.get('csv') or []:
                    arch = self.archivos.get(aid)
                    if arch is None or arch.tipo != 'listado' or not arch.visible:
                        continue
                    antes = {b.name for b in dwg.blocks}
                    grupos = cli._grupos_csv([arch.ruta], a)
                    tt = t if a.transformar_csv else None
                    dibujo.agregar_coordenadas(dwg, grupos, transformer=tt,
                                               capa=a.capa if a.forzar_capa else None)
                    for b in dwg.blocks:
                        if b.name not in antes:
                            bloques[b.name] = arch.id
                    k = 0
                    for gnombre, regs in grupos:
                        for r in regs:
                            k += 1
                            r2 = tt(r) if tt else r
                            self._agregar_punto(puntos, arch, f"{arch.id}:{k}", r2,
                                                estacion=gnombre, capa_forzada=a.capa if a.forzar_capa else None)

                # libretas
                for arch in self.libretas(solo_visibles=True):
                    fb, re = arch.fb_re
                    estaciones, estado, detalle = calcular_con_detalle(fb, re, fijar)
                    calculos[arch.id] = (estaciones, estado, detalle)
                    for sid, reg_est, regs in estaciones:
                        datos = list(computo.aplicar_salida(reg_est, regs, filtro, t))
                        blq = dibf(iter(datos), f"{arch.base}_{reg_est['nombre']}", dwg)
                        if blq is not None:
                            msp.add_blockref(blq.name, (0, 0, 0))
                            bloques[blq.name] = arch.id
                        for r in datos:
                            clave = f"{arch.id}:{r['id']}" if 'id' in r else f"{arch.id}:est:{sid}"
                            self._agregar_punto(puntos, arch, clave, r, estacion=reg_est['nombre'],
                                                station_id=sid)
                # libretas ocultas: igual se calculan (para vincular contra ellas)
                for arch in self.libretas():
                    if arch.id not in calculos:
                        fb, re = arch.fb_re
                        calculos[arch.id] = calcular_con_detalle(fb, re, fijar)

                lineas, operaciones, rectas = self._geometria(dwg, puntos)
            finally:
                dibujo.CONFIG.clear()
                dibujo.CONFIG.update(CONFIG_ORIGINAL)

        s = io.StringIO()
        dwg.write(s)
        self.dxf = s.getvalue().encode(dwg.output_encoding or 'utf-8', errors='replace')
        self.puntos = puntos
        self.calculos = calculos
        self.vista = {'entidades': extraer_entidades(dwg, bloques),
                      'puntos': list(puntos.values()), 'lineas': lineas,
                      'operaciones': operaciones, 'rectas': rectas}

    def _agregar_punto(self, puntos, arch, clave, r, estacion=None, station_id=None, capa_forzada=None):
        if r.get('tipo') == 'AngleOnly':
            c = r.get('llegada')
        else:
            c = r.get('coordenada')
        if not c or c[0] is None or c[1] is None:
            return
        capa = capa_forzada or _capa_registro(r)
        puntos[clave] = {
            'clave': clave, 'archivo_id': arch.id, 'archivo': arch.nombre,
            'estacion': estacion, 'station_id': station_id, 'id': r.get('id'),
            'nombre': None if r.get('nombre') is None else str(r.get('nombre')),
            'codigo': None if r.get('codigo') is None else str(r.get('codigo')),
            'tipo': r.get('tipo'), 'clasificacion': r.get('clasificacion'), 'capa': capa,
            'E': _f(c[0]), 'N': _f(c[1]), 'Z': _f(c[2] if len(c) > 2 else None),
        }
        if r.get('tipo') == 'AngleOnly' and r.get('salida'):
            puntos[clave]['salida'] = [_f(x) for x in r['salida'][:3]]

    # --- líneas de regresión ----------------------------------------------

    def agregar_linea(self, claves, metodo='ortogonal', capa=CAPA_REGRESION, nombre=None):
        with self.lock:
            claves = [c for c in dict.fromkeys(claves)]
            ok = [self.puntos[c] for c in claves if c in self.puntos]
            if len(ok) < 2:
                raise ValueError("Hacen falta al menos dos puntos seleccionados")
            ajuste_linea(ok, metodo)            # valida antes de guardar
            lid = f"L{next(self._ids_lineas)}"
            self.lineas.append({'id': lid, 'nombre': nombre or lid, 'capa': (capa or CAPA_REGRESION).strip(),
                                'metodo': metodo, 'claves': claves})
            self.regenerar()
            return lid

    def quitar_linea(self, lid):
        with self.lock:
            self.lineas = [x for x in self.lineas if x['id'] != lid]
            self.regenerar()

    # --- extender / esquina ------------------------------------------------

    def agregar_operacion(self, tipo, a, b, nombre=None):
        """
        tipo 'extender': la recta a se estira (o recorta) hasta cortar a b.
        tipo 'esquina': fillet de radio 0, las dos hasta el corte + punto.
        a, b: 'dir:<clave del punto AngleOnly>' o 'reg:<id de regresión>'.
        Se guarda la operación (no el resultado): se recalcula en cada DXF.
        """
        if tipo not in TIPOS_OPERACION:
            raise ValueError(f"Operación desconocida {tipo!r}")
        if a == b:
            raise ValueError("Hacen falta dos rectas distintas")
        with self.lock:
            oid = f"X{next(self._ids_ops)}"
            self.operaciones.append({'id': oid, 'tipo': tipo, 'a': a, 'b': b,
                                     'nombre': (nombre or '').strip() or oid})
            self.regenerar()
            info = next((o for o in self.vista.get('operaciones', []) if o['id'] == oid), None)
            if self.error or info is None or info.get('error'):
                motivo = self.error or (info or {}).get('error') or 'no se pudo calcular'
                self.operaciones = [o for o in self.operaciones if o['id'] != oid]
                self.regenerar()
                raise ValueError(motivo)
            return info

    def quitar_operacion(self, oid):
        with self.lock:
            self.operaciones = [o for o in self.operaciones if o['id'] != oid]
            self.regenerar()

    def _geometria(self, dwg, puntos):
        """
        Regresiones, direcciones y operaciones sobre ellas, y su dibujo en el
        modelspace (los bloques de las estaciones no se tocan).
        Devuelve (lineas, operaciones, rectas) para la GUI.
        """
        msp = dwg.modelspace()
        lineas, segs = [], {}
        for ln in self.lineas:
            ok = [puntos[c] for c in ln['claves'] if c in puntos]
            info = dict(ln, n=len(ok))
            if len(ok) >= 2:
                info.update(ajuste_linea(ok, ln['metodo']))
                segs['reg:' + ln['id']] = [list(info['p0']), list(info['p1'])]
            else:
                info['error'] = 'quedan menos de dos puntos'
            lineas.append(info)
        for clave, p in puntos.items():
            if p.get('tipo') == 'AngleOnly' and p.get('salida'):
                segs['dir:' + clave] = [list(p['salida']), [p['E'], p['N'], p['Z']]]
        originales = {k: [list(x) for x in v] for k, v in segs.items()}

        operaciones = []
        for op in self.operaciones:
            info = dict(op)
            try:
                info.update(aplicar_operacion(segs, op))
            except ValueError as e:
                info['error'] = str(e)
            operaciones.append(info)

        def capa(nombre, color):
            if nombre not in dwg.layers:
                dwg.layers.new(nombre, dxfattribs={'color': color})
            return nombre

        for info in lineas:
            seg = segs.get('reg:' + info['id'])
            if seg:
                info['dibujada'] = seg
                msp.add_line(_z0(seg[0]), _z0(seg[1]), dxfattribs={'layer': capa(info['capa'], 1)})
        for k, seg in segs.items():
            if k.startswith('dir:') and seg != originales[k]:
                msp.add_line(_z0(seg[0]), _z0(seg[1]), dxfattribs={'layer': capa(CAPA_EXTENSION, 3)})
        alto = dibujo.CONFIG.get('alt_texto', 0.05)
        for info in operaciones:
            if info['tipo'] == 'esquina' and 'punto' in info:
                c = _z0(info['punto'])
                msp.add_point(c, dxfattribs={'layer': capa(CAPA_ESQUINA, 6)})
                msp.add_text(info['nombre'], dxfattribs={'insert': c, 'layer': CAPA_ESQUINA,
                                                         'height': alto, 'width': 0.85})

        rectas = []
        for k, seg in segs.items():
            if k.startswith('reg:'):
                ln = next(x for x in lineas if 'reg:' + x['id'] == k)
                rectas.append({'ref': k, 'tipo': 'regresión', 'nombre': ln['nombre'], 'archivo_id': None,
                               'p0': seg[0][:2], 'p1': seg[1][:2]})
            else:
                p = puntos[k[4:]]
                rectas.append({'ref': k, 'tipo': 'dirección', 'nombre': f"{p['nombre']} desde {p['estacion']}",
                               'archivo_id': p['archivo_id'], 'p0': seg[0][:2], 'p1': seg[1][:2]})
        return lineas, operaciones, rectas

    # --- estaciones -------------------------------------------------------

    def estaciones(self, aid):
        with self.lock:
            arch = self.archivo(aid, 'libreta')
            fb, _re = arch.fb_re
            estaciones, _estado, detalle = self.calculos.get(aid) or calcular_con_detalle(*arch.fb_re)
            npuntos = {sid: len(regs) for sid, _r, regs in estaciones}
            fijados = set(cli._fijar(self._namespace()) or {})
            out = []
            for st in fb.xpath('StationRecord[@ID]'):
                sid = st.get('ID')
                _st, bb, pe, po = vincular.registros_de_estacion(fb, sid)
                d = detalle.get(sid, {})
                o_est, c_est = _origen(d.get('fuentes_estacion', {}))
                o_or, c_or = _origen(d.get('fuentes_orientacion', {}))
                az = None
                if c_est and c_or and None not in c_est[:2] and None not in c_or[:2]:
                    az = vincular.azimut(c_est, c_or)
                nombre_or = bb.findtext('BackSight') if bb is not None else None
                compartidos = vincular.otras_estaciones_que_usan(
                    fb, sid, {st.findtext('StationName'), nombre_or})
                out.append({
                    'station_id': sid, 'nombre': st.findtext('StationName'),
                    'orientacion': nombre_or,
                    'altura_instrumento': _f(st.findtext('TheodoliteHeight')),
                    'lectura_orientacion': _f(d.get('lectura_orientacion')),
                    'origen_estacion': o_est, 'coord_estacion': [_f(x) for x in c_est] if c_est else None,
                    'origen_orientacion': o_or, 'coord_orientacion': [_f(x) for x in c_or] if c_or else None,
                    'azimut': _f(az, 6), 'azimut_dms': vincular.dms(az) if az is not None else None,
                    'estacion_cargada': [_f(x) for x in vincular.leer_grid(pe)] if pe is not None else None,
                    'orientacion_cargada': [_f(x) for x in vincular.leer_grid(po)] if po is not None else None,
                    'fijada': st.findtext('StationName') in fijados,
                    'compartidos': compartidos,
                    'puntos': npuntos.get(sid, 0),
                })
            return out

    def fijar_estacion(self, aid, sid, E, N, Z, azimut=None):
        with self.lock:
            arch = self.archivo(aid, 'libreta')
            fb, _ = arch.fb_re
            prueba = copy.deepcopy(arch.arbol)
            vincular.fijar_estacion(libreta_de_arbol(prueba)[0], sid, E, N, Z, azimut)   # valida
            arch.guardar_historial()
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter('always')
                cambios = vincular.fijar_estacion(fb, sid, E, N, Z, azimut)
            self.regenerar()
            return {'cambios': _cambios(cambios), 'avisos': [str(x.message) for x in w]}

    def _referencias(self, aid, sid, fuentes):
        """
        Coordenadas de referencia para vincular la estación sid de aid.
        Devuelve (propios, resto, aportes): resto promedia todos los aportes
        de cada punto; aportes = {punto: [(origen, (E, N, Z)), ...]}.
        """
        fuentes = set(fuentes or ('estaciones', 'archivos', 'listados'))
        estaciones, _e, _d = self.calculos.get(aid) or calcular_con_detalle(*self.archivo(aid).fb_re)
        por_est = vincular.coords_por_estacion(estaciones)
        propios = por_est.get(sid, {})
        aportes = {}

        def aportar(origen, pts):
            for n, c in pts.items():
                if c is not None and c[0] is not None and c[1] is not None:
                    aportes.setdefault(n, []).append((origen, tuple(c)))

        if 'estaciones' in fuentes:
            nombres = {s: r['nombre'] for s, r, _ in estaciones}
            for s, pts in por_est.items():
                if s != sid:
                    aportar(f"estación {nombres.get(s, s)}", pts)
        if 'archivos' in fuentes:
            for oid, (est2, _e2, _d2) in self.calculos.items():
                if oid == aid or oid not in self.archivos:
                    continue
                nombres = {s: r['nombre'] for s, r, _ in est2}
                for s2, pts in vincular.coords_por_estacion(est2).items():
                    aportar(f"{self.archivos[oid].nombre} ({nombres.get(s2, s2)})", pts)
        if 'listados' in fuentes:
            a = self._namespace()
            for l in [x for x in self.archivos.values() if x.tipo == 'listado']:
                pts = {}
                for r in cli._leer_csv(l.ruta, a):
                    pts.setdefault(str(r['nombre']), tuple(r['coordenada']))
                aportar(l.nombre, pts)
        resto = {}
        for n, cs in aportes.items():
            zs = [c[2] for _o, c in cs if len(c) > 2 and c[2] is not None]
            resto[n] = (float(np.mean([c[0] for _o, c in cs])), float(np.mean([c[1] for _o, c in cs])),
                        float(np.mean(zs)) if zs else None)
        return propios, resto, aportes

    def comunes(self, aid, sid, fuentes=None):
        """
        Puntos medidos desde la estación que también están en la referencia.
        `dispersion`: la mayor distancia en planta entre los aportes que se
        promedian para la referencia (si es grande, alguna fuente está en
        otro marco: p.ej. otro archivo con la misma estación sin vincular).
        """
        with self.lock:
            propios, resto, aportes = self._referencias(aid, sid, fuentes)
            filas = []
            for n in sorted(set(propios) & set(resto), key=_orden_natural):
                p, r = propios[n], resto[n]
                cs = [c for _o, c in aportes[n]]
                disp = max((math.hypot(a[0] - b[0], a[1] - b[1]) for a in cs for b in cs), default=0.0)
                filas.append({'punto': n,
                              'E': _f(p[0]), 'N': _f(p[1]), 'Z': _f(p[2]),
                              'E_ref': _f(r[0]), 'N_ref': _f(r[1]), 'Z_ref': _f(r[2]),
                              'dif_planta': _f(math.hypot(p[0] - r[0], p[1] - r[1]), 3),
                              'dispersion': _f(disp, 3),
                              'origen': sorted({o for o, _c in aportes[n]})})
            return filas

    def vincular(self, aid, sid, puntos, metodo='helmert', modo='2D-rigida', aplicar=False,
                 fuentes=None, usar_direcciones=True, usar_distancias=True,
                 sigma_dir=3.0, sigma_dist_mm=2.0):
        with self.lock:
            arch = self.archivo(aid, 'libreta')
            propios, resto, aportes = self._referencias(aid, sid, fuentes)
            puntos = [p for p in puntos if p in propios and p in resto]
            dispersos = [p for p in puntos
                         if max((math.hypot(a[0] - b[0], a[1] - b[1])
                                 for _o, a in aportes[p] for _o2, b in aportes[p]), default=0) > 0.05]
            trabajo = arch.arbol if aplicar else copy.deepcopy(arch.arbol)
            fb = libreta_de_arbol(trabajo)[0]
            out = {'metodo': metodo, 'puntos': puntos}
            if metodo == 'helmert':
                minimo = helmert.MINIMO_PUNTOS[modo]
                if len(puntos) < minimo:
                    raise ValueError(f"El modo {modo} necesita al menos {minimo} puntos comunes")
                r = helmert.ajustar(propios, resto, [(n, n) for n in puntos], modo=modo,
                                    etiqueta_origen='estación', etiqueta_destino='referencia')
                res = helmert.residuos(r.funcion, propios, resto, [(n, n) for n in puntos])
                out['resumen'] = r.resumen()
                out['residuos'] = [{'punto': x['origen'], 'dE_mm': _f(x['dE'] * 1000, 1),
                                    'dN_mm': _f(x['dN'] * 1000, 1),
                                    'dZ_mm': None if x['dZ'] is None else _f(x['dZ'] * 1000, 1)}
                                   for x in res]
                if aplicar:
                    arch.guardar_historial()
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter('always')
                    E, N, Z, az, cambios = vincular.vincular_por_helmert(fb, sid, r.funcion)
            elif metodo == 'reseccion':
                obs = vincular.observaciones_de_estacion(fb, sid)
                conocidos = {n: resto[n] for n in puntos}
                r = vincular.reseccion(obs, conocidos, usar_direcciones, usar_distancias,
                                       float(sigma_dir), (float(sigma_dist_mm) / 1000, 2e-6))
                out['resumen'] = (f"Resección (maqueta): {r['observaciones']} observaciones, "
                                  f"σ₀ = {r['sigma0']:.2f}\n"
                                  f"σE = {r['sigma_E']*1000:.1f} mm  σN = {r['sigma_N']*1000:.1f} mm  "
                                  f"σω = {r['sigma_omega']:.1f}″\n"
                                  f"cero del círculo ω = {vincular.dms(r['omega'])}")
                out['residuos'] = [{'punto': x['punto'], 'tipo': x['tipo'],
                                    'residuo': _f(x['residuo'], 1), 'unidad': x['unidad']}
                                   for x in r['residuos']]
                if aplicar:
                    arch.guardar_historial()
                with warnings.catch_warnings(record=True) as w:
                    warnings.simplefilter('always')
                    az, cambios = vincular.aplicar_reseccion(fb, sid, r)
                E, N, Z = r['E'], r['N'], r['Z']
            else:
                raise ValueError(f"Método desconocido {metodo!r}")
            out.update({'E': _f(E), 'N': _f(N), 'Z': _f(Z), 'azimut': _f(az, 6),
                        'azimut_dms': vincular.dms(az), 'cambios': _cambios(cambios),
                        'avisos': [str(x.message) for x in w] + (
                            [f"Referencia con dispersión > 5 cm en {', '.join(dispersos)}: las fuentes "
                             "que se promedian no coinciden (¿otro archivo sin vincular?)"] if dispersos else []),
                        'aplicado': bool(aplicar)})
            if aplicar:
                self.regenerar()
            return out

    # --- XML ----------------------------------------------------------------

    def xml(self, aid):
        with self.lock:
            arch = self.archivo(aid, 'libreta')
            b = arch.xml_bytes()
            raiz = etree.fromstring(b)
            registros = []
            fbn = raiz.find('FieldBook')
            if fbn is not None:
                for el in fbn:
                    if isinstance(el.tag, str) and el.get('ID'):
                        registros.append([el.sourceline, el.get('ID'), el.tag,
                                          el.findtext('Name') or el.findtext('StationName') or ''])
            return {'texto': b.decode('utf-8'), 'registros': registros}

    def set_xml(self, aid, texto):
        with self.lock:
            arch = self.archivo(aid, 'libreta')
            parser = etree.XMLParser(remove_blank_text=False)
            nuevo = etree.ElementTree(etree.fromstring(texto.encode('utf-8'), parser))
            libreta_de_arbol(nuevo)
            arch.guardar_historial()
            arch.arbol = nuevo
            self.regenerar()

    def deshacer(self, aid):
        with self.lock:
            self.archivo(aid, 'libreta').deshacer()
            self.regenerar()

    # --- estado para la GUI -------------------------------------------------

    def estado(self):
        with self.lock:
            return {'version': self.version, 'archivos': [a.resumen() for a in self.archivos.values()],
                    'opciones': self.opciones, 'lineas': self.vista.get('lineas', []),
                    'operaciones': self.vista.get('operaciones', []),
                    'avisos': self.avisos, 'error': self.error,
                    'n_puntos': len(self.puntos)}

    def nombre_dxf(self):
        libs = [a.base for a in self.libretas(solo_visibles=True)]
        if not libs:
            libs = [a.base for a in self.archivos.values() if a.tipo == 'listado']
        return ('_'.join(libs[:3]) or 'plano') + '.dxf'


def _cambios(cambios):
    return [{'punto': n, 'antes': [_f(x) for x in a], 'despues': [_f(x) for x in d]}
            for n, a, d in (cambios or [])]


def _orden_natural(s):
    return [int(t) if t.isdigit() else t.lower() for t in _re.split(r'(\d+)', str(s))]


def ajuste_linea(puntos, metodo='ortogonal'):
    """
    Recta de regresión en planta por los puntos [{E, N, Z}, ...].
      ortogonal: mínimos cuadrados totales (minimiza la distancia perpendicular)
      n_sobre_e: N = a + b·E (mínimos cuadrados ordinarios)
    Los extremos son las proyecciones de los puntos extremos. La cota es un
    ajuste lineal de Z a lo largo de la recta (si todos tienen cota; si no, 0).
    """
    X = np.array([[p['E'], p['N']] for p in puntos], float)
    if len(X) < 2:
        raise ValueError("Hacen falta al menos dos puntos")
    c = X.mean(axis=0)
    if metodo == 'ortogonal':
        _u, _s, vt = np.linalg.svd(X - c)
        u = vt[0]
    elif metodo == 'n_sobre_e':
        dx = X[:, 0] - c[0]
        if np.allclose(dx, 0):
            raise ValueError("Todos los puntos tienen el mismo E: la recta N(E) no existe")
        b = float((dx @ (X[:, 1] - c[1])) / (dx @ dx))
        u = np.array([1.0, b]) / math.hypot(1.0, b)
    else:
        raise ValueError(f"Método desconocido {metodo!r}")
    if np.linalg.norm(X - c) < 1e-9:
        raise ValueError("Los puntos coinciden: no hay recta")
    nrm = np.array([-u[1], u[0]])
    t = (X - c) @ u
    d = (X - c) @ nrm
    t0, t1 = float(t.min()), float(t.max())
    zs = [p.get('Z') for p in puntos]
    if all(z is not None for z in zs) and t1 - t0 > 1e-9:
        bz, az = np.polyfit(t, np.array(zs, float), 1)
        z0, z1 = az + bz * t0, az + bz * t1
    else:
        z0 = z1 = 0.0
    p0 = [float(c[0] + u[0] * t0), float(c[1] + u[1] * t0), float(z0)]
    p1 = [float(c[0] + u[0] * t1), float(c[1] + u[1] * t1), float(z1)]
    return {'p0': [_f(x) for x in p0], 'p1': [_f(x) for x in p1],
            'largo': _f(t1 - t0, 3), 'azimut': _f(vincular.azimut(p0, p1), 6),
            'azimut_dms': vincular.dms(vincular.azimut(p0, p1)),
            'rms_mm': _f(float(np.sqrt(np.mean(d ** 2))) * 1000, 1),
            'max_mm': _f(float(np.abs(d).max()) * 1000, 1)}


def _z0(p):
    return [p[0], p[1], 0.0 if len(p) < 3 or p[2] is None else p[2]]


def cortar(a, b):
    """
    Corte en planta de las rectas que pasan por los segmentos a y b
    ([[E, N, Z], [E, N, Z]]). Devuelve ((E, N), ta, tb): ta y tb son el
    parámetro del corte sobre cada segmento (0 en el primer extremo, 1 en el
    segundo). ValueError si son paralelas.
    """
    p, q = np.array(a[0][:2], float), np.array(b[0][:2], float)
    u, v = np.array(a[1][:2], float) - p, np.array(b[1][:2], float) - q
    den = u[0] * v[1] - u[1] * v[0]
    nu, nv = np.linalg.norm(u), np.linalg.norm(v)
    if nu < 1e-12 or nv < 1e-12:
        raise ValueError("Una de las rectas tiene largo cero")
    if abs(den) / (nu * nv) < 1e-5:                 # menos de ~2″ entre las dos
        raise ValueError("Las rectas son paralelas: no se cortan")
    w = q - p
    ta = (w[0] * v[1] - w[1] * v[0]) / den
    tb = (w[0] * u[1] - w[1] * u[0]) / den
    E, N = p + ta * u
    return (float(E), float(N)), float(ta), float(tb)


def _z_en(seg, t):
    z0, z1 = seg[0][2] if len(seg[0]) > 2 else None, seg[1][2] if len(seg[1]) > 2 else None
    if z0 is None or z1 is None:
        return None
    return z0 + t * (z1 - z0)


def _llevar_al_corte(ref, seg, c, z):
    """
    Nuevo segmento con un extremo en el corte. Una dirección siempre sale de
    la estación (se mueve la punta); una regresión mueve el extremo más cercano.
    """
    nuevo = [c[0], c[1], z]
    if ref.startswith('dir:'):
        return [list(seg[0]), nuevo]
    d0 = math.hypot(seg[0][0] - c[0], seg[0][1] - c[1])
    d1 = math.hypot(seg[1][0] - c[0], seg[1][1] - c[1])
    return [nuevo, list(seg[1])] if d0 < d1 else [list(seg[0]), nuevo]


def aplicar_operacion(segs, op):
    """
    Aplica una operación sobre {ref: segmento} (lo modifica) y devuelve el
    resultado: corte (E, N), cota en cada recta (cada una con su pendiente)
    y su diferencia. 'extender' mueve sólo a; 'esquina' mueve las dos.
    """
    faltan = [r for r in (op['a'], op['b']) if r not in segs]
    if faltan:
        raise ValueError(f"No está la recta {', '.join(faltan)} (¿se borró o se filtró?)")
    a, b = segs[op['a']], segs[op['b']]
    (E, N), ta, tb = cortar(a, b)
    mueven = [(op['a'], a, ta)] + ([(op['b'], b, tb)] if op['tipo'] == 'esquina' else [])
    for ref, _seg, t in mueven:
        if ref.startswith('dir:') and t < 0:
            raise ValueError("El corte queda detrás de la estación (del lado opuesto a la visual)")
    za, zb = _z_en(a, ta), _z_en(b, tb)
    for ref, seg, t in mueven:
        segs[ref] = _llevar_al_corte(ref, seg, (E, N), _z_en(seg, t))
    zs = [z for z in (za, zb) if z is not None]
    return {'E': _f(E), 'N': _f(N), 'Z_a': _f(za), 'Z_b': _f(zb),
            'dZ_mm': _f((za - zb) * 1000, 1) if None not in (za, zb) else None,
            'punto': [_f(E), _f(N), _f(sum(zs) / len(zs)) if zs else None]}


def extraer_entidades(dwg, bloques):
    """
    Lo que hay en el DXF, aplanado para dibujarlo en el navegador:
      ['p', x, y, capa, archivo]                     punto (o bolita)
      ['l', x1, y1, x2, y2, capa, archivo]           línea
      ['t', x, y, texto, alto, rotación, capa, archivo]
    Sale del DXF ya escrito (bloques insertados en el modelspace), así lo
    que se ve es lo que se descarga.
    """
    out = []

    def agregar(e, arch):
        t = e.dxftype()
        capa = e.dxf.layer.upper()
        if t == 'POINT':
            p = e.dxf.location
            out.append(['p', round(p.x, 4), round(p.y, 4), capa, arch])
        elif t == 'INSERT':
            p = e.dxf.insert
            out.append(['p', round(p.x, 4), round(p.y, 4), capa, arch])
        elif t == 'LINE':
            a, b = e.dxf.start, e.dxf.end
            out.append(['l', round(a.x, 4), round(a.y, 4), round(b.x, 4), round(b.y, 4), capa, arch])
        elif t == 'TEXT':
            p = e.dxf.insert
            out.append(['t', round(p.x, 4), round(p.y, 4), e.dxf.text, e.dxf.height,
                        round(e.dxf.rotation, 6), capa, arch])

    for e in dwg.modelspace():
        if e.dxftype() == 'INSERT' and e.dxf.name in dwg.blocks and e.dxf.name != dibujo.BLOQUEBOLA:
            arch = bloques.get(e.dxf.name)
            for sub in dwg.blocks[e.dxf.name]:
                agregar(sub, arch)
        else:
            agregar(e, None)
    return out
