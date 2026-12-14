"""
Servidor HTTP de la GUI (sólo biblioteca estándar). Una sesión por proceso.

    uv run toposerver [libretas...] [--puerto 8765] [--no-abrir]

API (JSON salvo indicación):
  GET    /                                   la página
  GET    /api/estado                         archivos, opciones, líneas, avisos
  GET    /api/opciones/descripcion           opciones de `dibujar` (del argparse del CLI)
  PUT    /api/opciones                       {dest: valor}
  GET    /api/vista                          entidades del DXF + puntos
  GET    /api/dxf                            el DXF (descarga)
  POST   /api/archivos?nombre=X              cuerpo = bytes del archivo
  DELETE /api/archivos/ID
  POST   /api/archivos/ID/visible            {visible}
  POST   /api/archivos/ID/deshacer
  GET    /api/archivos/ID/xml                {texto, registros}
  PUT    /api/archivos/ID/xml                cuerpo = texto XML
  GET    /api/archivos/ID/jxl                el JobXML editado (descarga)
  GET    /api/archivos/ID/estaciones
  POST   /api/archivos/ID/estaciones/SID/fijar      {E, N, Z, azimut}
  POST   /api/archivos/ID/estaciones/SID/comunes    {fuentes}
  POST   /api/archivos/ID/estaciones/SID/vincular   {puntos, metodo, modo, aplicar, ...}
  POST   /api/transformacion                 {codigo, nombre}
  POST   /api/lineas                         {claves, metodo, capa, nombre}
  DELETE /api/lineas/ID
  POST   /api/operaciones                    {tipo: extender | esquina, a, b, nombre}
  DELETE /api/operaciones/ID
"""

import argparse
import json
import re
import sys
import threading
import traceback
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from os import path
from urllib.parse import parse_qs, quote, unquote, urlparse

from .sesion import Sesion, describir_opciones

ESTATICOS = files('plano_y_direcciones.gui') / 'static'


class Error(Exception):
    def __init__(self, mensaje, status=HTTPStatus.BAD_REQUEST):
        super().__init__(mensaje)
        self.status = status


RUTAS = []


def ruta(metodo, patron):
    def deco(f):
        RUTAS.append((metodo, re.compile('^' + patron + '$'), f))
        return f
    return deco


# --- handlers -----------------------------------------------------------------

@ruta('GET', r'/')
def _index(s, req):
    return ('text/html; charset=utf-8', (ESTATICOS / 'index.html').read_bytes())


@ruta('GET', r'/api/estado')
def _estado(s, req):
    return s.estado()


@ruta('GET', r'/api/opciones/descripcion')
def _desc(s, req):
    return describir_opciones()


@ruta('PUT', r'/api/opciones')
def _opciones(s, req):
    s.set_opciones(req.json())
    return s.estado()


@ruta('GET', r'/api/vista')
def _vista(s, req):
    with s.lock:
        return dict(s.vista, version=s.version)


@ruta('GET', r'/api/dxf')
def _dxf(s, req):
    with s.lock:
        if s.dxf is None:
            raise Error("Todavía no hay DXF", HTTPStatus.NOT_FOUND)
        return ('application/dxf', s.dxf, s.nombre_dxf())


@ruta('POST', r'/api/archivos')
def _subir(s, req):
    nombre = req.query.get('nombre', [''])[0]
    if not nombre:
        raise Error("Falta ?nombre=")
    a = s.agregar_archivo(nombre, req.cuerpo())
    return dict(s.estado(), nuevo=a.id)


@ruta('DELETE', r'/api/archivos/(?P<aid>\w+)')
def _quitar(s, req, aid):
    s.quitar_archivo(aid)
    return s.estado()


@ruta('POST', r'/api/archivos/(?P<aid>\w+)/visible')
def _visible(s, req, aid):
    s.set_visible(aid, req.json().get('visible', True))
    return s.estado()


@ruta('POST', r'/api/archivos/(?P<aid>\w+)/deshacer')
def _deshacer(s, req, aid):
    s.deshacer(aid)
    return s.estado()


@ruta('GET', r'/api/archivos/(?P<aid>\w+)/xml')
def _xml(s, req, aid):
    return s.xml(aid)


@ruta('PUT', r'/api/archivos/(?P<aid>\w+)/xml')
def _set_xml(s, req, aid):
    s.set_xml(aid, req.cuerpo().decode('utf-8'))
    return s.estado()


@ruta('GET', r'/api/archivos/(?P<aid>\w+)/jxl')
def _jxl(s, req, aid):
    a = s.archivo(aid, 'libreta')
    sufijo = '_editado' if a.editado else ''
    return ('application/xml', a.xml_bytes(), f"{a.base}{sufijo}.jxl")


@ruta('GET', r'/api/archivos/(?P<aid>\w+)/estaciones')
def _estaciones(s, req, aid):
    return s.estaciones(aid)


@ruta('POST', r'/api/archivos/(?P<aid>\w+)/estaciones/(?P<sid>[^/]+)/fijar')
def _fijar(s, req, aid, sid):
    d = req.json()
    num = lambda k: None if d.get(k) in (None, '') else float(d[k])   # noqa: E731
    if num('E') is None or num('N') is None:
        raise Error("Faltan E y N")
    r = s.fijar_estacion(aid, sid, num('E'), num('N'), num('Z'), num('azimut'))
    return dict(r, estado=s.estado())


@ruta('POST', r'/api/archivos/(?P<aid>\w+)/estaciones/(?P<sid>[^/]+)/comunes')
def _comunes(s, req, aid, sid):
    return s.comunes(aid, sid, req.json().get('fuentes'))


@ruta('POST', r'/api/archivos/(?P<aid>\w+)/estaciones/(?P<sid>[^/]+)/vincular')
def _vincular(s, req, aid, sid):
    d = req.json()
    permitidos = {'puntos', 'metodo', 'modo', 'aplicar', 'fuentes', 'usar_direcciones',
                  'usar_distancias', 'sigma_dir', 'sigma_dist_mm'}
    r = s.vincular(aid, sid, **{k: v for k, v in d.items() if k in permitidos})
    return dict(r, estado=s.estado())


@ruta('POST', r'/api/transformacion')
def _transf(s, req):
    d = req.json()
    if not (d.get('codigo') or '').strip():
        raise Error("Falta el código")
    a = s.agregar_transformacion(d['codigo'], d.get('nombre') or 'transformacion.py')
    return dict(s.estado(), nuevo=a.id)


@ruta('POST', r'/api/lineas')
def _linea(s, req):
    d = req.json()
    s.agregar_linea(d.get('claves') or [], d.get('metodo') or 'ortogonal',
                    d.get('capa') or 'REGRESION', d.get('nombre'))
    return s.estado()


@ruta('POST', r'/api/operaciones')
def _operacion(s, req):
    d = req.json()
    info = s.agregar_operacion(d.get('tipo'), d.get('a'), d.get('b'), d.get('nombre'))
    return dict(s.estado(), nueva=info)


@ruta('DELETE', r'/api/operaciones/(?P<oid>\w+)')
def _quitar_operacion(s, req, oid):
    s.quitar_operacion(oid)
    return s.estado()


@ruta('DELETE', r'/api/lineas/(?P<lid>\w+)')
def _quitar_linea(s, req, lid):
    s.quitar_linea(lid)
    return s.estado()


# --- servidor -----------------------------------------------------------------

class _Pedido:
    def __init__(self, h):
        self.h = h
        u = urlparse(h.path)
        self.path = unquote(u.path)
        self.query = parse_qs(u.query)
        self._cuerpo = None

    def cuerpo(self):
        if self._cuerpo is None:
            n = int(self.h.headers.get('Content-Length') or 0)
            self._cuerpo = self.h.rfile.read(n) if n else b''
        return self._cuerpo

    def json(self):
        b = self.cuerpo()
        return json.loads(b) if b else {}


def hacer_handler(sesion):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'toposerver'

        def log_message(self, fmt, *args):     # silencioso salvo errores
            pass

        def _responder(self, status, tipo, cuerpo, descarga=None):
            self.send_response(status)
            self.send_header('Content-Type', tipo)
            self.send_header('Content-Length', str(len(cuerpo)))
            self.send_header('Cache-Control', 'no-store')
            if descarga:
                self.send_header('Content-Disposition',
                                 f"attachment; filename*=UTF-8''{quote(descarga)}")
            self.end_headers()
            self.wfile.write(cuerpo)

        def _json(self, status, obj):
            self._responder(status, 'application/json; charset=utf-8',
                            json.dumps(obj, ensure_ascii=False, default=str).encode('utf-8'))

        def _despachar(self, metodo):
            req = _Pedido(self)
            for m, rx, f in RUTAS:
                if m != metodo:
                    continue
                mt = rx.match(req.path)
                if mt:
                    break
            else:
                return self._json(HTTPStatus.NOT_FOUND, {'error': f'No existe {metodo} {req.path}'})
            try:
                r = f(sesion, req, **mt.groupdict())
            except Error as e:
                return self._json(e.status, {'error': str(e)})
            except KeyError as e:
                return self._json(HTTPStatus.NOT_FOUND, {'error': str(e.args[0] if e.args else e)})
            except (ValueError, SyntaxError) as e:
                return self._json(HTTPStatus.BAD_REQUEST, {'error': str(e)})
            except Exception as e:                       # noqa: BLE001
                traceback.print_exc()
                return self._json(HTTPStatus.INTERNAL_SERVER_ERROR,
                                  {'error': f'{type(e).__name__}: {e}'})
            if isinstance(r, tuple):
                return self._responder(HTTPStatus.OK, *r)
            return self._json(HTTPStatus.OK, r)

        def do_GET(self):
            self._despachar('GET')

        def do_POST(self):
            self._despachar('POST')

        def do_PUT(self):
            self._despachar('PUT')

        def do_DELETE(self):
            self._despachar('DELETE')

    return Handler


def crear_servidor(host='127.0.0.1', puerto=8765, sesion=None):
    sesion = sesion or Sesion()
    srv = ThreadingHTTPServer((host, puerto), hacer_handler(sesion))
    srv.sesion = sesion
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='toposerver',
        description='Interfaz web de plano-y-direcciones: subir libretas (.jxl / .rw5) y '
                    'listados, ver el DXF, editar estaciones, vincular, líneas de regresión.')
    ap.add_argument('archivos', nargs='*', help='libretas, listados o transformaciones .py para '
                                               'cargar al arrancar')
    ap.add_argument('--puerto', type=int, default=8765, help='puerto (default 8765; 0 = uno libre)')
    ap.add_argument('--host', default='127.0.0.1',
                    help='interfaz (default 127.0.0.1: sólo esta máquina)')
    ap.add_argument('--no-abrir', action='store_true', help='no abrir el navegador')
    a = ap.parse_args(argv)

    sesion = Sesion()
    for r in a.archivos:
        with open(r, 'rb') as f:
            sesion.agregar_archivo(path.basename(r), f.read())
        if sesion.error:
            print(f"Aviso: {sesion.error}", file=sys.stderr)

    try:
        srv = crear_servidor(a.host, a.puerto, sesion)
    except OSError as e:
        raise SystemExit(f"No se pudo abrir el puerto {a.puerto}: {e} (probá --puerto 0)")
    url = f"http://{a.host if a.host not in ('0.0.0.0', '::') else '127.0.0.1'}:{srv.server_address[1]}/"
    print(f"toposerver en {url}  (Ctrl+C para salir)")
    if not a.no_abrir:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nchau")
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
