"""O tour em que a pessoa se apresenta: função, programas, tarefas que repete e regras.

As perguntas são fixas e não usam a IA. O que ela conta fica neste computador e vai junto do começo de cada conversa,
como o resto do que o Piko sabe dela.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..texto import normalizar

MAX_TAREFAS = 10
_NADA = re.compile(
    r"(?:nao(?: tem| tenho| sei| lembro)?(?: mais| nenhuma?| nada)*|nenhuma?|nada(?: mais)?|so isso|e so isso|so essas?"
    r"|pular?|por enquanto (?:nao|so isso|e so isso)|acabou|chega|proxima?)"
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

    def texto(self) -> str:
        """Para a IA e para a janela “O que eu sei de você”."""
        linhas = [f"Função: {self.funcao}"] if self.funcao else []
        if self.programas:
            linhas.append(f"Usa todo dia: {', '.join(self.programas)}")
        linhas += [f"Tarefa que repete: {t['nome']}" + (f" ({t['onde']})" if t["onde"] else "") for t in self.tarefas]
        linhas += [f"Regra: {r}" for r in self.regras]
        return "\n".join(linhas)


class Tour:
    """Uma pergunta por vez. `pergunta` é a da vez, e `responder` passa para a seguinte."""

    def __init__(self, rotina: Rotina | None = None):
        self.rotina = rotina or Rotina()
        self.etapa = "funcao"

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

    def responder(self, resposta: str) -> None:
        limpo = " ".join(resposta.split()).strip(" .")[:200]
        nada = not limpo or bool(_NADA.fullmatch(normalizar(limpo)))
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
