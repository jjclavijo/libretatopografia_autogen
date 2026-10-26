import marimo

__generated_with = "0.24.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import math
    import tempfile
    import warnings
    from functools import partial
    from pathlib import Path

    from plano_y_direcciones import computo, dibujo, exportar
    from plano_y_direcciones import estado as es
    from plano_y_direcciones.lectores import (
        agrupar,
        cargar_libreta,
        coordenadas_a_estado,
        leer_coordenadas,
        parse_equivalencias,
    )
    from plano_y_direcciones.transformar import transformer

    return (
        Path,
        agrupar,
        cargar_libreta,
        computo,
        coordenadas_a_estado,
        dibujo,
        es,
        exportar,
        leer_coordenadas,
        math,
        mo,
        parse_equivalencias,
        partial,
        tempfile,
        transformer,
        warnings,
    )


@app.cell
def _(mo):
    mo.md(r"""
    # Libreta RW5 + GNSS → DXF y CSV

    1. Se carga la libreta (`.rw5` o `.jxl`) y un listado GNSS (`.csv`, `.txt`, `.xlsx`).
    2. Las coordenadas GNSS de las **estaciones y orientaciones** se usan como
       `estado_inicial`: reemplazan a las de la libreta y todo se recalcula desde ahí.
       El resto del listado GNSS queda como **control**.
    3. Opcionalmente se aplica una transformación (p.ej. un Helmert generado con
       `helmert.py`) y se exporta todo a DXF y CSV.

    Por defecto usa los datos de ejemplo de `tests/datos` (el GNSS es sintético,
    ver `tests/datos/LEEME.md`).
    """)
    return


@app.cell
def _(Path, mo):
    DATOS = Path(mo.notebook_dir()).parent / "tests" / "datos"

    sel_libreta = mo.ui.file_browser(
        initial_path=DATOS,
        filetypes=[".rw5", ".jxl", ".RW5", ".JXL", ".xml"],
        multiple=False,
        restrict_navigation=False,
        value=DATOS / "Completo.rw5",
        label="**Libreta** (.rw5 / .jxl)",
    )
    sel_gnss = mo.ui.file_browser(
        initial_path=DATOS,
        filetypes=[".csv", ".txt", ".xlsx", ".xls", ".CSV", ".TXT"],
        multiple=False,
        restrict_navigation=False,
        value=DATOS / "gnss_ejemplo.csv",
        label="**Listado GNSS**",
    )
    mo.hstack([sel_libreta, sel_gnss], widths="equal")
    return sel_gnss, sel_libreta


@app.cell
def _(mo):
    capa_default = mo.ui.dropdown(
        ["GNSS", "PRISMA", "LASER"], value="GNSS",
        label="Capa de los puntos del CSV que no dicen instrumento",
    )
    forzar_capa = mo.ui.checkbox(
        False, label="Forzar esa capa para todo el CSV (ignorar la columna Tipo/Instrumento)"
    )
    laser_bolas = mo.ui.checkbox(False, label="Láser como bolitas 3D")
    txt_equiv = mo.ui.text_area(
        "ET1 = 1\nET2 = 2",
        rows=4,
        label="Equivalencias de nombres `nombre_en_GNSS = nombre_en_libreta`",
    )
    solo_est = mo.ui.checkbox(
        True, label="Fijar sólo estaciones y orientaciones (el resto del GNSS es control)"
    )
    mo.vstack([
        mo.md("### Opciones"),
        mo.hstack([txt_equiv, mo.vstack([solo_est, capa_default, forzar_capa, laser_bolas])]),
    ])
    return capa_default, forzar_capa, laser_bolas, solo_est, txt_equiv


@app.cell
def _(
    capa_default,
    cargar_libreta,
    leer_coordenadas,
    mo,
    sel_gnss,
    sel_libreta,
    warnings,
):
    mo.stop(not sel_libreta.value or not sel_gnss.value,
            mo.callout(mo.md("Elegí una libreta y un listado GNSS."), kind="warn"))

    ruta_libreta = sel_libreta.path(0)
    ruta_gnss = sel_gnss.path(0)

    fb, re = cargar_libreta(str(ruta_libreta))
    with warnings.catch_warnings(record=True) as _avisos:
        warnings.simplefilter("always")
        gnss = leer_coordenadas(str(ruta_gnss), capa=capa_default.value)
    avisos_gnss = [str(a.message) for a in _avisos]
    return avisos_gnss, fb, gnss, re, ruta_gnss, ruta_libreta


@app.cell
def _(avisos_gnss, computo, fb, gnss, mo, ruta_gnss, ruta_libreta):
    _tabla_gnss = mo.ui.table(
        [{"nombre": r["nombre"], "E": r["coordenada"][0], "N": r["coordenada"][1],
          "Z": r["coordenada"][2], "codigo": r["codigo"], "capa": r["capa"]} for r in gnss],
        selection=None, page_size=8,
    )
    mo.vstack([
        mo.md(f"### Datos\n**{ruta_libreta.name}**: estaciones y orientaciones"),
        mo.ui.table(computo.estaciones_y_orientaciones(fb), selection=None),
        mo.md(f"**{ruta_gnss.name}**: {len(gnss)} puntos"),
        _tabla_gnss,
        *[mo.callout(a, kind="warn") for a in avisos_gnss],
    ])
    return


@app.cell
def _(
    computo,
    coordenadas_a_estado,
    fb,
    gnss,
    mo,
    parse_equivalencias,
    solo_est,
    txt_equiv,
    warnings,
):
    equivalencias = parse_equivalencias(txt_equiv.value)   # GNSS -> libreta
    usados = computo.nombres_estaciones_y_orientaciones(fb)

    with warnings.catch_warnings(record=True) as _avisos:
        warnings.simplefilter("always")
        fijar = coordenadas_a_estado(gnss, renombrar=equivalencias,
                                     solo=usados if solo_est.value else None)

    _faltan = sorted(usados - set(fijar))
    mo.vstack([
        mo.md("### Puntos fijados con GNSS (`estado_inicial`)"),
        mo.ui.table([{"punto": n, "E": c[0], "N": c[1], "Z": c[2]} for n, c in fijar.items()],
                    selection=None),
        mo.callout(mo.md(
            f"Sin coordenada GNSS (usan las de la libreta): **{', '.join(_faltan)}**. "
            "Si están en el GNSS con otro nombre, agregá la equivalencia."),
            kind="warn") if _faltan else mo.md(""),
        *[mo.callout(str(a.message), kind="warn") for a in _avisos],
    ])
    return equivalencias, fijar


@app.cell
def _(computo, fb, fijar, re, warnings):
    with warnings.catch_warnings(record=True) as avisos_calculo:
        warnings.simplefilter("always")
        estaciones, estado = computo.calcular_libreta(fb, re, estado_inicial=fijar)
    return avisos_calculo, estaciones, estado


@app.cell
def _(avisos_calculo, equivalencias, es, estaciones, estado, gnss, math, mo):
    # Control: puntos del GNSS que la libreta calculó (no fijados)
    _filas = []
    for _r in gnss:
        _n = equivalencias.get(_r["nombre"], _r["nombre"])
        _p = estado.get(_n)
        if _p is None or _p.origen != es.RECALCULADO:
            continue
        _E, _N, _Z = _r["coordenada"]
        _e, _nn, _z = _p.coord
        _filas.append({
            "punto": _n, "codigo": _r["codigo"],
            "dE [mm]": round((_E - _e) * 1000, 1), "dN [mm]": round((_N - _nn) * 1000, 1),
            "dZ [mm]": None if _Z is None else round((_Z - _z) * 1000, 1),
            "planta [mm]": round(math.hypot(_E - _e, _N - _nn) * 1000, 1),
        })
    _rms = (math.sqrt(sum(f["planta [mm]"] ** 2 for f in _filas) / len(_filas))
            if _filas else float("nan"))

    _est = [{"estación": reg["nombre"], "E": reg["coordenada"][0], "N": reg["coordenada"][1],
             "Z": reg["coordenada"][2], "puntos": len(regs)}
            for _, reg, regs in estaciones if reg["coordenada"]]

    mo.vstack([
        mo.md("### Resultado del recálculo"),
        mo.ui.table(_est, selection=None),
        mo.md(f"**Control GNSS − libreta** ({len(_filas)} puntos, rms planta {_rms:.1f} mm)"),
        mo.ui.table(_filas, selection=None) if _filas else mo.md("_No hay puntos de control._"),
        *[mo.callout(str(a.message), kind="warn") for a in avisos_calculo[:5]],
    ])
    return


@app.cell
def _(mo):
    mo.md(r"""
    ### Transformación final (opcional)

    En la celda de abajo pegá el código que genera **`helmert.py`** y asignalo a
    `transformacion`. Por ejemplo:

    ```python
    # ... (código pegado, define helmert_gnss_a_obra)
    transformacion = helmert_gnss_a_obra
    ```

    Con `None` no se transforma nada. Cualquier función `f(e, n, z) -> (E, N, Z)` sirve.
    """)
    return


@app.cell
def _():
    transformacion = None
    return (transformacion,)


@app.cell
def _(mo, transformacion):
    aplicar_a_gnss = mo.ui.checkbox(
        False, label="Aplicar la transformación también a los puntos GNSS"
    )
    aplicar_a_gnss if transformacion is not None else mo.md("_Sin transformación._")
    return (aplicar_a_gnss,)


@app.cell
def _(
    agrupar,
    aplicar_a_gnss,
    capa_default,
    computo,
    estaciones,
    exportar,
    forzar_capa,
    gnss,
    mo,
    transformacion,
    transformer,
):
    t_libreta = transformer(transformacion)
    t_gnss = t_libreta if aplicar_a_gnss.value else None
    capa_csv = capa_default.value if forzar_capa.value else None

    registros_libreta = [
        _r for _, _reg, _regs in estaciones
        for _r in computo.aplicar_salida(_reg, _regs, None, t_libreta)
    ]
    registros_gnss = [t_gnss(_r) for _r in gnss] if t_gnss else list(gnss)
    if capa_csv:
        registros_gnss = [dict(_r, capa=capa_csv) for _r in registros_gnss]
    grupos_gnss = agrupar(registros_gnss, "gnss")

    tabla_salida = exportar.a_dataframe(registros_libreta + registros_gnss)
    mo.vstack([
        mo.md(f"### Salida: {len(tabla_salida)} filas"),
        mo.ui.table(tabla_salida, selection=None, page_size=10),
    ])
    return capa_csv, grupos_gnss, registros_gnss, registros_libreta, t_libreta


@app.cell
def _(
    capa_csv,
    dibujo,
    exportar,
    fb,
    fijar,
    grupos_gnss,
    laser_bolas,
    partial,
    re,
    registros_gnss,
    registros_libreta,
    t_libreta,
):
    def escribir_dxf(destino):
        dwg = dibujo.iniciar_dibujo()
        dibujo.agregar_coordenadas(
            dwg, grupos_gnss, capa=capa_csv,
            dibf=partial(dibujo.dibujar_coordenadas, laser_bolas=laser_bolas.value),
        )
        dibujo.dibujar_fb_re(
            fb, re, str(destino),
            dibf=dibujo.dibujar_bolas if laser_bolas.value else dibujo.dibujar,
            transformer=t_libreta, estado_inicial=fijar, dwg=dwg,
        )

    def escribir_csv(destino):
        exportar.a_csv(registros_libreta + registros_gnss, destino)

    return escribir_csv, escribir_dxf


@app.cell
def _(Path, mo, ruta_libreta):
    salida_dir = mo.ui.text(
        str(Path(mo.notebook_dir()) / "salida"), label="Carpeta de salida", full_width=True
    )
    salida_nombre = mo.ui.text(ruta_libreta.stem, label="Nombre base")
    guardar = mo.ui.run_button(label="Guardar DXF y CSV", kind="success")
    mo.vstack([mo.md("### Exportar"), salida_dir, mo.hstack([salida_nombre, guardar])])
    return guardar, salida_dir, salida_nombre


@app.cell
def _(
    Path,
    escribir_csv,
    escribir_dxf,
    exportar,
    guardar,
    mo,
    registros_gnss,
    registros_libreta,
    salida_dir,
    salida_nombre,
    tempfile,
):
    def _dxf_bytes():
        with tempfile.TemporaryDirectory() as _d:
            _p = Path(_d) / "salida.dxf"
            escribir_dxf(_p)
            return _p.read_bytes()

    _descargas = mo.hstack([
        mo.download(lambda: exportar.a_csv(registros_libreta + registros_gnss).encode(),
                    filename=f"{salida_nombre.value}.csv", mimetype="text/csv",
                    label="Descargar CSV"),
        mo.download(_dxf_bytes, filename=f"{salida_nombre.value}.dxf",
                    mimetype="application/dxf", label="Descargar DXF"),
    ], justify="start")

    _msg = mo.md("")
    if guardar.value:
        _dir = Path(salida_dir.value)
        _dir.mkdir(parents=True, exist_ok=True)
        _dxf = _dir / f"{salida_nombre.value}.dxf"
        _csv = _dir / f"{salida_nombre.value}.csv"
        escribir_dxf(_dxf)
        escribir_csv(_csv)
        _msg = mo.callout(mo.md(f"Escrito `{_dxf}` y `{_csv}`"), kind="success")

    mo.vstack([_descargas, _msg])
    return


if __name__ == "__main__":
    app.run()
