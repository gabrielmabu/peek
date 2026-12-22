"""Ctrl+Alt+Espaço chama o Peek de qualquer programa. Esc duas vezes manda parar."""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable

from ..teclado import esc_apertado


def escutar_atalho(chamou: Callable[[], None]) -> bool:
    """Registra o atalho no Windows. Devolve False se não der, por exemplo se outro programa já usa."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    pronto, deu_certo = threading.Event(), []

    def fio() -> None:
        u = ctypes.windll.user32
        # MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, barra de espaço
        ok = bool(u.RegisterHotKey(None, 1, 0x2 | 0x1 | 0x4000, 0x20))
        deu_certo.append(ok)
        pronto.set()
        mensagem = wintypes.MSG()
        while ok and u.GetMessageW(ctypes.byref(mensagem), None, 0, 0) > 0:
            if mensagem.message == 0x0312:  # WM_HOTKEY
                chamou()

    threading.Thread(target=fio, daemon=True, name="atalho").start()
    pronto.wait(2)
    return bool(deu_certo and deu_certo[0])


class DoisEsc:
    """Percebe Esc apertado duas vezes em um segundo, sem tirar a tecla de ninguém."""

    def __init__(self, ler: Callable[[], bool] = esc_apertado, relogio: Callable[[], float] = time.monotonic):
        self.ler, self.relogio = ler, relogio
        self.antes = False
        self.ultimo = -10.0

    def olhar(self) -> bool:
        agora = self.ler()
        apertou, self.antes = agora and not self.antes, agora
        if not apertou:
            return False
        dois = self.relogio() - self.ultimo <= 1.0
        self.ultimo = -10.0 if dois else self.relogio()
        return dois
