"""
Vincular una estación: llevarla al marco del resto con puntos comunes y
reescribir en el FieldBook sus puntos cargados (estación y orientación).

Son las funciones del notebook `nbks/estacion_desvinculada.py`, pasadas a la
librería para usarlas desde la GUI (`toposerver`). Diferencias con el
notebook: las coordenadas por estación van por `station_id` (dos estaciones
pueden llamarse igual) y `fijar_estacion` acepta `azimut_orientacion=None`
para mover la estación conservando el azimut.

    estaciones, _ = computo.calcular_libreta(fb, re)
    por_est = coords_por_estacion(estaciones)
    propios, resto, comunes = comunes_con_el_resto(por_est, sid)
    r = helmert.ajustar(propios, resto, [(n, n) for n in comunes], modo='2D-rigida')
    vincular_por_helmert(fb, sid, r.funcion)      # toca el XML

`fijar_estacion` es la única función que modifica el XML.
"""

import math
import warnings

import numpy as np

from plano_y_direcciones import parse as pa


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
    return tuple(float(x) for x in cs.mean(axis=0))


def coords_por_estacion(estaciones):
    """
    {station_id: {punto: (E, N, Z)}} con lo medido con distancia desde cada
    estación (sin las visuales BackSight), promediando si un punto se midió
    más de una vez desde la misma estación.
    """
    out = {}
    for sid, _reg_est, regs in estaciones:
        acum = {}
        for r in regs:
            c = r.get("coordenada")
            if (r.get("tipo") == "DirectReading" and r.get("clasificacion") != "BackSight"
                    and c is not None and None not in c):
                acum.setdefault(r["nombre"], []).append(c)
        out[sid] = {n: promedio(cs) for n, cs in acum.items()}
    return out


def referencia(por_estacion, excluir=None, extra=None):
    """
    {punto: (E, N, Z)} promediando lo que midieron todas las estaciones menos
    `excluir` (un station_id), más `extra` (otros {punto: coord}, p.ej. otros
    archivos o un listado GNSS; se promedian con el resto).
    """
    acum = {}
    for sid, pts in por_estacion.items():
        if sid == excluir:
            continue
        for n, c in pts.items():
            acum.setdefault(n, []).append(c)
    for pts in extra or []:
        for n, c in pts.items():
            if c is not None and c[0] is not None and c[1] is not None:
                acum.setdefault(n, []).append(tuple(0.0 if v is None else v for v in c))
    return {n: promedio(cs) for n, cs in acum.items()}


def comunes_con_el_resto(por_estacion, station_id, extra=None):
    """
    Puntos que `station_id` midió y que también están en el resto.
    Devuelve (propios, resto, nombres_comunes).
    """
    propios = por_estacion.get(station_id, {})
    resto = referencia(por_estacion, station_id, extra)
    return propios, resto, sorted(set(propios) & set(resto))


# --- XML -----------------------------------------------------------------

def registros_de_estacion(fb, station_id):
    """(StationRecord, BackBearingRecord, punto cargado de la estación, punto cargado de la orientación)."""
    st = fb.xpath(f'StationRecord[@ID="{station_id}"]')[0]
    bbs = fb.xpath(f'BackBearingRecord[StationRecordID="{station_id}"]')
    bb = bbs[0] if bbs else None
    nombre_est = st.findtext("StationName")
    nombre_or = bb.findtext("BackSight") if bb is not None else None
    pe = fb.xpath(f'PointRecord[Name="{nombre_est}" and Grid]')
    po = fb.xpath(f'PointRecord[Name="{nombre_or}" and Grid]') if nombre_or else []
    return st, bb, (pe[0] if pe else None), (po[0] if po else None)


def leer_grid(pr):
    g = pr.find("Grid")
    return tuple(pa.maybe_float(g, k) for k in ("East", "North", "Elevation"))


def escribir_grid(pr, e, n, z):
    g = pr.find("Grid")
    for k, v in (("East", e), ("North", n), ("Elevation", z)):
        el = g.find(k)
        if el is None:
            from lxml import etree
            el = etree.SubElement(g, k)
        el.text = "" if v is None else f"{v:.4f}"


def lectura_orientacion(fb, station_id):
    """Lectura del círculo horizontal a la orientación (grados), 0 si no hay."""
    _st, bb, _pe, _po = registros_de_estacion(fb, station_id)
    if bb is None:
        return 0.0
    return pa.maybe_float(bb, "Face1HorizontalCircle") or 0.0


def otras_estaciones_que_usan(fb, station_id, nombres):
    otras = [s.findtext("StationName") for s in fb.xpath("StationRecord")
             if s.get("ID") != station_id and s.findtext("StationName") in nombres]
    otras += [b.findtext("BackSight") for b in fb.xpath("BackBearingRecord")
              if b.findtext("StationRecordID") != station_id and b.findtext("BackSight") in nombres]
    return sorted(set(otras))


def fijar_estacion(fb, station_id, E, N, Z, azimut_orientacion=None):
    """
    Reescribe en el FieldBook los puntos CARGADOS de una estación: su
    posición y su punto de orientación, de modo que el azimut
    estación → orientación sea `azimut_orientacion` (se conservan la
    distancia y el desnivel entre los dos puntos). Con
    azimut_orientacion=None la orientación se traslada junto con la
    estación (mismo azimut).

    Es la única función que toca el XML. Devuelve la lista de cambios
    [(nombre, antes, después), ...].
    """
    _st, _bb, pe, po = registros_de_estacion(fb, station_id)
    if pe is None:
        raise ValueError("La estación no es un punto cargado (PointRecord con Grid): "
                         "no hay nada que reescribir. Usá 'fijar' en las opciones.")
    if po is None and azimut_orientacion is not None:
        raise ValueError("La orientación no es un punto cargado (con Grid): "
                         "no se puede cambiar el azimut reescribiendo el XML.")
    nombres = {pe.findtext("Name")} | ({po.findtext("Name")} if po is not None else set())
    otras = otras_estaciones_que_usan(fb, station_id, nombres)
    if otras:
        warnings.warn(f"{otras} también los usan otras estaciones: se mueven para todas")

    e0, n0, z0 = leer_grid(pe)
    cambios = [(pe.findtext("Name"), (e0, n0, z0), (E, N, Z))]
    if po is not None:
        eo, no, zo = leer_grid(po)
        dz = (zo - z0) if (zo is not None and z0 is not None) else 0.0
        if azimut_orientacion is None:
            nuevo_or = (E + (eo - e0), N + (no - n0), None if Z is None else Z + dz)
        else:
            d = math.hypot(eo - e0, no - n0) or 100.0
            a = math.radians(azimut_orientacion)
            nuevo_or = (E + d * math.sin(a), N + d * math.cos(a), None if Z is None else Z + dz)
        cambios.append((po.findtext("Name"), (eo, no, zo), nuevo_or))
        escribir_grid(po, *nuevo_or)
    escribir_grid(pe, E, N, Z)
    return cambios


def vincular_por_helmert(fb, station_id, f, solo_calcular=False):
    """
    Lleva la estación al marco de destino de f(e, n, z): transforma su
    posición y su punto de orientación y los escribe con fijar_estacion.
    Devuelve (E, N, Z, azimut, cambios); con solo_calcular=True no toca el
    XML y cambios es None.
    """
    _st, _bb, pe, po = registros_de_estacion(fb, station_id)
    if pe is None or po is None:
        raise ValueError("La estación o su orientación no son puntos cargados (con Grid)")
    e, n, z = leer_grid(pe)
    E, N, Z = f(e, n, z if z is not None else 0.0)
    eo, no, zo = leer_grid(po)
    Eo, No, _ = f(eo, no, zo if zo is not None else 0.0)
    E, N, Z = float(E), float(N), float(Z)
    az = azimut((E, N), (float(Eo), float(No)))
    if solo_calcular:
        return E, N, Z, az, None
    return E, N, Z, az, fijar_estacion(fb, station_id, E, N, Z, az)


# --- resección (maqueta del notebook) --------------------------------------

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
        tr = fb.xpath(f'TargetRecord[@ID="{t}"]')
        kp, hp, _tp = pa.prisma_a_PkhTipo(tr[0]) if tr else (0, 0, None)
        if v is not None and v > 180:          # círculo derecho
            h, v = (h - 180) % 360, 360 - v
        ob = {"nombre": pr.findtext("Name"), "direccion": h, "hi": hi, "hr": hp or 0}
        if d is not None and v is not None and pr.findtext("Method") != "AngleOnly":
            ob["dh"] = math.sin(math.radians(v)) * d + (kp or 0)
            ob["dv"] = math.cos(math.radians(v)) * d
        obs.append(ob)
    return obs


def reseccion(obs, conocidos, usar_direcciones=True, usar_distancias=True,
              sigma_dir=3.0, sigma_dist=(0.002, 2e-6), iteraciones=20):
    """
    MAQUETA de ajuste planimétrico de una estación libre (ver el notebook).
      obs: observaciones_de_estacion(...)
      conocidos: {nombre: (E, N, Z)}
      sigma_dir: segundos; sigma_dist: (a [m], b [fracción])
    Devuelve dict con E, N, Z, omega (azimut del cero del círculo, grados),
    sigma0, sigma_E, sigma_N, sigma_omega (″), observaciones y residuos.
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

    E = float(np.mean([conocidos[o["nombre"]][0] for o in usadas]))
    N = float(np.mean([conocidos[o["nombre"]][1] for o in usadas]))
    o0 = usadas[0]
    P0 = conocidos[o0["nombre"]]
    if math.hypot(P0[0] - E, P0[1] - N) < 1e-6:      # un solo punto: correr el arranque
        E += 1.0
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
          for o in usadas if "dv" in o and len(conocidos[o["nombre"]]) > 2
          and conocidos[o["nombre"]][2] is not None]
    residuos = []
    for (tipo, o, _P, _s), vi in zip(filas, v):
        residuos.append({"punto": o["nombre"], "tipo": tipo,
                         "residuo": vi * 1000 if tipo == "dist" else math.degrees(vi) * 3600,
                         "unidad": "mm" if tipo == "dist" else "″"})
    return {"E": float(E), "N": float(N), "Z": float(np.mean(zs)) if zs else None,
            "omega": math.degrees(w) % 360, "sigma0": sigma0,
            "sigma_E": math.sqrt(cov[0, 0]), "sigma_N": math.sqrt(cov[1, 1]),
            "sigma_omega": math.degrees(math.sqrt(cov[2, 2])) * 3600,
            "observaciones": len(filas), "residuos": residuos}


def aplicar_reseccion(fb, station_id, resultado):
    """
    Escribe el resultado de `reseccion` en el XML: la estación en (E, N, Z) y
    la orientación con azimut = omega + lectura del círculo a la orientación.
    """
    az = (resultado["omega"] + lectura_orientacion(fb, station_id)) % 360
    _st, _bb, pe, _po = registros_de_estacion(fb, station_id)
    Z = resultado["Z"]
    if Z is None and pe is not None:
        Z = leer_grid(pe)[2]
    return az, fijar_estacion(fb, station_id, resultado["E"], resultado["N"], Z, az)


# --- direcciones sin distancia --------------------------------------------

def rayos_por_nombre(estaciones):
    """{nombre: [(salida, dirección, station_id), ...]} de las visuales AngleOnly."""
    out = {}
    for sid, _reg_est, regs in estaciones:
        for r in regs:
            if r.get("tipo") == "AngleOnly" and "salida" in r:
                s, l = np.array(r["salida"], float), np.array(r["llegada"], float)
                out.setdefault(r["nombre"], []).append((s, l - s, sid))
    return out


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
