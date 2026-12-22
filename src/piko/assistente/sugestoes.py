"""Percebe o que a pessoa repete e oferece ajuda. Só funciona se ela ligar.

Guarda apenas nomes de botão, de menu e de janela, na memória e por poucas horas. Nada disso vai para a IA nem para o
disco, e o que ela digita não passa por aqui. Gerenciador de senha e banco ficam de fora.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from ..teclado import Gesto, espiar
from ..texto import normalizar

VEZES = 3  # quantas repetições até oferecer
MENOR, MAIOR = 3, 12  # tamanho da sequência, em passos
MEMORIA = 3 * 3600  # segundos
INTERVALO = 20 * 60  # entre uma sugestão e outra
DE_NOVO = 6 * 3600  # para repetir a mesma
RECUSAS = 2  # depois disso, não oferece mais aquela
INTERESSA = {"button", "menuitem", "tab"}
SEM_INTERESSE = {"enter", "esc", "delete", "insert", "ctrl+c", "ctrl+v", "ctrl+x", "ctrl+a", "ctrl+z", "ctrl+y"}

Passo = tuple[str, str, str]  # programa, janela, o que foi acionado


@dataclass(frozen=True)
class Sugestao:
    """O que oferecer. `chave` identifica o assunto, para não insistir."""

    tipo: str  # repetiu, sei_fazer ou quero_aprender
    chave: str
    texto: str
    nome: str = ""  # da tarefa, quando já tem um
    passos: tuple[str, ...] = ()


class Repeticoes:
    """Acha a mesma sequência de passos feita várias vezes."""

    def __init__(self, vezes: int = VEZES):
        self.vezes = vezes
        self.passos: list[tuple[float, Passo]] = []

    def somar(self, passo: Passo, hora: float) -> tuple[Passo, ...]:
        """A sequência que acabou de se completar pela terceira vez, ou vazio."""
        self.passos = [(h, p) for h, p in self.passos if hora - h < MEMORIA][-400:]
        self.passos.append((hora, passo))
        feitos = [p for _, p in self.passos]
        for tamanho in range(min(MAIOR, len(feitos) // self.vezes), MENOR - 1, -1):
            fim = feitos[-tamanho:]
            if len(set(fim)) >= MENOR and _quantas(feitos, fim) >= self.vezes and not _e_repeticao_de_menor(fim):
                return tuple(fim)
        return ()

    def esquecer(self) -> None:
        self.passos.clear()


def _quantas(feitos: Sequence[Passo], trecho: Sequence[Passo]) -> int:
    """Quantas vezes o trecho aparece, sem uma vez em cima da outra."""
    vezes, i, n = 0, len(feitos), len(trecho)
    while i >= n:
        if list(feitos[i - n : i]) == list(trecho):
            vezes, i = vezes + 1, i - n
        else:
            i -= 1
    return vezes


def _e_repeticao_de_menor(trecho: Sequence[Passo]) -> bool:
    n = len(trecho)
    return any(n % t == 0 and list(trecho) == list(trecho[:t]) * (n // t) for t in range(1, n // 2 + 1))


@dataclass
class BomSenso:
    """Quando dá para falar sem atrapalhar."""

    recusadas: dict[str, int] = field(default_factory=dict)
    ultima: float = -INTERVALO
    feitas: dict[str, float] = field(default_factory=dict)

    def pode(self, s: Sugestao, agora: float) -> bool:
        if self.recusadas.get(s.chave, 0) >= RECUSAS or agora - self.ultima < INTERVALO:
            return False
        return agora - self.feitas.get(s.chave, -DE_NOVO) >= DE_NOVO

    def fez(self, s: Sugestao, agora: float) -> None:
        self.ultima = self.feitas[s.chave] = agora

    def recusou(self, s: Sugestao) -> None:
        self.recusadas[s.chave] = self.recusadas.get(s.chave, 0) + 1


class Observador:
    """Olha os cliques em segundo plano e chama `sugerir` quando percebe algo útil."""

    def __init__(
        self,
        mao,
        pode_olhar: Callable[[dict], bool],
        licoes,
        tarefas: Callable[[], list[dict]],
        sugerir: Callable[[Sugestao], None],
        ocupado: Callable[[], bool],
        senso: BomSenso | None = None,
        espiar: Callable[[threading.Event, Callable[[Gesto], None]], None] = espiar,
    ):
        self.mao, self.pode_olhar, self.licoes, self.tarefas = mao, pode_olhar, licoes, tarefas
        self.sugerir, self.ocupado, self.senso, self.espiar = sugerir, ocupado, senso or BomSenso(), espiar
        self.repeticoes = Repeticoes()
        self.parar: threading.Event | None = None
        self.fila: queue.Queue[Gesto] = queue.Queue(maxsize=200)
        self.janelas: dict[str, tuple[float, dict | None]] = {}
        self.ultima: dict | None = None  # a janela do último gesto, se puder ser olhada

    @property
    def ligado(self) -> bool:
        return self.parar is not None

    def ligar(self) -> None:
        if self.ligado:
            return
        self.parar = threading.Event()
        for alvo, args in ((self.espiar, (self.parar, self._chegou)), (self._olhar, (self.parar,))):
            threading.Thread(target=alvo, args=args, daemon=True, name="observador").start()

    def desligar(self) -> None:
        if self.parar:
            self.parar.set()
            self.parar = None

    def _chegou(self, gesto: Gesto) -> None:
        if (
            gesto.tipo in ("clique", "teclas") and not self.ocupado()
        ):  # o que o próprio Piko clica não é hábito da pessoa
            try:
                self.fila.put_nowait(gesto)
            except queue.Full:
                pass

    def _olhar(self, parar: threading.Event) -> None:
        while not parar.is_set():
            try:
                gesto = self.fila.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                if s := self.notar(gesto, time.monotonic()):
                    self.sugerir(s)
            except Exception:  # é só uma gentileza: nunca pode atrapalhar
                logging.getLogger("piko").exception("sugestão")

    def _janela(self, id_: str, agora: float) -> dict | None:
        quando, j = self.janelas.get(id_, (-60.0, None))
        if agora - quando > 5:
            j = next((j for j in self.mao.janelas() if j["id"] == id_), None)
            self.janelas = {k: v for k, v in self.janelas.items() if agora - v[0] < 60} | {id_: (agora, j)}
        return j

    def notar(self, g: Gesto, agora: float) -> Sugestao | None:
        """O que vale a pena oferecer depois deste gesto."""
        j = self._janela(g.janela, agora)
        if (not j or not j.get("title")) and g.papel == "menuitem":
            # O menu aberto é uma janelinha sem título, que some com o clique: o passo é da janela de onde ele saiu.
            j = self.ultima if self.ultima and g.pid == self.ultima.get("pid", 0) else None
        self.ultima = j if j and self.pode_olhar(j) else None
        if not self.ultima:
            return None
        alvo = g.teclas if g.tipo == "teclas" else g.nome
        if g.tipo == "teclas" and g.teclas in SEM_INTERESSE or g.tipo == "clique" and g.papel not in INTERESSA:
            alvo = ""
        achadas = []
        if alvo:
            from ..licoes import generalizar  # o título traz número e nome de cliente

            passo = (normalizar(j.get("app_name", "")), generalizar(j.get("title", "")), " ".join(alvo.split())[:60])
            if repetida := self.repeticoes.somar(passo, agora):
                achadas.append(self._repetiu(repetida))
        achadas += self._do_programa(j)
        for s in achadas:
            if self.senso.pode(s, agora):
                self.senso.fez(s, agora)
                return s
        return None

    def _repetiu(self, passos: tuple[Passo, ...]) -> Sugestao:
        nomes = tuple(p[2] for p in passos)
        chave = "repetiu:" + "|".join(normalizar(n) for n in sorted(set(nomes)))
        texto = f"Vi você repetir {VEZES} vezes a mesma sequência. Quer me ensinar? Na próxima eu faço."
        return Sugestao("repetiu", chave, texto, passos=nomes)

    def _do_programa(self, j: dict) -> list[Sugestao]:
        """Ela abriu um programa em que há uma tarefa ensinada, ou uma que ela contou no tour e ainda não ensinou."""
        from ..licoes import mesma_janela, parecidas

        titulo, programa = j.get("title", ""), normalizar(j.get("app_name", "")).removesuffix(" exe")
        saida = []
        sabe = [x for x in self.licoes.lista if x.tipo == "como"]
        for x in sabe:
            if x.programa == programa and mesma_janela(x.janela, titulo):
                texto = f"Eu já sei {x.nome}. Se quiser, é só pedir que eu faço."
                saida.append(Sugestao("sei_fazer", f"sei:{normalizar(x.nome)}", texto, x.nome))
        for t in self.tarefas():
            onde = {p for p in normalizar(t.get("onde", "")).split() if len(p) > 2}
            aqui = set(normalizar(f"{titulo} {programa}").split())
            if onde & aqui and not any(parecidas(x.nome, t["nome"]) >= 0.6 for x in sabe):
                texto = f"Você me contou que repete “{t['nome']}” aqui. Quer me ensinar? É só fazer uma vez."
                saida.append(Sugestao("quero_aprender", f"aprender:{normalizar(t['nome'])}", texto, t["nome"]))
        return saida
