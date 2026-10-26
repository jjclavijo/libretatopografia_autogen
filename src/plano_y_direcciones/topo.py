import numpy as np

def calcular_Obs(hz: float, vz: float, dist: float, pK: float=0, azol: float=0):

    # si circulo derecha
    if vz > np.pi:
        hz = (hz - np.pi) % (2 * np.pi)
        vz = (2 * np.pi) - vz

    az = hz + azol

    sH = np.sin(az)
    cH = np.cos(az)

    sV = np.sin(vz)
    cV = np.cos(vz)

    ΔH = sV*dist+pK

    ΔE = sH*ΔH
    ΔN = cH*ΔH
    ΔZ = cV*dist

    return ΔE,ΔN,ΔZ

def calcular_desde_direccion(base,paso,normal,azol):
    paso_basico = paso-base
    
    nivel = paso_basico @ normal

    def direccion_a_punto(hz,vz):

        unitario = calcular_Obs(hz, vz, 1, azol=azol )

        unidad_nivel = unitario @ normal

        escala = nivel / unidad_nivel

        return base + unitario * escala

    return direccion_a_punto

def calcular_desde_unitario(base,paso,normal):
    paso_basico = paso-base
    
    nivel = paso_basico @ normal

    def direccion_a_punto(unitario):

        unidad_nivel = unitario @ normal

        escala = nivel / unidad_nivel

        return base + unitario * escala

    return direccion_a_punto
