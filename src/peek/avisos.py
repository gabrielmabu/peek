"""Avisos combinados: numa hora, quando um texto aparece ou some numa janela, ou quando chega um arquivo.

Quem vigia é este computador, sem IA e sem custo.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .texto import normalizar

OLHAR_A_CADA = 8  # segundos entre uma leitura e outra da mesma janela
BAIXANDO = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}


class JanelaFechada(Exception):
    pass


@dataclass
class Aviso:
    recado: str
    hora: float = 0.0
    janela: str = ""  # id do sistema
    titulo: str = ""
    texto: str = ""
    sumir: bool = False
    pasta: str = ""
    codigo: str = ""
    vistos: list[str] = field(default_factory=list)  # arquivos que já estavam na pasta
    novos: dict[str, int] = field(default_factory=dict)  # arquivo que chegou -> tamanho na última olhada
    proxima: float = 0.0

    def descrever(self) -> str:
        if self.hora:
            quando = dt.datetime.fromtimestamp(self.hora)
            hoje = quando.date() == dt.date.today()
            return f"{'hoje' if hoje else f'{quando:%d/%m}'} às {quando:%H:%M}: {self.recado}"
        if self.janela:
            return f"quando “{self.texto}” {'sumir de' if self.sumir else 'aparecer em'} {self.titulo}: {self.recado}"
        return f"quando chegar um arquivo em {Path(self.pasta).name}: {self.recado}"


class Avisos:
    def __init__(
        self,
        tocar: Callable[[str], None],
        textos: Callable[[str], list[str] | None],
        arquivo: Path | None = None,
        pausado: Callable[[], bool] = lambda: False,
    ):
        """`textos` devolve o que está escrito numa janela, None se agora não dá para ler, ou JanelaFechada."""
        self.tocar, self.textos, self.arquivo, self.pausado = tocar, textos, arquivo, pausado
        self.trava = threading.RLock()
        self.fio: threading.Thread | None = None
        self.lista: list[Aviso] = []
        self.numero = 0
        if arquivo and arquivo.exists():
            with contextlib.suppress(OSError, ValueError, TypeError):
                for dados in json.loads(arquivo.read_text(encoding="utf-8")):
                    self.somar(Aviso(**dados))

    def somar(self, aviso: Aviso) -> Aviso:
        with self.trava:
            self.numero += 1
            aviso.codigo = f"v{self.numero}"
            if aviso.pasta:
                aviso.vistos = list(_arquivos(aviso.pasta))
            self.lista.append(aviso)
            self._guardar()
            if not self.fio:
                self.fio = threading.Thread(target=self._vigiar, daemon=True, name="avisos")
                self.fio.start()
        return aviso

    def tirar(self, codigo: str = "") -> int:
        """Sem código, tira todos."""
        with self.trava:
            ficam = [a for a in self.lista if codigo and a.codigo != codigo]
            tirou = len(self.lista) - len(ficam)
            self.lista = ficam
            self._guardar()
        return tirou

    def _guardar(self) -> None:
        """Só hora marcada vale depois de fechar o programa: janela e pasta são de agora."""
        if self.arquivo:
            dados = [asdict(a) for a in self.lista if a.hora]
            self.arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    def _vigiar(self) -> None:
        while True:
            time.sleep(1)
            self.conferir()

    def conferir(self, agora: float | None = None) -> None:
        agora = time.time() if agora is None else agora
        for aviso in list(self.lista):
            recado = self._chegou(aviso, agora)
            if recado and self.tirar(aviso.codigo):
                self.tocar(recado)

    def _chegou(self, a: Aviso, agora: float) -> str:
        """O que dizer, ou vazio se ainda não é hora."""
        if a.hora:
            if agora < a.hora:
                return ""
            atraso = agora - a.hora
            return a.recado if atraso < 120 else f"{a.recado} (era às {dt.datetime.fromtimestamp(a.hora):%H:%M})"
        if agora < a.proxima or self.pausado():
            return ""
        a.proxima = agora + OLHAR_A_CADA
        if a.pasta:
            return self._arquivo_novo(a, agora)
        try:
            textos = self.textos(a.janela)
        except JanelaFechada:
            return f"A janela {a.titulo} foi fechada, e parei de vigiar: {a.recado}"
        except Exception:  # programa ocupado ou travado: tenta de novo depois
            return ""
        if textos is None or tem(a.texto, textos) == a.sumir:
            return ""
        return a.recado

    @staticmethod
    def _arquivo_novo(a: Aviso, agora: float) -> str:
        """Só conta quando o tamanho para de mudar: download grande aparece na pasta antes de terminar."""
        novos = {nome: tamanho for nome, tamanho in _arquivos(a.pasta).items() if nome not in a.vistos}
        pronto = next((nome for nome, tamanho in novos.items() if a.novos.get(nome) == tamanho), "")
        a.novos = novos
        if novos:
            a.proxima = agora + 3
        return f"{a.recado} ({pronto})" if pronto else ""


def tem(texto: str, textos: list[str]) -> bool:
    procurado = normalizar(texto)
    return any(procurado in normalizar(t) for t in textos)


def _arquivos(pasta: str) -> dict[str, int]:
    achados = {}
    with contextlib.suppress(OSError):
        for p in Path(pasta).iterdir():
            with contextlib.suppress(OSError):
                if p.is_file() and p.suffix.lower() not in BAIXANDO and not p.name.startswith((".", "~$")):
                    if tamanho := p.stat().st_size:  # o Firefox reserva o nome com um arquivo vazio
                        achados[p.name] = tamanho
    return achados
