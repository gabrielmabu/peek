"""A atividade que a pessoa começou pelo nome: “vamos fazer uma tarefa chamada exportar base de vendas”.

Ela vai pedindo aos poucos, e cada pedido vira uma etapa na lista, com o que ele fez embaixo. A lista fica na tela até
ela fechar, e continua de um pedido para o outro. Aqui nada se repete sozinho: para isso, ela ensina a tarefa.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from ..licoes import Passo
from ..texto import normalizar

_COMECA = (
    re.compile(
        r"\b(?:tarefa|atividade|rotina|processo)\b(?:\s+\w+){0,3}?\s+"
        r"(?:chamad[ao]|que\s+se\s+chama|com\s+(?:o\s+)?nome(?:\s+de)?|de\s+nome)\W+(?P<nome>.+)",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"\b(?:come[çc]ar?|iniciar?|vamos\s+fazer)\s+(?:(?:a|uma)\s+)?(?:nova\s+)?(?:tarefa|atividade)(?:\s+de)?\W+(?P<nome>.+)",
        re.IGNORECASE | re.DOTALL,
    ),
)
# “Cria uma tarefa chamada pagar boleto” é para outro programa, como uma agenda.
_DE_OUTRO = re.compile(r"\b(?:cri[ae]|adicion|inclu|cadastr|anot|apag|exclu|procur|abr[aei]|marc|conclu)\w*\b[^.!?]*$")
# A fala transcrita vem sem pontuação: o nome acaba onde a frase começa a explicar.
_FIM_DO_NOME = re.compile(
    r"[.,;:!?“”\"\n]|\s(?:n[oa]s?\s+(?:meu|minha)|nest[ea]|ness[ea]|voc[êe]|vai|vamos|tem|abr[ae]|clica|clique|primeiro|"
    r"agora|que|a[ií]|ent[ãa]o|eu|faz)(?:\s|$)",
    re.IGNORECASE,
)
_ENFEITE = re.compile(
    r"^(?:(?:pronto|agora|ent[ãa]o|certo|beleza|ok|isso|e|a[ií])[,.]?\s+)*"
    r"(?:(?:o\s+|a\s+)?pr[óo]xim[oa]\s+(?:passo|etapa)(?:\s+[ée])?[:,]?\s+)?",
    re.IGNORECASE,
)
_DE_NOVO = re.compile(
    r"(?:(?:nao|agora|entao|vai|ta|ok) )*(?:tenta|tente|pensa|pense|repete|repita|continua|de novo|outra vez)\b.*"
)
_MOSTRA = re.compile(
    r"(?:quero ver|deixa eu ver|(?:me )?mostr[ae]|cade|quais (?:sao|foram))(?: a lista d[aeo]s?| a| as| os)? "
    r"(?:etapas|passos|atividade)(?: (?:da|dessa|desta) (?:atividade|tarefa))?"
)
_ENCERRA = re.compile(
    r"(?:pode )?(?:encerr(?:a|e|ar)|acabou|acabamos|terminamos|fim d[ae])(?: a| essa| esta)? (?:atividade|tarefa)"
)
MAIOR = 90  # letras no nome de uma etapa


def atividade_dita(texto: str) -> tuple[str, str] | None:
    """(o nome da atividade, o resto do pedido), quando a pessoa começa uma."""
    for padrao in _COMECA:
        if not (m := padrao.search(texto)) or _DE_OUTRO.search(normalizar(texto[: m.start()])):
            continue
        dito = m["nome"]
        fim = _FIM_DO_NOME.search(dito)
        nome = " ".join((dito[: fim.start()] if fim else dito).split()[:8])
        if nome:
            resto = dito[fim.start() :].lstrip(' .,;:!?“”"\n') if fim else ""
            return nome[:1].upper() + nome[1:], resto
    return None


@dataclass(frozen=True)
class Feito(Passo):
    """Uma linha da lista: o que ele fez, e o que impediu."""

    problema: str = ""

    def descrever(self) -> str:
        return f"{self.alvo}: {self.problema}" if self.problema else self.alvo


@dataclass
class Etapa:
    nome: str
    acoes: dict[str, str] = field(default_factory=dict)  # o que ele fez -> o que impediu, ou vazio
    ultima: str = ""
    acabou: bool = False
    falhou: bool = False  # o pedido deu erro, ou ela mandou parar

    @property
    def estado(self) -> str:
        if not self.acabou:
            return "agora"
        return "parou" if self.falhou or self.acoes.get(self.ultima) else "pronto"


@dataclass
class EmCurso:
    nome: str
    etapas: list[Etapa] = field(default_factory=list)

    def pedir(self, texto: str) -> None:
        """Ela pediu mais uma coisa. “Tenta de novo”, depois de não dar certo, ainda é a mesma."""
        ultima = self.etapas[-1] if self.etapas else None
        if ultima and ultima.estado == "parou" and _DE_NOVO.fullmatch(normalizar(texto)):
            ultima.acabou = ultima.falhou = False
            return
        if ultima:
            ultima.acabou = True
        nome = " ".join(_ENFEITE.sub("", texto.strip(), count=1).split()) or texto.strip()
        nome = nome[:1].upper() + nome[1:]
        self.etapas.append(Etapa(nome if len(nome) <= MAIOR else f"{nome[: MAIOR - 1].rstrip()}…"))

    def fez(self, acao: str, problema: str) -> None:
        """A mesma ação repetida é uma linha só, com o que aconteceu por último."""
        if self.etapas:
            etapa = self.etapas[-1]
            etapa.acoes.pop(acao, None)
            etapa.acoes[acao], etapa.ultima = problema, acao

    def terminar(self, falhou: bool) -> None:
        if self.etapas and not self.etapas[-1].acabou:
            self.etapas[-1].acabou, self.etapas[-1].falhou = True, falhou
        self.etapas = [e for e in self.etapas if e.acoes or e.falhou]  # sem ação nenhuma, era só conversa

    def linhas(self) -> tuple[Sequence[Passo], list[str]]:
        """Como o painel mostra: (as linhas, o estado de cada etapa)."""
        linhas: list[Passo] = []
        for e in self.etapas:
            linhas.append(Feito("feito", "", etapa=e.nome))
            linhas += [Feito("feito", acao, problema=problema) for acao, problema in e.acoes.items()]
        return linhas, [e.estado for e in self.etapas]


class Atividade:
    """A parte do Assistente que mostra a atividade no painel. Tudo aqui roda na thread da janela."""

    def _preparar_atividade(self) -> None:
        self.atividade: EmCurso | None = None
        self.atividade_escondida = False
        self.fez.connect(self._fez_na_atividade)

    def _nova_etapa(self, pedido: str) -> None:
        if comeco := atividade_dita(pedido):
            nome, pedido = comeco
            self.atividade_escondida = False
            if not self.atividade or normalizar(self.atividade.nome) != normalizar(nome):
                self.atividade = EmCurso(nome)
        if self.atividade:
            if pedido.strip():
                self.atividade.pedir(pedido)
            self._mostrar_atividade()

    def _fez_na_atividade(self, acao: str, problema: str) -> None:
        if self.atividade and self.ocupado:
            self.atividade.fez(acao, problema)
            self._mostrar_atividade()

    def _acabou_a_etapa(self, falhou: bool = False) -> None:
        if self.atividade:
            self.atividade.terminar(falhou or self._parar.is_set())
            self._mostrar_atividade()

    def _mostrar_atividade(self) -> None:
        """A aula e a tarefa ensinada usam o mesmo painel, e têm a vez."""
        if self.atividade and not self.atividade_escondida and self.painel.modo in ("", "fazendo"):
            self.painel.acompanhar(self.avatar)
            self.painel.fazer(self.atividade.nome, *self.atividade.linhas())

    def _esconder_atividade(self) -> None:
        self.atividade_escondida = True  # continua anotando: “mostra as etapas” traz de volta
        self.painel.fechar()

    def _ordem_da_atividade(self, pedido: str) -> bool:
        """“Mostra as etapas” e “encerra a atividade” são com a lista, e não com a IA."""
        dito = normalizar(pedido)
        if not self.atividade:
            return False
        if _MOSTRA.fullmatch(dito):
            self.atividade_escondida = False
            self._mostrar_atividade()
            return True
        if not self.ocupado and _ENCERRA.fullmatch(dito):
            nome, self.atividade = self.atividade.nome, None
            if self.painel.modo == "fazendo":
                self.painel.fechar()
            texto = f"Encerrei a atividade {nome}."
            self._no_fio("voce", pedido)
            self._no_fio("piko", texto)
            self.balao.mostrar(pedido, texto, 6)
            self._falar(texto)
            return True
        return False
