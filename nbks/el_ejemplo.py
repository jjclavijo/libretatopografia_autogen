import marimo

__generated_with = "0.24.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import pandas as pd
    import numpy as np

    return np, pd


@app.cell
def _(pd):
    valores = pd.read_excel('../data/Inter_plano_direcc.xlsx').values
    return (valores,)


@app.cell
def _(np, valores):
    plano_idx = np.where(valores[:,0] == 'Plano')[0][0]
    dir_idx = np.where(valores[:,0] == 'Direcciones')[0][0]
    vdir_idx = np.where(valores[:,0] == 'Vectores Directores Direcciones')[0][0]
    vdir_idx = np.where(valores[:,0] == 'VDD Unitarios')[0][0]
    return dir_idx, plano_idx


@app.cell
def _(dir_idx, pd, plano_idx, valores):
    base = pd.DataFrame(valores[1:plano_idx,:3],columns=valores[0,:3])

    plano = pd.DataFrame(valores[plano_idx+2:dir_idx,:3],columns=valores[plano_idx+1,:3])

    base = pd.DataFrame(valores[1:plano_idx,:3],columns=valores[0,:3])

    plano = pd.DataFrame(valores[plano_idx+2:dir_idx,:3],columns=valores[plano_idx+1,:3])
    return (plano,)


@app.cell
def _(np, plano):
    _A = plano.values.astype(float)

    U,S,Vh = np.linalg.svd(_A)

    _A @ Vh[-1]
    return


@app.cell
def _(plano):
    plano.values
    return


@app.cell
def _():
    return


if __name__ == "__main__":
    app.run()
