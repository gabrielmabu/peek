"""Quem está em cena: um mascote por vez na tela.

O aplicativo do Claude abre um Piko para cada conversa, e o programa também pode estar aberto. Todos funcionam, mas só
aparece o que está trabalhando.

O recado fica na memória do Windows, e não num arquivo: o Claude guarda à parte os arquivos de quem ele abre, e o Piko
aberto pela pessoa não os veria.
"""

from __future__ import annotations

import mmap
import os
import struct
import sys
import time

from ..perfil import pasta_de_dados

VALE = 60  # segundos sem trabalhar, e ele sai de cena
RECADO = struct.Struct("<qd")  # o processo e a hora


def _memoria() -> mmap.mmap:
    """A mesma para todos os Pikos desta pessoa. Se não der, uma só dele: no pior caso, aparecem dois."""
    try:
        if sys.platform == "win32":
            return mmap.mmap(-1, RECADO.size, tagname="Local\\piko-palco")
        with (pasta_de_dados() / "palco").open("a+b") as arquivo:
            arquivo.truncate(RECADO.size)
            return mmap.mmap(arquivo.fileno(), RECADO.size)
    except OSError:
        return mmap.mmap(-1, RECADO.size)


class Palco:
    def __init__(self, memoria: mmap.mmap | None = None, eu: int = 0):
        self.memoria = _memoria() if memoria is None else memoria
        self.eu = eu or os.getpid()

    def entrar(self) -> None:
        self.memoria[:] = RECADO.pack(self.eu, time.monotonic())

    def em_cena(self) -> int:
        """O processo de quem está em cena. Zero quando ninguém trabalhou há pouco."""
        quem, quando = RECADO.unpack(self.memoria[:])
        return quem if 0 <= time.monotonic() - quando < VALE else 0

    def sou_eu(self) -> bool:
        return self.em_cena() == self.eu

    def ha_outro(self) -> bool:
        return self.em_cena() not in (0, self.eu)

    def sair(self) -> None:
        if self.sou_eu():
            self.memoria[:] = bytes(RECADO.size)
