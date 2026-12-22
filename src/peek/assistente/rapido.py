"""Comandos que não precisam de IA: rodam na hora, sem custo e sem internet.

Só valem quando a frase inteira é o comando. "Abre o Excel e soma a coluna B"
vai para a IA.
"""

from __future__ import annotations

import re

from ..texto import normalizar
from .ferramentas import PROGRAMAS
from .receitas import SITES

_ENFEITE = re.compile(r"^(por favor|agora|entao|ai|e|a|o) |( por favor| pra mim| para mim| ai| agora)$")

_REGRAS: list[tuple[str, str, str]] = [
    (r"(rola|role|rolar|desce|desca|descer)( mais)?( um pouco)?( (a |na )?(tela|pagina))?( (pra|para) baixo)?( mais)?", "rolar", "baixo"),
    (r"(sobe|suba|subir)( mais)?( um pouco)?( (a |na )?(tela|pagina))?( mais)?", "rolar", "cima"),
    (r"(rola|role|rolar)( (a |na )?(tela|pagina))?( mais)?( (pra|para) cima)( mais)?", "rolar", "cima"),
    (r"(vai|desce|rola)( la)? (pro|para o|ate o|ao) (fim|final)( da (tela|pagina))?", "teclas", "ctrl+end"),
    (r"(vai|sobe|volta)( la)? (pro|para o|ate o|ao) (topo|comeco|inicio)( da (tela|pagina))?", "teclas", "ctrl+home"),
    (r"(minimiza|minimize|minimizar)( (a|essa|esta) (janela|tela))?", "janela", "minimizar"),
    (r"(maximiza|maximize|maximizar)( (a|essa|esta) (janela|tela))?", "janela", "maximizar"),
    (r"(poe|coloca|joga)( (a|essa) janela)? (na|pra|para a) (esquerda)", "janela", "metade_esquerda"),
    (r"(poe|coloca|joga)( (a|essa) janela)? (na|pra|para a) (direita)", "janela", "metade_direita"),
    (r"(aumenta|aumente|sobe) o (volume|som)( mais)?( um pouco)?", "volume", "aumentar"),
    (r"(abaixa|abaixe|baixa|diminui|diminua) o (volume|som)( mais)?( um pouco)?", "volume", "abaixar"),
    (r"(tira|corta|desliga|liga|volta) o som|muta|mudo", "volume", "mudo"),
    (r"(desfaz|desfaca|desfazer)( isso)?", "teclas", "ctrl+z"),
    (r"(desfaz|desfaca|volta)( a| os)? (ultima )?(arrumacao|organizacao|arquivos)", "arrumacao", ""),
    (r"que horas sao|que hora e|me diz as horas", "hora", ""),
    (r"que dia (e|e hoje|sera|sera hoje)|qual a data( de hoje)?|que data e hoje", "data", ""),
    (r"(dorme|durma|pode dormir|vai dormir|para de ouvir|pare de ouvir|desliga o microfone)", "dormir", ""),
    (r"(limpa|apaga|tira)( os| o| esses| esse)? (desenhos?|rabiscos?|marcacoes|circulo)", "limpar", ""),
    (r"(faz|mostra|me mostra)( a| uma)? (demonstracao|apresentacao)|se apresenta|(o )?que voce (faz|sabe fazer)", "tour", ""),
]  # fmt: skip
REGRAS = [(re.compile(p), acao, valor) for p, acao, valor in _REGRAS]
_ABRIR = re.compile(r"(abre|abra|abrir|inicia|liga)( o| a| os| as| meu| minha)? (.+)")


def interpretar(texto: str) -> tuple[str, str] | None:
    limpo = normalizar(texto)
    while (menor := _ENFEITE.sub("", limpo).strip()) != limpo:
        limpo = menor
    for padrao, acao, valor in REGRAS:
        if padrao.fullmatch(limpo):
            return acao, valor
    if (m := _ABRIR.fullmatch(limpo)) and (m[3] in PROGRAMAS or m[3] in SITES):
        return "abrir", m[3]
    return None
