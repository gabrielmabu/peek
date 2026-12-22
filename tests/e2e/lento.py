"""Roda outro teste como num computador lento, em que cada leitura da tela demora mais.

Uso: ATRASO=1.5 python tests/e2e/lento.py tests/e2e/ensinar_windows.py
"""

import os
import runpy
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
from piko.mao import Mao  # noqa: E402

de_verdade, atraso = Mao.arvore, float(os.environ["ATRASO"])


def arvore(self, *partes, **resto):
    lida = de_verdade(self, *partes, **resto)
    time.sleep(atraso)
    return lida


Mao.arvore = arvore
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
