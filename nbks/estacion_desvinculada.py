import marimo

__generated_with = "0.24.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import copy
    import csv
    import math
    import tempfile
    import warnings
    from pathlib import Path

    import numpy as np
    from lxml import etree

    from plano_y_direcciones import computo, dibujo, helmert
    from plano_y_direcciones import parse as pa
    from plano_y_direcciones.lectores import cargar_arbol, libreta_de_arbol

    return (
        Path,
        cargar_arbol,
        computo,
        copy,
        csv,
        dibujo,
        etree,
        helmert,
        libreta_de_arbol,
        math,
        mo,
        np,
        pa,
        tempfile,
        warnings,
    )


@app.cell
def _(mo):
    mo.md(r"""
    # Estación desvinculada: vincularla con puntos comunes y corregir el JXL

    **El caso.** Se midió con tres estaciones:

    - **E1** tiene coordenadas cargadas y se orienta a **REF**.
    - **E2** se midió desde E1 y se orienta a E1 (poligonal).
    - **E3** quedó **desvinculada**: en campo no se sabía dónde estaba, así que
      se cargaron coordenadas supuestas `300 = (1000, 1000, 100)` y una
      orientación supuesta `301` al "norte" de 300, con el círculo en 0.

    Desde E3 se midieron con prisma cuatro puntos que también se midieron desde
    E1 o E2 (**C1…C4**). Además cada estación tiene detalle con láser, y hay
    **direcciones sin distancia** a una antena (**A1**, desde las tres
    estaciones) y a una torre (**T1**, desde E1 y E3).

    **Lo que hace este notebook:**

    1. Recalcula la libreta tal cual: E3 y todo lo suyo queda en otro lugar.
    2. Con los puntos comunes ajusta un **Helmert** del marco de E3 al marco de obra.
    3. Con ese Helmert calcula dónde estaba E3 y hacia dónde apuntaba su
       círculo, y **reescribe en el JXL** los puntos cargados 300 y 301.
    4. Recalcula la libreta corregida: todo cae en su lugar sin ninguna
       transformación posterior, y las direcciones de las tres estaciones se
       cortan en A1 y T1.
    5. Compara contra la verdad del ejemplo y exporta JXL y DXF.
    6. **Maqueta** de lo que vendría: en vez de Helmert, una resección por
       ajuste planimétrico con pesos para direcciones y distancias.

    Los datos son sintéticos y se generan con `tests/datos/generar_tres_estaciones.py`
    (ruido de 3″ en ángulos, 5″ en cenitales y 2 mm + 2 ppm en distancias).
    `tres_estaciones_verdad.csv` tiene las coordenadas verdaderas, que sólo
    se usan para comprobar.
    """)
    return


@app.cell
def _(Path, mo):
    DATOS = Path(mo.notebook_dir()).parent / "tests" / "datos"
    formato = mo.ui.radio(
        {"JobXML (.jxl)": "tres_estaciones.jxl", "RW5 (.rw5)": "tres_estaciones.rw5"},
        value="JobXML (.jxl)", inline=True, label="Libreta de entrada",
    )
    formato
    return DATOS, formato


@app.cell
def _(DATOS, cargar_arbol, csv, formato, libreta_de_arbol):
    ruta_libreta = DATOS / formato.value
    arbol_original = cargar_arbol(str(ruta_libreta))     # el RW5 se traduce a JobXML en memoria
    fb, re = libreta_de_arbol(arbol_original)

    with open(DATOS / "tres_estaciones_verdad.csv") as _f:
        verdad = {r["Punto"]: (float(r["Este"]), float(r["Norte"]), float(r["Cota"]))
                  for r in csv.DictReader(_f)}
    return arbol_original, fb, re, ruta_libreta, verdad


@app.cell
def _(copy, math, np, pa, warnings):
    # ------------------------------------------------------------------
    # Funciones de este ejemplo: candidatas a pasar a la librería
    # (p.ej. un módulo `vincular.py`). Ver el final del notebook.
    # ------------------------------------------------------------------

    def azimut(de, a):
        """Azimut en grados (0 al norte, horario) de `de` hacia `a`."""
        return math.degrees(math.atan2(a[0] - de[0], a[1] - de[1])) % 360

    def dms(g):
        g %= 360
        s = round(g * 3600, 1)
        gg, s = divmod(s, 3600)
        m, s = divmod(s, 60)
        return f"{int(gg)}°{int(m):02d}′{s:04.1f}″"

    def promedio(cs):
        cs = np.array(cs, dtype=float)
        return tuple(cs.mean(axis=0))

    def coords_por_estacion(estaciones):
        """
        {nombre_estacion: {punto: (E, N, Z)}} con lo medido con distancia desde
        cada estación (sin las visuales de control a la orientación),
        promediando si un punto se midió más de una vez desde la misma estación.
        """
        out = {}
        for _sid, reg_est, regs in estaciones:
            acum = {}
            for r in regs:
                c = r.get("coordenada")
                if (r.get("tipo") == "DirectReading" and r.get("clasificacion") != "BackSight"
                        and c is not None and None not in c):
                    acum.setdefault(r["nombre"], []).append(c)
            out[reg_est["nombre"]] = {n: promedio(cs) for n, cs in acum.items()}
        return out

    def comunes_con_el_resto(por_estacion, estacion):
        """
        Puntos que `estacion` midió y que también midió alguna otra.
        Devuelve (propios, resto, nombres): coordenadas en el marco de la
        estación, coordenadas del resto (promedio) y los nombres comunes.
        """
        propios = por_estacion[estacion]
        acum = {}
        for e, pts in por_estacion.items():
            if e == estacion:
                continue
            for n, c in pts.items():
                acum.setdefault(n, []).append(c)
        resto = {n: promedio(cs) for n, cs in acum.items()}
        return propios, resto, sorted(set(propios) & set(resto))

    def registros_de_estacion(fb, station_id):
        """(StationRecord, punto cargado de la estación, punto cargado de la orientación)."""
        st = fb.xpath(f'StationRecord[@ID="{station_id}"]')[0]
        bb = fb.xpath(f'BackBearingRecord[StationRecordID="{station_id}"]')[0]
        nombre_est, nombre_or = st.findtext("StationName"), bb.findtext("BackSight")
        pe = fb.xpath(f'PointRecord[Name="{nombre_est}" and Grid]')
        po = fb.xpath(f'PointRecord[Name="{nombre_or}" and Grid]')
        return st, (pe[0] if pe else None), (po[0] if po else None)

    def leer_grid(pr):
        g = pr.find("Grid")
        return tuple(float(g.findtext(k)) for k in ("East", "North", "Elevation"))

    def escribir_grid(pr, e, n, z):
        g = pr.find("Grid")
        g.find("East").text = f"{e:.4f}"
        g.find("North").text = f"{n:.4f}"
        g.find("Elevation").text = f"{z:.4f}"

    def fijar_estacion(fb, station_id, E, N, Z, azimut_orientacion):
        """
        Reescribe en el FieldBook los puntos CARGADOS de una estación: su
        posición y su punto de orientación, de modo que el azimut
        estación → orientación sea `azimut_orientacion`. Se conservan la
        distancia y el desnivel entre los dos puntos.

        Es la única función que toca el XML: cualquier método que calcule
        (E, N, Z, azimut) para la estación (Helmert, resección...) termina acá.
        Devuelve la lista de cambios.
        """
        st, pe, po = registros_de_estacion(fb, station_id)
        if pe is None or po is None:
            raise ValueError("La estación o su orientación no son puntos cargados (con Grid)")
        nombres = {pe.findtext("Name"), po.findtext("Name")}
        otras = [s.findtext("StationName") for s in fb.xpath("StationRecord")
                 if s.get("ID") != station_id and s.findtext("StationName") in nombres]
        otras += [b.findtext("BackSight") for b in fb.xpath("BackBearingRecord")
                  if b.findtext("StationRecordID") != station_id and b.findtext("BackSight") in nombres]
        if otras:
            warnings.warn(f"{sorted(set(otras))} también los usan otras estaciones: se mueven para todas")

        e0, n0, z0 = leer_grid(pe)
        eo, no, zo = leer_grid(po)
        d = math.hypot(eo - e0, no - n0) or 100.0
        a = math.radians(azimut_orientacion)
        nuevo_or = (E + d * math.sin(a), N + d * math.cos(a), Z + (zo - z0))

        cambios = [(pe.findtext("Name"), (e0, n0, z0), (E, N, Z)),
                   (po.findtext("Name"), (eo, no, zo), nuevo_or)]
        escribir_grid(pe, E, N, Z)
        escribir_grid(po, *nuevo_or)
        return cambios

    def vincular_por_helmert(fb, station_id, f):
        """
        Lleva la estación al marco de destino de la transformación f(e, n, z):
        transforma su posición y su punto de orientación y los escribe con
        fijar_estacion. Devuelve (E, N, Z, azimut, cambios).
        """
        _, pe, po = registros_de_estacion(fb, station_id)
        E, N, Z = f(*leer_grid(pe))
        eo, no, _ = f(*leer_grid(po))
        az = azimut((E, N), (eo, no))
        return E, N, Z, az, fijar_estacion(fb, station_id, E, N, Z, az)

    def copia_arbol(arbol):
        return copy.deepcopy(arbol)

    def interseccion(rayos):
        """Punto (E, N) más cercano a varias rectas en planta [(origen, dirección)]."""
        A = np.zeros((2, 2))
        b = np.zeros(2)
        for p, u in rayos:
            u = np.asarray(u[:2], float)
            u /= np.linalg.norm(u)
            M = np.eye(2) - np.outer(u, u)
            A += M
            b += M @ np.asarray(p[:2], float)
        return np.linalg.solve(A, b)

    def rayos_por_nombre(estaciones):
        """{nombre: [(salida, dirección, estación), ...]} de las visuales AngleOnly."""
        out = {}
        for _sid, reg_est, regs in estaciones:
            for r in regs:
                if r.get("tipo") == "AngleOnly" and "salida" in r:
                    s, l = np.array(r["salida"], float), np.array(r["llegada"], float)
                    out.setdefault(r["nombre"], []).append((s, l - s, reg_est["nombre"]))
        return out

    return (
        azimut,
        comunes_con_el_resto,
        coords_por_estacion,
        copia_arbol,
        dms,
        fijar_estacion,
        interseccion,
        leer_grid,
        rayos_por_nombre,
        registros_de_estacion,
        vincular_por_helmert,
    )


@app.cell
def _(np):
    def plano_svg(capas, ancho=640, alto=420, margen=36, largo_rayo=None, titulo=""):
        """
        Dibujo en planta. capas: lista de dicts con
          puntos: {nombre: (E, N)}, color, rotular (bool), marca ('o' | 'x' | 'tri')
          rayos:  [(origen, dirección)] (opcional)
        """
        todos = [c for capa in capas for c in capa.get("puntos", {}).values()]
        if not todos:
            return ""
        es_ = [p[0] for p in todos]
        ns_ = [p[1] for p in todos]
        e0, e1, n0, n1 = min(es_), max(es_), min(ns_), max(ns_)
        rango = max(e1 - e0, n1 - n0, 1.0) * 1.08
        ec, nc = (e0 + e1) / 2, (n0 + n1) / 2
        k = min(ancho, alto) / rango * 0.9 if rango else 1

        def xy(e, n):
            return ancho / 2 + (e - ec) * k, alto / 2 - (n - nc) * k

        partes = []
        for capa in capas:
            col = capa.get("color", "currentColor")
            for p, u in capa.get("rayos", []):
                u = np.asarray(u[:2], float)
                u = u / np.linalg.norm(u)
                L = largo_rayo or rango * 2
                x0, y0 = xy(p[0], p[1])
                x1, y1 = xy(p[0] + u[0] * L, p[1] + u[1] * L)
                partes.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                              f'stroke="{col}" stroke-width="1" stroke-dasharray="5 3" opacity="0.8"/>')
            for nom, (e, n, *_r) in capa.get("puntos", {}).items():
                x, y = xy(e, n)
                m = capa.get("marca", "o")
                if m == "x":
                    partes.append(f'<path d="M{x-5:.1f},{y-5:.1f}L{x+5:.1f},{y+5:.1f}M{x-5:.1f},{y+5:.1f}'
                                  f'L{x+5:.1f},{y-5:.1f}" stroke="{col}" stroke-width="1.5"/>')
                elif m == "tri":
                    partes.append(f'<path d="M{x:.1f},{y-7:.1f}L{x+6:.1f},{y+4:.1f}L{x-6:.1f},{y+4:.1f}Z" '
                                  f'fill="{col}"/>')
                else:
                    partes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="{col}"/>')
                if capa.get("rotular", True):
                    partes.append(f'<text x="{x+6:.1f}" y="{y-6:.1f}" font-size="11" '
                                  f'fill="currentColor">{nom}</text>')
        # escala gráfica
        paso = 10 ** int(np.floor(np.log10(rango / 4)))
        paso *= 5 if rango / paso > 20 else (2 if rango / paso > 8 else 1)
        partes.append(f'<line x1="{margen}" y1="{alto-14}" x2="{margen + paso * k:.1f}" y2="{alto-14}" '
                      f'stroke="currentColor" stroke-width="2"/>'
                      f'<text x="{margen}" y="{alto-20}" font-size="11" fill="currentColor">{paso:g} m</text>')
        partes.append(f'<text x="8" y="16" font-size="12" font-weight="bold" fill="currentColor">{titulo}</text>')
        return (f'<svg viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" '
                f'style="max-width:100%;border:1px solid #8884;border-radius:4px">{"".join(partes)}</svg>')

    COLORES = {"E1": "#2e86ab", "E2": "#3b9c5a", "E3": "#d1495b", "300": "#d1495b"}
    return COLORES, plano_svg


@app.cell
def _(mo):
    mo.md(r"""
    ## 1. La libreta tal cual

    Se recalcula con `computo.calcular_libreta`. E1 y E2 están bien. E3 está
    en su marco supuesto: todo lo que midió aparece a kilómetros, girado, y
    con la cota corrida unos 80 m.
    """)
    return


@app.cell
def _(computo, fb, re, warnings):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        estaciones_antes, _ = computo.calcular_libreta(fb, re)
    return (estaciones_antes,)


@app.cell
def _(computo, coords_por_estacion, estaciones_antes, fb, math, mo, verdad):
    por_estacion_antes = coords_por_estacion(estaciones_antes)
    _filas = []
    for _est, _pts in por_estacion_antes.items():
        for _n, _c in _pts.items():
            _v = verdad.get(_n)
            _filas.append({
                "estación": _est, "punto": _n,
                "E": round(_c[0], 3), "N": round(_c[1], 3), "Z": round(_c[2], 3),
                "error planta [m]": None if _v is None else round(math.hypot(_c[0] - _v[0], _c[1] - _v[1]), 3),
            })
    mo.vstack([
        mo.ui.table(computo.estaciones_y_orientaciones(fb), selection=None, label="Estaciones"),
        mo.ui.table(_filas, selection=None, page_size=12,
                    label="Puntos medidos con distancia, por estación (error contra la verdad)"),
    ])
    return (por_estacion_antes,)


@app.cell
def _(COLORES, estaciones_antes, mo, plano_svg, por_estacion_antes, rayos_por_nombre):
    _rayos = rayos_por_nombre(estaciones_antes)

    def _capas(estaciones_incluidas):
        capas = []
        for est in estaciones_incluidas:
            capas.append({"puntos": {n: c[:2] for n, c in por_estacion_antes[est].items()},
                          "color": COLORES.get(est, "gray"),
                          "rayos": [(p, u) for rs in _rayos.values() for p, u, e in rs if e == est]})
        return capas

    _coords_est = {r["nombre"]: r["coordenada"] for _s, r, _rr in estaciones_antes}
    _obra = _capas(["E1", "E2"]) + [{"puntos": {k: _coords_est[k][:2] for k in ("E1", "E2")},
                                     "marca": "tri", "color": "#555"}]
    _e3 = _capas(["300"]) + [{"puntos": {"300": _coords_est["300"][:2]}, "marca": "tri", "color": "#555"}]
    mo.vstack([
        mo.md("Antes de vincular. Las líneas punteadas son las direcciones sin distancia; "
              "en el marco de obra se cortan en A1 y T1, y las de E3 no tienen con qué cortarse."),
        mo.hstack([
            mo.Html(plano_svg(_obra, ancho=420, alto=360, largo_rayo=220, titulo="Marco de obra (E1, E2)")),
            mo.Html(plano_svg(_e3, ancho=420, alto=360, largo_rayo=120, titulo="Marco supuesto de E3")),
        ], widths="equal"),
    ])
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 2. Puntos comunes y Helmert

    Los puntos que E3 midió y que también midió otra estación dan pares
    *(coordenada en el marco de E3 → coordenada en el marco de obra)*. Como es el
    mismo instrumento, la transformación natural es **2D rígida** (giro y
    traslación, escala 1) más un ΔZ. Se puede probar con escala libre o 3D
    para ver cómo cambian los residuos.
    """)
    return


@app.cell
def _(helmert, mo):
    modo = mo.ui.dropdown(
        {"2D rígida (giro, escala 1)": "2D-rigida", "2D (giro + escala)": "2D",
         "3D rígida": "3D-rigida"},
        value="2D rígida (giro, escala 1)", label="Transformación",
    )
    mo.hstack([modo, mo.md(f"<small>modos de `helmert.ajustar`: {', '.join(helmert.MODOS)}</small>")],
              justify="start")
    return (modo,)


@app.cell
def _(comunes_con_el_resto, fb, mo, por_estacion_antes):
    # La estación a vincular: la tercera (la que se orienta a 301)
    estacion_desvinculada = [r for r in fb.xpath("StationRecord")
                             if r.findtext("StationName") == "300"][0].get("ID")
    nombre_desvinculada = "300"
    propios_e3, resto_e3, nombres_comunes = comunes_con_el_resto(por_estacion_antes, nombre_desvinculada)

    tabla_comunes = mo.ui.table(
        [{"punto": n,
          "E (E3)": round(propios_e3[n][0], 3), "N (E3)": round(propios_e3[n][1], 3),
          "E (obra)": round(resto_e3[n][0], 3), "N (obra)": round(resto_e3[n][1], 3)}
         for n in nombres_comunes],
        selection="multi", initial_selection=list(range(len(nombres_comunes))),
        label="Puntos comunes (los marcados entran al ajuste)",
    )
    tabla_comunes
    return (
        estacion_desvinculada,
        nombre_desvinculada,
        propios_e3,
        resto_e3,
        tabla_comunes,
    )


@app.cell
def _(helmert, mo, modo, propios_e3, resto_e3, tabla_comunes):
    pares_e3 = [(f["punto"], f["punto"]) for f in tabla_comunes.value]
    mo.stop(len(pares_e3) < helmert.MINIMO_PUNTOS[modo.value],
            mo.callout(mo.md(f"Hacen falta al menos {helmert.MINIMO_PUNTOS[modo.value]} puntos."),
                       kind="warn"))
    ajuste_e3 = helmert.ajustar(propios_e3, resto_e3, pares_e3, modo=modo.value,
                                etiqueta_origen="marco E3", etiqueta_destino="marco obra")
    _res = helmert.residuos(ajuste_e3.funcion, propios_e3, resto_e3, pares_e3)
    mo.vstack([
        mo.md(f"```\n{ajuste_e3.resumen()}\n```"),
        mo.ui.table([{"punto": r["origen"], "dE [mm]": round(r["dE"] * 1000, 1),
                      "dN [mm]": round(r["dN"] * 1000, 1),
                      "dZ [mm]": None if r["dZ"] is None else round(r["dZ"] * 1000, 1)}
                     for r in _res], selection=None, label="Residuos (obra − f(E3))"),
    ])
    return (ajuste_e3,)


@app.cell
def _(mo):
    mo.md(r"""
    ## 3. Corregir el JXL

    El marco de E3 lo definen sólo dos puntos cargados: **300** (la estación)
    y **301** (su orientación). Si se reescriben en el `FieldBook`, el recálculo
    pone todo lo de E3 en su lugar, porque las lecturas no cambian: cambia
    desde dónde y hacia dónde se miden.

    - Posición nueva de E3 = Helmert(300).
    - Azimut nuevo de la orientación = azimut de Helmert(300) → Helmert(301).
      Como el círculo estaba en 0 hacia 301, ése es el azimut real del cero del
      círculo.
    - `fijar_estacion` mueve 301 conservando su distancia y desnivel a 300.

    Se trabaja sobre una **copia** del árbol XML. Las `Reductions` del JXL
    siguen con lo que calculó la colectora, pero no importa: para estaciones y
    orientaciones, un punto cargado (*ingresado*) tiene prioridad sobre
    *calculado* (ver `parse.PRIORIDAD`).
    """)
    return


@app.cell
def _(
    ajuste_e3,
    arbol_original,
    copia_arbol,
    dms,
    estacion_desvinculada,
    libreta_de_arbol,
    mo,
    vincular_por_helmert,
):
    arbol_corregido = copia_arbol(arbol_original)
    fb_corr, re_corr = libreta_de_arbol(arbol_corregido)
    E3_E, E3_N, E3_Z, E3_az, cambios_jxl = vincular_por_helmert(
        fb_corr, estacion_desvinculada, ajuste_e3.funcion)

    mo.vstack([
        mo.ui.table([{"punto": n,
                      "antes E": round(a[0], 4), "antes N": round(a[1], 4), "antes Z": round(a[2], 4),
                      "después E": round(d[0], 4), "después N": round(d[1], 4), "después Z": round(d[2], 4)}
                     for n, a, d in cambios_jxl], selection=None,
                    label="Puntos cargados reescritos en el FieldBook"),
        mo.md(f"Azimut del cero del círculo de E3: **{dms(E3_az)}**"),
    ])
    return E3_E, E3_N, E3_Z, E3_az, arbol_corregido, fb_corr, re_corr


@app.cell
def _(mo):
    mo.md(r"""
    ## 4. Recalcular la libreta corregida
    """)
    return


@app.cell
def _(computo, fb_corr, re_corr, warnings):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        estaciones_despues, _ = computo.calcular_libreta(fb_corr, re_corr)
    return (estaciones_despues,)


@app.cell
def _(
    COLORES,
    coords_por_estacion,
    estaciones_despues,
    interseccion,
    mo,
    plano_svg,
    rayos_por_nombre,
    verdad,
):
    por_estacion_despues = coords_por_estacion(estaciones_despues)
    rayos_despues = rayos_por_nombre(estaciones_despues)
    cortes = {n: interseccion([(p, u) for p, u, _e in rs])
              for n, rs in rayos_despues.items() if len(rs) >= 2}

    _capas = []
    for _est, _pts in por_estacion_despues.items():
        _capas.append({"puntos": {n: c[:2] for n, c in _pts.items()}, "color": COLORES.get(_est, "gray"),
                       "rayos": [(p, u) for rs in rayos_despues.values() for p, u, e in rs if e == _est]})
    _capas.append({"puntos": {r["nombre"]: r["coordenada"][:2] for _s, r, _rr in estaciones_despues},
                   "marca": "tri", "color": "#555"})
    _capas.append({"puntos": {n: tuple(c) for n, c in cortes.items()}, "marca": "x",
                   "color": "#e8a33d", "rotular": True})
    _capas.append({"puntos": {n: verdad[n][:2] for n in cortes}, "marca": "o",
                   "color": "#e8a33d", "rotular": False})

    mo.vstack([
        mo.md("Después de corregir el JXL: un solo marco. Los colores son por estación "
              "(E1 azul, E2 verde, E3 rojo) y las cruces naranjas son el corte de las "
              "direcciones sin distancia."),
        mo.Html(plano_svg(_capas, largo_rayo=260, titulo="Libreta corregida")),
    ])
    return cortes, por_estacion_despues


@app.cell
def _(E3_E, E3_N, E3_Z, E3_az, cortes, dms, math, mo, por_estacion_despues, verdad):
    AZ_VERDAD_E3 = 63 + 17 / 60 + 25 / 3600     # ver generar_tres_estaciones.py

    _filas = []
    for _est, _pts in por_estacion_despues.items():
        for _n, _c in _pts.items():
            if _n in verdad:
                _v = verdad[_n]
                _filas.append({"estación": _est, "punto": _n,
                               "dE [mm]": round((_c[0] - _v[0]) * 1000, 1),
                               "dN [mm]": round((_c[1] - _v[1]) * 1000, 1),
                               "dZ [mm]": round((_c[2] - _v[2]) * 1000, 1)})
    errores_planta = [math.hypot(f["dE [mm]"], f["dN [mm]"]) for f in _filas]
    error_max_planta = max(errores_planta)
    error_e3 = math.hypot(E3_E - verdad["E3"][0], E3_N - verdad["E3"][1])
    error_az_e3 = ((E3_az - AZ_VERDAD_E3 + 180) % 360 - 180) * 3600
    error_cortes = {n: math.hypot(c[0] - verdad[n][0], c[1] - verdad[n][1]) for n, c in cortes.items()}

    mo.vstack([
        mo.md(f"""
    **Contra la verdad**

    | | resultado | verdad | error |
    |---|---|---|---|
    | E3 (E, N) | {E3_E:.3f}, {E3_N:.3f} | {verdad['E3'][0]:.3f}, {verdad['E3'][1]:.3f} | {error_e3*1000:.1f} mm |
    | E3 Z | {E3_Z:.3f} | {verdad['E3'][2]:.3f} | {(E3_Z - verdad['E3'][2])*1000:.1f} mm |
    | cero del círculo de E3 | {dms(E3_az)} | {dms(AZ_VERDAD_E3)} | {error_az_e3:.1f}″ |
    """ + "".join(f"| corte de direcciones {n} | {c[0]:.3f}, {c[1]:.3f} | {verdad[n][0]:.3f}, "
                  f"{verdad[n][1]:.3f} | {error_cortes[n]*1000:.0f} mm |\n" for n, c in cortes.items())
              + f"\nError máximo en planta de todos los puntos medidos: **{error_max_planta:.1f} mm**."),
        mo.ui.table(_filas, selection=None, page_size=12, label="Todos los puntos contra la verdad"),
    ])
    return AZ_VERDAD_E3, error_az_e3, error_cortes, error_e3, error_max_planta


@app.cell
def _(mo):
    mo.md(r"""
    ## 5. Exportar

    - **JXL corregido**: el mismo archivo con 300 y 301 reescritos. Se abre en
      cualquier programa que lea JobXML, o se vuelve a procesar con
      `plano-y-direcciones dibujar`.
    - **DXF antes / después**. En el DXF una dirección sin distancia se dibuja
      como un tramo de **1 m** desde la estación (capa `REL_DIR_lineas`); en los
      gráficos de arriba están prolongadas para que se vea el corte.
    """)
    return


@app.cell
def _(Path, arbol_corregido, dibujo, etree, fb, fb_corr, mo, re, re_corr, ruta_libreta, tempfile):
    def jxl_bytes(arbol):
        a = etree.ElementTree(etree.fromstring(etree.tostring(arbol)))
        etree.indent(a, space="\t")
        return etree.tostring(a, xml_declaration=True, encoding="UTF-8", pretty_print=True)

    def dxf_bytes(fb_, re_):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.dxf"
            dibujo.dibujar_fb_re(fb_, re_, str(p))
            return p.read_bytes()

    _base = ruta_libreta.stem
    salida_dir = Path(mo.notebook_dir()) / "salida"
    guardar = mo.ui.run_button(label=f"Guardar en {salida_dir}", kind="success")

    mo.vstack([
        mo.hstack([
            mo.download(lambda: jxl_bytes(arbol_corregido), filename=f"{_base}_vinculado.jxl",
                        mimetype="application/xml", label="JXL corregido"),
            mo.download(lambda: dxf_bytes(fb, re), filename=f"{_base}_antes.dxf",
                        mimetype="application/dxf", label="DXF antes"),
            mo.download(lambda: dxf_bytes(fb_corr, re_corr), filename=f"{_base}_vinculado.dxf",
                        mimetype="application/dxf", label="DXF después"),
        ], justify="start"),
        guardar,
    ])
    return dxf_bytes, guardar, jxl_bytes, salida_dir


@app.cell
def _(
    arbol_corregido,
    dxf_bytes,
    fb,
    fb_corr,
    guardar,
    jxl_bytes,
    mo,
    re,
    re_corr,
    ruta_libreta,
    salida_dir,
):
    mo.stop(not guardar.value)
    salida_dir.mkdir(parents=True, exist_ok=True)
    _b = ruta_libreta.stem
    (salida_dir / f"{_b}_vinculado.jxl").write_bytes(jxl_bytes(arbol_corregido))
    (salida_dir / f"{_b}_antes.dxf").write_bytes(dxf_bytes(fb, re))
    (salida_dir / f"{_b}_vinculado.dxf").write_bytes(dxf_bytes(fb_corr, re_corr))
    mo.callout(mo.md(f"Escritos `{_b}_vinculado.jxl`, `{_b}_antes.dxf` y `{_b}_vinculado.dxf` "
                     f"en `{salida_dir}`"), kind="success")
    return


@app.cell
def _(mo):
    mo.md(r"""
    ## 6. Maqueta: resección por ajuste planimétrico con pesos

    En vez de pasar por coordenadas de puntos comunes (Helmert), se pueden usar
    directamente las **observaciones** de E3 a puntos de coordenadas conocidas:

    - **direcciones**: lectura del círculo $r_i = \mathrm{az}(E, N \to P_i) - \omega$
    - **distancias** horizontales: $s_i = \lVert P_i - (E, N) \rVert$

    Incógnitas: $E, N$ y $\omega$ (azimut del cero del círculo). Se resuelve por
    mínimos cuadrados (Gauss-Newton) con pesos $1/\sigma^2$, eligiendo qué
    tipo de observación entra. La cota sale aparte, del promedio de las
    nivelaciones trigonométricas.

    Es una **maqueta**: la idea es reemplazarla por el ajuste planimétrico que
    ya está en otro proyecto. Lo que importa es la interfaz: lo que devuelve,
    $(E, N, Z, \omega)$, entra igual en `fijar_estacion`. Además sirve para
    estaciones con direcciones sin distancia, y con pesos se puede bajar la
    influencia de las distancias láser.
    """)
    return


@app.cell
def _(math, np, pa):
    def observaciones_de_estacion(fb, station_id):
        """Lecturas crudas de una estación: dirección, distancia horizontal y desnivel."""
        st = fb.xpath(f'StationRecord[@ID="{station_id}"]')[0]
        hi = float(st.findtext("TheodoliteHeight") or 0)
        obs = []
        for pr in fb.xpath(f'PointRecord[StationID="{station_id}"]'):
            if pr.findtext("Classification") == "BackSight":
                continue
            h, v, d, t, _e, _o = pa.lectura_a_hvdPkt(pr)
            if h is None:
                continue
            kp, hp, _tp = pa.prisma_a_PkhTipo(fb.xpath(f'TargetRecord[@ID="{t}"]')[0])
            if v is not None and v > 180:          # círculo derecho
                h, v = (h - 180) % 360, 360 - v
            ob = {"nombre": pr.findtext("Name"), "direccion": h, "hi": hi, "hr": hp}
            if d is not None and v is not None:
                ob["dh"] = math.sin(math.radians(v)) * d + (kp or 0)
                ob["dv"] = math.cos(math.radians(v)) * d
            obs.append(ob)
        return obs

    def reseccion(obs, conocidos, usar_direcciones=True, usar_distancias=True,
                  sigma_dir=3.0, sigma_dist=(0.002, 2e-6), iteraciones=20):
        """
        MAQUETA de ajuste planimétrico de una estación libre.
          obs: observaciones_de_estacion(...)
          conocidos: {nombre: (E, N, Z)}
          sigma_dir: segundos; sigma_dist: (a [m], b [ppm como fracción])
        Devuelve dict con E, N, Z, omega (grados), sigma0, residuos.
        """
        sd = math.radians(sigma_dir / 3600)
        usadas = [o for o in obs if o["nombre"] in conocidos]
        filas = []
        for o in usadas:
            P = conocidos[o["nombre"]]
            if usar_direcciones:
                filas.append(("dir", o, P, sd))
            if usar_distancias and "dh" in o:
                filas.append(("dist", o, P, sigma_dist[0] + sigma_dist[1] * o["dh"]))
        if len(filas) < 3:
            raise ValueError("Faltan observaciones (hacen falta al menos 3)")

        # arranque: centroide de los conocidos y omega de la primera dirección
        E = float(np.mean([conocidos[o["nombre"]][0] for o in usadas]))
        N = float(np.mean([conocidos[o["nombre"]][1] for o in usadas]))
        o0 = usadas[0]
        P0 = conocidos[o0["nombre"]]
        w = math.atan2(P0[0] - E, P0[1] - N) - math.radians(o0["direccion"])

        def envolver(a):
            return (a + math.pi) % (2 * math.pi) - math.pi

        for _ in range(iteraciones):
            A, l, p = [], [], []
            for tipo, o, P, s in filas:
                dE, dN = P[0] - E, P[1] - N
                s2 = dE * dE + dN * dN
                dist = math.sqrt(s2)
                if tipo == "dir":
                    calc = math.atan2(dE, dN) - w
                    l.append(envolver(math.radians(o["direccion"]) - calc))
                    A.append([-dN / s2, dE / s2, -1.0])
                else:
                    l.append(o["dh"] - dist)
                    A.append([-dE / dist, -dN / dist, 0.0])
                p.append(1 / s ** 2)
            A, l, Pm = np.array(A), np.array(l), np.diag(p)
            dx = np.linalg.solve(A.T @ Pm @ A, A.T @ Pm @ l)
            E, N, w = E + dx[0], N + dx[1], w + dx[2]
            if abs(dx[0]) + abs(dx[1]) < 1e-7:
                break

        v = A @ dx - l
        gl = max(len(filas) - 3, 1)
        sigma0 = float(math.sqrt(v @ Pm @ v / gl))
        cov = np.linalg.inv(A.T @ Pm @ A) * sigma0 ** 2
        zs = [conocidos[o["nombre"]][2] + o["hr"] - o["hi"] - o["dv"]
              for o in usadas if "dv" in o and len(conocidos[o["nombre"]]) > 2]
        return {"E": E, "N": N, "Z": float(np.mean(zs)) if zs else None,
                "omega": math.degrees(w) % 360, "sigma0": sigma0,
                "sigma_E": math.sqrt(cov[0, 0]), "sigma_N": math.sqrt(cov[1, 1]),
                "sigma_omega": math.degrees(math.sqrt(cov[2, 2])) * 3600,
                "observaciones": len(filas)}

    return observaciones_de_estacion, reseccion


@app.cell
def _(mo):
    usar_dir = mo.ui.checkbox(True, label="Usar direcciones")
    usar_dist = mo.ui.checkbox(True, label="Usar distancias")
    sigma_dir = mo.ui.number(start=0.5, stop=60, step=0.5, value=3.0, label="σ dirección [″]")
    sigma_dist_mm = mo.ui.number(start=0.5, stop=50, step=0.5, value=2.0, label="σ distancia [mm]")
    mo.hstack([usar_dir, usar_dist, sigma_dir, sigma_dist_mm], justify="start", gap=2)
    return sigma_dir, sigma_dist_mm, usar_dir, usar_dist


@app.cell
def _(
    AZ_VERDAD_E3,
    E3_E,
    E3_N,
    E3_az,
    dms,
    estacion_desvinculada,
    fb,
    math,
    mo,
    nombres_comunes_obra,
    observaciones_de_estacion,
    reseccion,
    sigma_dir,
    sigma_dist_mm,
    usar_dir,
    usar_dist,
    verdad,
):
    mo.stop(not (usar_dir.value or usar_dist.value),
            mo.callout("Elegí al menos un tipo de observación.", kind="warn"))
    _obs = observaciones_de_estacion(fb, estacion_desvinculada)
    try:
        resultado_reseccion = reseccion(
            _obs, nombres_comunes_obra, usar_direcciones=usar_dir.value,
            usar_distancias=usar_dist.value, sigma_dir=sigma_dir.value,
            sigma_dist=(sigma_dist_mm.value / 1000, 2e-6))
    except (ValueError, ZeroDivisionError, OverflowError) as _e:
        mo.stop(True, mo.callout(f"No se pudo resolver: {_e}", kind="danger"))

    _r = resultado_reseccion
    _v = verdad["E3"]

    def _err(e, n):
        return math.hypot(e - _v[0], n - _v[1]) * 1000

    def _errw(w):
        return ((w - AZ_VERDAD_E3 + 180) % 360 - 180) * 3600

    mo.md(f"""
    | | E | N | Z | cero del círculo | error planta | error ω |
    |---|---|---|---|---|---|---|
    | resección (maqueta) | {_r['E']:.4f} | {_r['N']:.4f} | {_r['Z']:.3f} | {dms(_r['omega'])} | {_err(_r['E'], _r['N']):.1f} mm | {_errw(_r['omega']):.1f}″ |
    | Helmert | {E3_E:.4f} | {E3_N:.4f} | | {dms(E3_az)} | {_err(E3_E, E3_N):.1f} mm | {_errw(E3_az):.1f}″ |
    | verdad | {_v[0]:.4f} | {_v[1]:.4f} | {_v[2]:.3f} | {dms(AZ_VERDAD_E3)} | | |

    Resección: {_r['observaciones']} observaciones, σ₀ = {_r['sigma0']:.2f},
    σE = {_r['sigma_E']*1000:.1f} mm, σN = {_r['sigma_N']*1000:.1f} mm, σω = {_r['sigma_omega']:.1f}″.

    Para aplicarla al JXL: `fijar_estacion(fb, estación, E, N, Z, omega)`; el
    cero del círculo es el azimut hacia la orientación porque se orientó con
    lectura 0. Con otra lectura hay que sumarla.
    """)
    return (resultado_reseccion,)


@app.cell
def _(nombre_desvinculada, por_estacion_antes):
    # Coordenadas conocidas para la resección: lo medido desde las OTRAS estaciones
    nombres_comunes_obra = {}
    for _est, _pts in por_estacion_antes.items():
        if _est != nombre_desvinculada:
            for _n, _c in _pts.items():
                nombres_comunes_obra.setdefault(_n, _c)
    return (nombres_comunes_obra,)


@app.cell
def _(mo):
    mo.md(r"""
    ## Para implementar en la librería

    Lo que este notebook define en su celda de funciones, con la forma que
    podría tener en un módulo `vincular.py`:

    | función | qué hace |
    |---|---|
    | `coords_por_estacion(estaciones)` | coordenadas medidas, separadas por estación |
    | `comunes_con_el_resto(por_estacion, estacion)` | pares marco de la estación → resto |
    | `fijar_estacion(fb, station_id, E, N, Z, azimut)` | **único punto que toca el XML**: reescribe la estación cargada y su orientación |
    | `vincular_por_helmert(fb, station_id, f)` | Helmert → `fijar_estacion` |
    | `reseccion(obs, conocidos, pesos...)` | (maqueta) ajuste planimétrico → `fijar_estacion` |
    | `rayos_por_nombre`, `interseccion` | direcciones sin distancia: control por corte |

    Pendiente de decidir:

    - Orientación por **azimut** (sin punto cargado): `fijar_estacion` hoy sólo
      reescribe un punto de orientación con `Grid`.
    - Si la estación o su orientación las usan otras estaciones, se mueven para
      todas (hoy sólo avisa).
    - Actualizar también las `Reductions` del JXL para que otro programa vea las
      coordenadas nuevas.
    - Alternativa sin tocar el XML: pasar $(E, N, Z)$ de la estación por
      `estado_inicial`. No sirve para la orientación, que sale del punto 301.
    - Dibujar las direcciones sin distancia con un largo configurable o hasta
      su corte, en vez del tramo de 1 m.
    """)
    return


if __name__ == "__main__":
    app.run()
