"""Um atalho chama o Piqui de qualquer programa. Esc duas vezes manda parar."""

from __future__ import annotations

import sys
import threading
import time
from collections.abc import Callable

from ..teclado import esc_apertado

# Ctrl+Alt+Espaço vem por último: o aplicativo do Claude costuma usar.
CANDIDATOS = (("Ctrl+Alt+P", 0x50), ("Ctrl+Alt+J", 0x4A), ("Ctrl+Alt+Espaço", 0x20))


def escutar_atalho(chamou: Callable[[], None]) -> str:
    """Registra no Windows o primeiro atalho livre e devolve o nome dele, ou "" se nenhum der."""
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes

    pronto, deu_certo = threading.Event(), []

    def fio() -> None:
        u = ctypes.windll.user32
        # MOD_CONTROL | MOD_ALT | MOD_NOREPEAT
        ok = next((n for n, tecla in CANDIDATOS if u.RegisterHotKey(None, 1, 0x2 | 0x1 | 0x4000, tecla)), "")
        deu_certo.append(ok)
        pronto.set()
        mensagem = wintypes.MSG()
        while ok and u.GetMessageW(ctypes.byref(mensagem), None, 0, 0) > 0:
            if mensagem.message == 0x0312:  # WM_HOTKEY
                chamou()

    threading.Thread(target=fio, daemon=True, name="atalho").start()
    pronto.wait(2)
    return deu_certo[0] if deu_certo else ""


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
