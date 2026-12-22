"""O tour em que a pessoa se apresenta: função, programas, tarefas que repete e regras.

As perguntas são fixas e não usam a IA. O que ela conta fica neste computador e vai junto do começo de cada conversa,
como o resto do que o Piko sabe dela.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass, field

from ..texto import normalizar

MAX_TAREFAS = 10
_NADA = re.compile(
    r"(?:nao(?: tem| tenho| sei| lembro)?(?: mais| nenhuma?| nada)*|nenhuma?|nada(?: mais)?|so isso|e so isso|so essas?"
    r"|pular?|por enquanto (?:nao|so isso|e so isso)|acabou|chega|proxima?)"
)
# “Só essas que eu lembro agora, depois eu vou atualizando”: acabou, e não é o nome de uma tarefa.
_FECHA = re.compile(
    r"\b(?:so (?:essas?|esses?|isso)(?= mesm| ai\b| agora| ne\b| por enquanto| mas\b| e\b| depois"
    r"| que (?:eu )?(?:me )?(?:lembr|tenho|faco|sei)|$)"
    r"|depois (?:eu )?(?:(?:vou|te|lhe|ja) )+(?:atualiz|complet|acrescent|adicion|cont|fal|pass|lembr)\w*"
    r"|depois (?:eu )?(?:atualizo|completo|acrescento|adiciono|conto|falo|lembro|vejo)\b"
    r"|nao (?:me )?lembro (?:de )?(?:mais|outra|nenhuma|agora)|por enquanto(?: (?:e|so|isso|essas?|nao))*$)"
)
_SOLTAS = set("a o e mas acho que eu eh ah hum bom entao por enquanto ai olha nao tem tenho mais ja sao".split())
VOLTA = re.compile(
    r"(?:volta|voltar|volte)(?: (?:uma|um|pra|para|a|na|ao|o|pergunta|passo|resposta|anterior|ultima|tras|atras))*"
    r"|(?:apaga|apague|apagar|desfaz|corrige|corrigir)"
    r"(?: (?:isso|essa|esse|a|o|ultima|ultimo|anterior|resposta|tarefa))*"
    r"|nao (?:era|foi|e) (?:isso|essa)(?: nao)?|(?:respondi|falei) errado"
)


@dataclass
class Rotina:
    """O que a pessoa contou do dia dela."""

    funcao: str = ""
    programas: list[str] = field(default_factory=list)
    tarefas: list[dict[str, str]] = field(default_factory=list)  # nome, onde
    regras: list[str] = field(default_factory=list)

    @classmethod
    def de(cls, dados: dict) -> Rotina:
        """Do arquivo de preferências, que a pessoa pode ter mexido à mão."""
        textos = lambda nome: [str(x) for x in dados.get(nome) or [] if str(x).strip()]  # noqa: E731
        tarefas = [t for t in dados.get("tarefas") or [] if isinstance(t, dict) and str(t.get("nome", "")).strip()]
        return cls(
            str(dados.get("funcao") or ""),
            textos("programas"),
            [{"nome": str(t["nome"]), "onde": str(t.get("onde", ""))} for t in tarefas],
            textos("regras"),
        )

    def linhas(self) -> list[str]:
        """Uma coisa por linha, na janela “O que eu sei de você”."""
        linhas = [f"Função: {self.funcao}"] if self.funcao else []
        if self.programas:
            linhas.append(f"Usa todo dia: {', '.join(self.programas)}")
        return [*linhas, *map(_da_tarefa, self.tarefas), *map(_da_regra, self.regras)]

    def texto(self) -> str:
        """Para a IA."""
        return "\n".join(self.linhas())

    def sem(self, linhas: list[str]) -> Rotina:
        """O que sobra depois que a pessoa apaga algumas linhas."""
        return Rotina(
            "" if f"Função: {self.funcao}" in linhas else self.funcao,
            [] if any(x.startswith("Usa todo dia: ") for x in linhas) else self.programas,
            [t for t in self.tarefas if _da_tarefa(t) not in linhas],
            [r for r in self.regras if _da_regra(r) not in linhas],
        )


def _da_tarefa(t: dict[str, str]) -> str:
    return f"Tarefa que repete: {t['nome']}" + (f" ({t['onde']})" if t["onde"] else "")


def _da_regra(r: str) -> str:
    return f"Regra: {r}"


class Tour:
    """Uma pergunta por vez. `pergunta` é a da vez, e `responder` passa para a seguinte."""

    def __init__(self, rotina: Rotina | None = None):
        self.rotina = rotina or Rotina()
        self.etapa = "funcao"
        self.antes: list[tuple[str, Rotina]] = []  # como estava antes de cada resposta, para poder voltar

    @property
    def acabou(self) -> bool:
        return self.etapa == "fim"

    @property
    def pergunta(self) -> tuple[str, str]:
        """(o que perguntar, um exemplo para a caixa de resposta)."""
        tarefas = self.rotina.tarefas
        if self.etapa == "onde":
            return f"Em que programa você faz isso, e com que frequência? ({tarefas[-1]['nome']})", "no ERP, todo dia"
        return {
            "funcao": ("Qual é a sua função na empresa?", "coordeno a parte comercial"),
            "programas": (
                "Quais programas e sites você usa todo dia? Pode separar com vírgula.",
                "ERP, Excel, WhatsApp",
            ),
            "tarefa": ("Que tarefa você mais repete? Fale como falaria para um colega.", "lançar pedido dos clientes"),
            "outra": ("Tem mais alguma tarefa que você repete? Se não, responda “não”.", "conferir o estoque, ou não"),
            "regra": (
                "Tem alguma regra que eu deva seguir sempre? Se não, responda “não”.",
                "cliente novo é sempre à vista, ou não",
            ),
            "fim": ("", ""),
        }[self.etapa]

    @property
    def quanto(self) -> str:
        """Em que ponto está, para a pessoa saber que não é longo."""
        partes = {"funcao": 1, "programas": 2, "tarefa": 3, "onde": 3, "outra": 3, "regra": 4}
        return f"{partes[self.etapa]} de 4" if self.etapa in partes else ""

    def voltar(self) -> bool:
        """Apaga a última resposta e pergunta de novo. Falso se ainda não houve nenhuma."""
        if not self.antes:
            return False
        self.etapa, self.rotina = self.antes.pop()
        return True

    def responder(self, resposta: str) -> None:
        self.antes.append((self.etapa, deepcopy(self.rotina)))
        limpo = " ".join(resposta.split()).strip(" .,")[:200]
        nada = not limpo or bool(_NADA.fullmatch(normalizar(limpo)))
        if not nada and self.etapa in ("tarefa", "outra", "regra"):
            limpo = _antes_de_fechar(limpo)
            nada = not limpo
        if self.etapa == "funcao":
            self.rotina.funcao = "" if nada else limpo
            self.etapa = "programas"
        elif self.etapa == "programas":
            partes = [] if nada else re.split(r"\s*(?:[,;\n]| e )\s*", limpo)
            self.rotina.programas = [p for p in partes if p][:20]
            self.etapa = "tarefa"
        elif self.etapa in ("tarefa", "outra"):
            if nada:
                self.etapa = "regra"
                return
            iguais = [t for t in self.rotina.tarefas if normalizar(t["nome"]) == normalizar(limpo)]
            self.rotina.tarefas = [t for t in self.rotina.tarefas if t not in iguais]
            self.rotina.tarefas.append(iguais[0] if iguais else {"nome": limpo, "onde": ""})
            self.etapa = "onde"
        elif self.etapa == "onde":
            self.rotina.tarefas[-1]["onde"] = "" if nada else limpo
            self.etapa = "outra" if len(self.rotina.tarefas) < MAX_TAREFAS else "regra"
        elif self.etapa == "regra":
            if not nada:
                self.rotina.regras = list(dict.fromkeys([*self.rotina.regras, limpo]))[-20:]
            self.etapa = "fim"


def _antes_de_fechar(texto: str) -> str:
    """“Conferir o estoque, e por enquanto é só isso” -> “Conferir o estoque”. Vazio se a frase só encerra o assunto."""
    fecha = _FECHA.search(normalizar(texto))
    if not fecha:
        return texto
    sobra = fecha.string[: fecha.start()].split()
    while sobra and sobra[-1] in _SOLTAS:
        sobra.pop()
    if not set(sobra) - _SOLTAS:
        return ""
    palavras = texto.split()
    while palavras and normalizar(" ".join(palavras)) != " ".join(sobra):
        palavras.pop()  # volta ao que a pessoa disse, com acento
    return " ".join(palavras).strip(" .,") or " ".join(sobra)
