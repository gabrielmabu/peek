"""De quem é a vez de aparecer na tela.

O aplicativo do Claude abre um Piko para cada conversa, e o programa também pode estar aberto. Todos funcionam,
mas só um mascote aparece: o que está trabalhando. A vez fica num arquivo, com o número do processo de quem a tem.
"""

from __future__ import annotations

import contextlib
import os
import time
from pathlib import Path

from ..perfil import pasta_de_dados

VALE = 60  # segundos sem trabalhar, e a vez acaba


class Vez:
    def __init__(self, arquivo: Path | None = None, eu: int | None = None):
        self.arquivo = arquivo or pasta_de_dados() / "mascote.vez"
        self.eu = str(eu or os.getpid())

    def pegar(self) -> None:
        with contextlib.suppress(OSError):  # sem o arquivo, no pior caso aparecem dois
            self.arquivo.write_text(self.eu, encoding="utf-8")

    def de_quem(self) -> str:
        """O processo que tem a vez. Vazio quando ninguém trabalhou há pouco."""
        try:
            idade = time.time() - self.arquivo.stat().st_mtime
            return self.arquivo.read_text(encoding="utf-8").strip() if idade < VALE else ""
        except OSError:
            return ""

    def minha(self) -> bool:
        return self.de_quem() == self.eu

    def de_outro(self) -> bool:
        return self.de_quem() not in ("", self.eu)

    def largar(self) -> None:
        if self.minha():
            with contextlib.suppress(OSError):
                self.arquivo.unlink()
