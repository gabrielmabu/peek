"""Data que acompanha o calendário: num relatório, “de 01/12 até 22/12” costuma ser do começo do mês até hoje.

Guardar o dia 22 na lição faria o relatório de janeiro sair com o período de dezembro. Fica a regra, entre chaves:
`{hoje:%d/%m/%Y}`. Dá para ler e corrigir no arquivo da lição.
"""

from __future__ import annotations

import datetime as dt
import re

from .texto import normalizar

FORMATOS = ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y", "%d.%m.%Y", "%d%m%Y")
REGRA = re.compile(r"\{([a-z_]+):([^{}]+)\}")
COMECA = re.compile(r"\b(de|desde|inicio|inicial|comeco|a partir|data ini)\b")
ACABA = re.compile(r"\b(ate|fim|final|termino|data fim)\b")
UM_DIA = dt.timedelta(days=1)


def _mes_passado(hoje: dt.date) -> dt.date:
    """O último dia dele."""
    return hoje.replace(day=1) - UM_DIA


# nome -> (como dizer, a data). A ordem é a de quem ganha quando duas regras dão no mesmo dia.
REGRAS = {
    "hoje": ("a data de hoje", lambda h: h),
    "ontem": ("a data de ontem", lambda h: h - UM_DIA),
    "amanha": ("a data de amanhã", lambda h: h + UM_DIA),
    "comeco_do_mes": ("o primeiro dia do mês", lambda h: h.replace(day=1)),
    "fim_do_mes": ("o último dia do mês", lambda h: (h.replace(day=28) + 4 * UM_DIA).replace(day=1) - UM_DIA),
    "comeco_do_mes_passado": ("o primeiro dia do mês passado", lambda h: _mes_passado(h).replace(day=1)),
    "fim_do_mes_passado": ("o último dia do mês passado", _mes_passado),
    "comeco_do_ano": ("o primeiro dia do ano", lambda h: h.replace(month=1, day=1)),
}


def _data(valor: str) -> tuple[dt.date, str] | None:
    for formato in FORMATOS:
        try:
            achada = dt.datetime.strptime(valor.strip(), formato).date()
        except ValueError:
            continue
        if achada.strftime(formato) == valor.strip() and 2000 <= achada.year < 2100:
            return achada, formato
    return None


def e_data(valor: str) -> bool:
    return _data(valor) is not None


def reconhecer(valor: str, campo: str = "", hoje: dt.date | None = None) -> str:
    """“22/12/2026”, no dia 22, vira a regra de hoje. Vazio se não for uma data, ou se não houver regra que dê nela."""
    achada, hoje = _data(valor), hoje or dt.date.today()
    if not achada:
        return ""
    servem = [nome for nome, (_, conta) in REGRAS.items() if conta(hoje) == achada[0]]
    if not servem:
        return ""
    # No dia 1º, “de” é o começo do mês, e “até” é hoje. No último dia do mês, “até” continua sendo hoje.
    if COMECA.search(normalizar(campo)) and not ACABA.search(normalizar(campo)):
        servem.sort(key=lambda nome: not nome.startswith("comeco"))
    return f"{{{servem[0]}:{achada[1]}}}"


def preencher(valor: str, hoje: dt.date | None = None) -> str:
    """O valor de agora. O que não é regra volta como está."""
    hoje = hoje or dt.date.today()
    return REGRA.sub(lambda m: REGRAS[m[1]][1](hoje).strftime(m[2]) if m[1] in REGRAS else m[0], valor)


def dizer(valor: str) -> str:
    """Como a pessoa lê: “a data de hoje”. Vazio se não for uma regra."""
    m = REGRA.fullmatch(valor.strip())
    return REGRAS[m[1]][0] if m and m[1] in REGRAS else ""
