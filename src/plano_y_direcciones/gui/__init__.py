"""
GUI web fina sobre la librería: `uv run toposerver`.

Ver servidor.py (HTTP, biblioteca estándar) y sesion.py (estado y lógica).
"""


def main(argv=None):
    from .servidor import main as _main
    _main(argv)
