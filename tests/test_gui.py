"""Tests de la GUI (toposerver): sesión, vinculación, regresión y la API HTTP."""

import csv
import io
import json
import math
import threading
import urllib.request
import warnings
from pathlib import Path

import ezdxf
import pytest

from plano_y_direcciones import computo, dibujo, vincular
from plano_y_direcciones.cli import main as cli_main
from plano_y_direcciones.gui.sesion import (Sesion, ajuste_linea, calcular_con_detalle,
                                            describir_opciones, opciones_default)
from plano_y_direcciones.gui.servidor import crear_servidor
from plano_y_direcciones.lectores import cargar_libreta

DATOS = Path(__file__).parent / "datos"
JXL = DATOS / "tres_estaciones.jxl"
RW5 = DATOS / "tres_estaciones.rw5"


def _verdad():
    with open(DATOS / "tres_estaciones_verdad.csv") as f:
        return {r["Punto"]: (float(r["Este"]), float(r["Norte"]), float(r["Cota"]))
                for r in csv.DictReader(f)}


def _sesion(*rutas):
    s = Sesion()
    for r in rutas:
        s.agregar_archivo(r.name, r.read_bytes())
    assert s.error is None, s.error
    return s


def _sid(s, aid, nombre):
    return next(e["station_id"] for e in s.estaciones(aid) if e["nombre"] == nombre)


def _tipos(doc):
    out = {}
    for ins in doc.modelspace().query("INSERT"):
        for e in doc.blocks[ins.dxf.name]:
            out[e.dxftype()] = out.get(e.dxftype(), 0) + 1
    return out


def test_opciones_son_las_del_cli():
    dests = {o["dest"] for g in describir_opciones() for o in g["opciones"]}
    assert {"bolas", "csv", "fijar", "fijar_csv", "equivalencia", "codigos", "excluir_codigos",
            "sin_direcciones", "transformacion", "inversa", "transformar_csv", "alto_texto",
            "alto_texto_dir", "decimales", "orden", "col", "sep", "agrupar", "capa",
            "forzar_capa"} <= dests
    assert not dests & {"entrada", "salida", "help"}
    assert set(opciones_default()) >= dests


def test_calculo_con_detalle_igual_a_computo():
    fb, re = cargar_libreta(str(JXL))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        a, ea = computo.calcular_libreta(fb, re)
        b, eb, detalle = calcular_con_detalle(fb, re)
    assert a == b and ea == eb
    assert set(detalle) == {s for s, _r, _x in a}


def test_dxf_igual_al_del_cli(tmp_path):
    salida = tmp_path / "cli.dxf"
    cli_main(["dibujar", str(JXL), "-o", str(salida)])
    s = _sesion(JXL)
    gui = ezdxf.read(io.StringIO(s.dxf.decode("utf-8")))
    assert _tipos(gui) == _tipos(ezdxf.readfile(salida))
    assert len(s.puntos) > 20


def test_opciones_y_config_restaurado():
    s = _sesion(JXL)
    antes = dict(dibujo.CONFIG)
    n_dir = sum(1 for e in s.vista["entidades"] if e[0] == "l")
    s.set_opciones({"sin_direcciones": True, "alto_texto": "0.2"})
    assert s.error is None
    assert sum(1 for e in s.vista["entidades"] if e[0] == "l") < n_dir
    assert {e[4] for e in s.vista["entidades"] if e[0] == "t" and "TEXTOS" in e[6]
            and not e[6].startswith("REL_DIR")} == {0.2}
    assert dibujo.CONFIG == antes


def test_vincular_por_helmert_y_deshacer():
    s = _sesion(JXL)
    aid = next(iter(s.archivos))
    sid = _sid(s, aid, "300")
    comunes = [c["punto"] for c in s.comunes(aid, sid)]
    assert comunes == ["C1", "C2", "C3", "C4"]
    prueba = s.vincular(aid, sid, comunes, aplicar=False)
    assert not s.archivos[aid].editado                    # calcular no toca el XML
    r = s.vincular(aid, sid, comunes, aplicar=True)
    v = _verdad()["E3"]
    assert math.hypot(r["E"] - v[0], r["N"] - v[1]) < 0.01
    assert (r["E"], r["N"]) == (prueba["E"], prueba["N"])
    e300 = next(e for e in s.estaciones(aid) if e["nombre"] == "300")
    assert abs(e300["coord_estacion"][0] - v[0]) < 0.01
    # todo lo medido desde 300 cae en su lugar
    for c in s.comunes(aid, sid):
        assert c["dif_planta"] < 0.01
    s.deshacer(aid)
    assert next(e for e in s.estaciones(aid) if e["nombre"] == "300")["coord_estacion"][0] == 1000


def test_reseccion_desde_otro_archivo():
    # el RW5 se vincula contra el JXL (otro archivo) con la resección de la maqueta
    s = _sesion(JXL, RW5)
    jxl, rw5 = list(s.archivos)
    sid = _sid(s, rw5, "300")
    # el JXL también tiene a 300 sin vincular: la referencia mezcla dos marcos y se nota
    assert max(c["dispersion"] for c in s.comunes(rw5, sid, fuentes=["archivos"])) > 1000
    r = s.vincular(jxl, _sid(s, jxl, "300"), ["C1", "C2", "C3", "C4"], aplicar=False)
    assert any("dispersión" in x for x in r["avisos"])           # se avisa al mezclar marcos
    s.vincular(jxl, _sid(s, jxl, "300"), ["C1", "C2", "C3", "C4"], aplicar=True,
               fuentes=["estaciones"])
    comunes = s.comunes(rw5, sid, fuentes=["archivos"])
    assert max(c["dispersion"] for c in comunes) < 0.02
    assert {c["punto"] for c in comunes} >= {"C1", "C2", "C3", "C4"}
    r = s.vincular(rw5, sid, [c["punto"] for c in comunes], metodo="reseccion", aplicar=True,
                   fuentes=["archivos"])
    v = _verdad()["E3"]
    assert math.hypot(r["E"] - v[0], r["N"] - v[1]) < 0.02
    assert s.archivos[rw5].editado


def test_fijar_estacion_en_el_xml():
    s = _sesion(JXL)
    aid = next(iter(s.archivos))
    sid = _sid(s, aid, "300")
    r = s.fijar_estacion(aid, sid, 5165.0, 9990.0, 19.6, None)      # mantiene el azimut
    assert [c["punto"] for c in r["cambios"]] == ["300", "301"]
    e = next(e for e in s.estaciones(aid) if e["nombre"] == "300")
    assert e["coord_estacion"][:2] == [5165.0, 9990.0] and abs(e["azimut"]) < 1e-6
    with pytest.raises(ValueError):            # E2 no es un punto cargado
        s.fijar_estacion(aid, _sid(s, aid, "E2"), 1, 2, 3, None)


def test_linea_de_regresion():
    pts = [{"E": 10 + i, "N": 20 + 2 * i, "Z": 5 + 0.1 * i} for i in range(5)]
    r = ajuste_linea(pts)
    assert r["rms_mm"] == 0 and abs(r["largo"] - math.hypot(4, 8)) < 1e-3
    assert r["p0"][2] == pytest.approx(5.0) and r["p1"][2] == pytest.approx(5.4)
    with pytest.raises(ValueError):
        ajuste_linea(pts[:1])

    s = _sesion(JXL)
    claves = [k for k, p in s.puntos.items() if p["nombre"] in ("C1", "C2")][:2]
    s.agregar_linea(claves, capa="BORDE_AJUSTADO")
    doc = ezdxf.read(io.StringIO(s.dxf.decode("utf-8")))
    assert len(doc.modelspace().query('LINE[layer=="BORDE_AJUSTADO"]')) == 1
    assert s.vista["lineas"][0]["n"] == 2


def test_xml_editable_y_registros():
    s = _sesion(JXL)
    aid = next(iter(s.archivos))
    x = s.xml(aid)
    assert any(r[2] == "PointRecord" for r in x["registros"])
    s.set_xml(aid, x["texto"].replace("<Name>REF</Name>", "<Name>REF2</Name>", 1))
    assert s.archivos[aid].editado
    with pytest.raises(Exception):
        s.set_xml(aid, "<no/>")


def test_api_http():
    srv = crear_servidor(puerto=0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"

    def pedir(metodo, ruta, cuerpo=None, crudo=False):
        datos = cuerpo if crudo else (None if cuerpo is None else json.dumps(cuerpo).encode())
        req = urllib.request.Request(base + ruta, data=datos, method=metodo)
        with urllib.request.urlopen(req) as r:
            b = r.read()
            return json.loads(b) if "json" in r.headers["Content-Type"] else b

    try:
        assert b"toposerver" in pedir("GET", "/")
        e = pedir("POST", "/api/archivos?nombre=tres_estaciones.jxl", JXL.read_bytes(), crudo=True)
        aid = e["nuevo"]
        assert pedir("GET", "/api/vista")["puntos"]
        est = pedir("GET", f"/api/archivos/{aid}/estaciones")
        sid = next(x["station_id"] for x in est if x["nombre"] == "300")
        r = pedir("POST", f"/api/archivos/{aid}/estaciones/{sid}/vincular",
                  {"puntos": ["C1", "C2", "C3", "C4"], "aplicar": True})
        assert r["aplicado"] and r["estado"]["archivos"][0]["editado"]
        assert pedir("GET", "/api/dxf").startswith(b"  0\r\nSECTION") or b"SECTION" in pedir("GET", "/api/dxf")[:50]
        assert b"<FieldBook>" in pedir("GET", f"/api/archivos/{aid}/jxl")
        with pytest.raises(urllib.error.HTTPError) as err:
            pedir("POST", "/api/archivos?nombre=x.doc", b"hola", crudo=True)
        assert err.value.code == 400
    finally:
        srv.shutdown()
        srv.server_close()
