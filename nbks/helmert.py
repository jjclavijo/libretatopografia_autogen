import marimo

__generated_with = "0.24.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import marimo as mo
    import math
    import re as regex
    import warnings
    from pathlib import Path

    from plano_y_direcciones import helmert
    from plano_y_direcciones.lectores import cargar_puntos, es_listado, parse_equivalencias

    return Path, cargar_puntos, es_listado, helmert, math, mo, parse_equivalencias, regex, warnings


@app.cell
def _(mo):
    mo.md(r"""
    # Helmert entre dos archivos

    Elegí un archivo **A (origen)** y uno **B (destino)**: libretas `.rw5` / `.jxl`
    (se recalculan) o listados `.csv` / `.txt` / `.xlsx`. Marcá los puntos comunes,
    elegí el tipo de transformación y copiá el código que aparece al final: define
    una función `f(e, n, z) -> (E, N, Z)` que lleva coordenadas de **A** a **B**,
    sin depender de nada (ni de este paquete), para pegar en cualquier notebook:

    ```python
    dibujo.dibujar_fb_re(fb, re, 'x.dxf', transformer=transformer(helmert_a_b))
    ```
    """)
    return


@app.cell
def _(Path, mo):
    DATOS = Path(mo.notebook_dir()).parent / "tests" / "datos"
    _tipos = [".rw5", ".jxl", ".xml", ".csv", ".txt", ".xlsx", ".xls",
              ".RW5", ".JXL", ".CSV", ".TXT"]
    sel_a = mo.ui.file_browser(initial_path=DATOS, filetypes=_tipos, multiple=False,
                               restrict_navigation=False, value=DATOS / "Completo.rw5",
                               label="**A — origen**")
    sel_b = mo.ui.file_browser(initial_path=DATOS, filetypes=_tipos, multiple=False,
                               restrict_navigation=False, value=DATOS / "gnss_ejemplo.csv",
                               label="**B — destino**")
    mo.hstack([sel_a, sel_b], widths="equal")
    return sel_a, sel_b


@app.cell
def _(mo):
    clave = mo.ui.radio({"nombre": "nombre", "código": "codigo"}, value="nombre",
                        inline=True, label="Identificar puntos por")
    promediar = mo.ui.checkbox(True, label="Promediar mediciones repetidas")
    mo.hstack([clave, promediar], justify="start", gap=2)
    return clave, promediar


@app.cell
def _(cargar_puntos, clave, mo, promediar, sel_a, sel_b, warnings):
    mo.stop(not sel_a.value or not sel_b.value,
            mo.callout(mo.md("Elegí los dos archivos."), kind="warn"))
    ruta_a, ruta_b = sel_a.path(0), sel_b.path(0)

    with warnings.catch_warnings(record=True) as _avisos:
        warnings.simplefilter("always")
        puntos_a = cargar_puntos(ruta_a, clave=clave.value, promediar=promediar.value)
        puntos_b = cargar_puntos(ruta_b, clave=clave.value, promediar=promediar.value)

    mo.vstack([
        mo.md(f"**A** `{ruta_a.name}`: {len(puntos_a)} puntos · "
              f"**B** `{ruta_b.name}`: {len(puntos_b)} puntos"),
        *[mo.callout(str(a.message), kind="warn") for a in _avisos[:5]],
    ])
    return puntos_a, puntos_b, ruta_a, ruta_b


@app.cell
def _(mo):
    txt_equiv = mo.ui.text_area(
        "1 = ET1\n2 = ET2", rows=4,
        label="Puntos comunes con distinto nombre: `nombre_en_A = nombre_en_B`",
    )
    txt_equiv
    return (txt_equiv,)


@app.cell
def _(helmert, mo, parse_equivalencias, puntos_a, puntos_b, txt_equiv):
    _equiv = parse_equivalencias(txt_equiv.value)
    _faltan = [f"{a} = {b}" for a, b in _equiv.items() if a not in puntos_a or b not in puntos_b]
    pares = helmert.pares_comunes(puntos_a, puntos_b, _equiv)

    def _fila(a, b):
        ea, na, za = puntos_a[a]
        eb, nb, zb = puntos_b[b]
        return {"A": a, "B": b, "E_A": ea, "N_A": na, "Z_A": za, "E_B": eb, "N_B": nb, "Z_B": zb}

    tabla_pares = mo.ui.table(
        [_fila(a, b) for a, b in pares],
        selection="multi", initial_selection=list(range(len(pares))),
        page_size=15, label="Puntos comunes: los marcados entran en el ajuste, el resto queda de control",
        format_mapping={k: "{:.4f}".format for k in ("E_A", "N_A", "E_B", "N_B")},
    )
    mo.vstack([
        tabla_pares,
        mo.callout(mo.md("No encontré: " + ", ".join(_faltan)), kind="warn") if _faltan else mo.md(""),
    ])
    return pares, tabla_pares


@app.cell
def _(mo, regex, ruta_a, ruta_b):
    modo = mo.ui.dropdown(
        {"Traslación": "traslacion", "2D rígida (giro, escala 1)": "2D-rigida",
         "2D (giro + escala)": "2D", "3D rígida": "3D-rigida", "3D 7 parámetros": "3D"},
        value="2D (giro + escala)", label="Transformación",
    )
    usar_z = mo.ui.checkbox(True, label="En 2D, trasladar la cota (ΔZ medio)")
    _sugerido = "helmert_" + regex.sub(r"\W+", "_", f"{ruta_a.stem}_a_{ruta_b.stem}").strip("_").lower()
    nombre_funcion = mo.ui.text(_sugerido if _sugerido.isidentifier() else "helmert_a_b",
                                label="Nombre de la función", full_width=True)
    mo.hstack([modo, usar_z, nombre_funcion], justify="start", gap=2)
    return modo, nombre_funcion, usar_z


@app.cell
def _(
    helmert,
    mo,
    modo,
    nombre_funcion,
    pares,
    puntos_a,
    puntos_b,
    ruta_a,
    ruta_b,
    tabla_pares,
    usar_z,
):
    pares_ajuste = [(f["A"], f["B"]) for f in tabla_pares.value]
    _min = helmert.MINIMO_PUNTOS[modo.value]
    mo.stop(len(pares_ajuste) < _min,
            mo.callout(mo.md(f"Hacen falta al menos **{_min}** puntos marcados para "
                             f"`{modo.value}` (hay {len(pares_ajuste)})."), kind="warn"))
    mo.stop(not nombre_funcion.value.isidentifier(),
            mo.callout(mo.md(f"`{nombre_funcion.value}` no es un nombre válido de Python."),
                       kind="danger"))

    resultado = helmert.ajustar(puntos_a, puntos_b, pares_ajuste, modo=modo.value,
                                usar_z=usar_z.value,
                                etiqueta_origen=ruta_a.name, etiqueta_destino=ruta_b.name)
    pares_control = [p for p in pares if p not in pares_ajuste]
    return pares_ajuste, pares_control, resultado


@app.cell
def _(helmert, mo, pares_ajuste, pares_control, puntos_a, puntos_b, resultado):
    def _filas(ps, uso):
        out = []
        for r in helmert.residuos(resultado.funcion, puntos_a, puntos_b, ps):
            out.append({
                "uso": uso, "A": r["origen"], "B": r["destino"],
                "dE [mm]": round(r["dE"] * 1000, 1), "dN [mm]": round(r["dN"] * 1000, 1),
                "dZ [mm]": None if r["dZ"] is None else round(r["dZ"] * 1000, 1),
                "planta [mm]": round(r["d_planta"] * 1000, 1),
            })
        return out

    filas_residuos = _filas(pares_ajuste, "ajuste") + _filas(pares_control, "control")
    mo.vstack([
        mo.md("### Resultado"),
        mo.md(f"```\n{resultado.resumen()}\n```"),
        mo.md("Residuos = B − f(A)"),
        mo.ui.table(filas_residuos, selection=None, page_size=15),
    ])
    return (filas_residuos,)


@app.cell
def _(filas_residuos, mo, puntos_b):
    def _svg(filas, ancho=520, alto=360, margen=40):
        """Puntos de B y vectores de residuo (exagerados) en planta."""
        ps = [(f, puntos_b[f["B"]]) for f in filas]
        if not ps:
            return ""
        es_ = [p[0] for _, p in ps]
        ns_ = [p[1] for _, p in ps]
        rango = max(max(es_) - min(es_), max(ns_) - min(ns_), 1e-9)
        k = (min(ancho, alto) - 2 * margen) / rango
        def xy(e, n):
            return margen + (e - min(es_)) * k, alto - margen - (n - min(ns_)) * k
        dmax = max((f["planta [mm]"] for f, _ in ps), default=0) or 1
        exag = 0.12 * rango / (dmax / 1000)                     # el mayor ≈ 12% del dibujo
        partes = []
        for f, (e, n, _) in ps:
            x0, y0 = xy(e, n)
            x1, y1 = xy(e + f["dE [mm]"] / 1000 * exag, n + f["dN [mm]"] / 1000 * exag)
            color = "#d1495b" if f["uso"] == "ajuste" else "#2e86ab"
            partes.append(
                f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" '
                f'stroke="{color}" stroke-width="2"/>'
                f'<circle cx="{x0:.1f}" cy="{y0:.1f}" r="3" fill="{color}"/>'
                f'<text x="{x0 + 5:.1f}" y="{y0 - 5:.1f}" font-size="11" fill="currentColor">{f["B"]}</text>')
        leyenda = (f'<text x="8" y="16" font-size="12" fill="currentColor">residuos ×{exag:,.0f} · '
                   f'<tspan fill="#d1495b">ajuste</tspan> · <tspan fill="#2e86ab">control</tspan></text>')
        return (f'<svg viewBox="0 0 {ancho} {alto}" width="{ancho}" height="{alto}" '
                f'style="max-width:100%;border:1px solid #8884">{leyenda}{"".join(partes)}</svg>')

    mo.Html(_svg(filas_residuos))
    return


@app.cell
def _(mo, nombre_funcion, resultado):
    codigo = resultado.codigo(nombre_funcion.value)
    mo.vstack([
        mo.md("### Código para copiar\nAutocontenido (sin imports). En marimo, "
              "`_hacer_transformacion` queda privada de la celda, así que podés pegar "
              "varias transformaciones en celdas distintas."),
        mo.ui.code_editor(codigo, language="python", disabled=True, show_copy_button=True),
        mo.download(codigo.encode(), filename=f"{nombre_funcion.value}.py",
                    mimetype="text/x-python", label="Descargar .py"),
    ])
    return (codigo,)


@app.cell
def _(codigo, math, mo, nombre_funcion, puntos_a, resultado):
    # Verificación: el código pegado en un espacio vacío da lo mismo que el ajuste
    _ns = {"__builtins__": __builtins__}
    exec(codigo, _ns)
    _f = _ns[nombre_funcion.value]
    _dif = 0.0
    for _e, _n, _z in list(puntos_a.values())[:200]:
        _a = _f(_e, _n, _z) if (_z is not None or resultado.plano) else None
        if _a is None:
            continue
        _b = resultado.funcion(_e, _n, _z)
        _dif = max(_dif, math.hypot(_a[0] - _b[0], _a[1] - _b[1]))
    mo.callout(mo.md(f"Código verificado: el código copiado da lo mismo que el ajuste "
                     f"(dif. máx. {_dif:.1e} m)."), kind="success")
    return


@app.cell
def _(mo, puntos_a, resultado, ruta_a):
    def _csv_a_transformado():
        lineas = ["Punto,Este,Norte,Cota"]
        for n, (e, nn, z) in puntos_a.items():
            if z is None and not resultado.plano:
                continue
            E, N, Z = resultado.funcion(e, nn, z)
            lineas.append(f"{n},{E:.4f},{N:.4f},{'' if Z is None else f'{Z:.4f}'}")
        return ("\n".join(lineas) + "\n").encode()

    mo.vstack([
        mo.md("### Aplicar\nLos puntos de A llevados a B (para revisar o dibujar con "
              "`plano-y-direcciones csv`). Para una libreta completa, pegá el código y "
              "usalo como `transformacion` en `rw5_gnss.py`."),
        mo.download(_csv_a_transformado, filename=f"{ruta_a.stem}_transformado.csv",
                    mimetype="text/csv", label="Descargar A transformado (CSV)"),
    ])
    return


if __name__ == "__main__":
    app.run()
