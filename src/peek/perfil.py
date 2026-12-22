"""Perfil: o que o Peek precisa saber sobre um programa, num arquivo TOML."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .formatos import TIPOS_DE_VALOR
from .texto import normalizar

# Botão com uma destas palavras nunca é clicado em série: pede um "sim" por vez.
PERIGOSOS = (
    "excluir", "apagar", "deletar", "remover", "cancelar", "estornar", "transmitir",
    "emitir", "pagar", "transferir", "baixar", "encerrar", "enviar",
)  # fmt: skip

PASSOS = ("clicar", "teclas", "esperar", "pausar")


class PerfilInvalido(Exception):
    pass


@dataclass(frozen=True)
class AjusteCampo:
    tipo: str = ""
    formato: str = ""
    modo: str = ""
    apelidos: tuple[str, ...] = ()


@dataclass(frozen=True)
class Perfil:
    nome: str
    janela: str
    programa: str = ""
    argumentos: tuple[str, ...] = ()
    pasta: str = ""
    espera: int = 30
    passos: tuple[dict, ...] = ()
    modo: str = "direto"
    botao_salvar: str = ""
    sucesso: str = ""
    erro: str = ""
    espera_salvar: int = 10
    antes_de_cada: tuple[dict, ...] = ()
    campos: dict[str, AjusteCampo] = field(default_factory=dict)
    impressao: str = ""

    def ajuste(self, rotulo: str) -> AjusteCampo:
        return self.campos.get(normalizar(rotulo), AjusteCampo())

    @property
    def salvar_perigoso(self) -> bool:
        return bool(set(normalizar(self.botao_salvar).split()) & set(PERIGOSOS))


def pasta_de_dados() -> Path:
    if escolhida := os.environ.get("PEEK_PASTA"):
        pasta = Path(escolhida)
    elif sys.platform == "win32":
        pasta = Path(os.environ.get("APPDATA", Path.home())) / "peek"
    else:
        pasta = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "peek"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def _tabela(dados: dict, chave: str, permitidas: dict[str, type], onde: str) -> dict:
    tabela = dados.get(chave, {}) if chave else dados
    if not isinstance(tabela, dict):
        raise PerfilInvalido(f"{onde} precisa ser uma seção")
    for nome, valor in tabela.items():
        if nome not in permitidas:
            raise PerfilInvalido(f"{onde}: não conheço “{nome}”. Use: {', '.join(permitidas)}")
        if not isinstance(valor, permitidas[nome]) or (permitidas[nome] is int and isinstance(valor, bool)):
            raise PerfilInvalido(f"{onde}: “{nome}” tem o tipo errado")
    return tabela


def _passos(lista: list, onde: str) -> tuple[dict, ...]:
    for i, passo in enumerate(lista, 1):
        if not isinstance(passo, dict) or len(passo) != 1 or next(iter(passo)) not in PASSOS:
            raise PerfilInvalido(f"{onde} passo {i}: use um destes por linha: {', '.join(PASSOS)}")
        if not isinstance(next(iter(passo.values())), str):
            raise PerfilInvalido(f"{onde} passo {i}: o valor é um texto entre aspas")
    return tuple(lista)


def interpretar(conteudo: str, nome: str) -> Perfil:
    try:
        dados = tomllib.loads(conteudo)
    except tomllib.TOMLDecodeError as erro:
        raise PerfilInvalido(f"{nome}: {erro}") from None
    secoes = {"abrir": dict, "preencher": dict, "salvar": dict, "planilha": dict, "campos": dict}
    _tabela(dados, "", secoes, nome)
    abrir = _tabela(
        dados, "abrir",
        {"janela": str, "programa": str, "argumentos": list, "pasta": str, "espera": int, "passos": list},
        "[abrir]",
    )  # fmt: skip
    preencher = _tabela(dados, "preencher", {"modo": str}, "[preencher]")
    planilha = _tabela(dados, "planilha", {"antes_de_cada": list}, "[planilha]")
    salvar = _tabela(dados, "salvar", {"botao": str, "sucesso": str, "erro": str, "espera": int}, "[salvar]")

    if not abrir.get("janela", "").strip():
        raise PerfilInvalido("[abrir]: falta “janela”, um pedaço do título da janela")
    if any(not isinstance(a, str) for a in abrir.get("argumentos", [])):
        raise PerfilInvalido("[abrir]: “argumentos” é uma lista de textos")
    modos = ("direto", "teclado")
    if preencher.get("modo", "direto") not in modos:
        raise PerfilInvalido("[preencher]: “modo” é “direto” ou “teclado”")

    ajustes = {}
    for rotulo in dados.get("campos", {}):
        onde = f"[campos.“{rotulo}”]"
        c = _tabela(
            dados["campos"], rotulo, {"tipo": str, "formato": str, "modo": str, "apelidos": list}, onde
        )
        if c.get("tipo", "texto") not in TIPOS_DE_VALOR:
            raise PerfilInvalido(f"{onde}: “tipo” é um destes: {', '.join(TIPOS_DE_VALOR)}")
        if c.get("modo", "direto") not in modos:
            raise PerfilInvalido(f"{onde}: “modo” é “direto” ou “teclado”")
        if c.get("tipo") == "numero" and c.get("formato") and not c["formato"].isdigit():
            raise PerfilInvalido(f'{onde}: em número, “formato” é a quantidade de casas decimais, como "2"')
        ajustes[normalizar(rotulo)] = AjusteCampo(
            c.get("tipo", ""), c.get("formato", ""), c.get("modo", ""), tuple(map(str, c.get("apelidos", [])))
        )

    return Perfil(
        nome=nome,
        janela=abrir["janela"].strip(),
        programa=abrir.get("programa", ""),
        argumentos=tuple(abrir.get("argumentos", [])),
        pasta=abrir.get("pasta", ""),
        espera=abrir.get("espera", 30),
        passos=_passos(abrir.get("passos", []), "[abrir]"),
        modo=preencher.get("modo", "direto"),
        botao_salvar=salvar.get("botao", ""),
        sucesso=salvar.get("sucesso", ""),
        erro=salvar.get("erro", ""),
        espera_salvar=salvar.get("espera", 10),
        antes_de_cada=_passos(planilha.get("antes_de_cada", []), "[planilha]"),
        campos=ajustes,
        impressao=hashlib.sha256(conteudo.encode()).hexdigest(),
    )


def caminho(nome: str) -> Path:
    """'pedidos' é procurado na pasta de perfis; 'x/pedidos.toml' é usado como está."""
    direto = Path(nome)
    if direto.suffix == ".toml":
        return direto
    if any(c in nome for c in "/\\:") or nome.startswith("."):
        raise PerfilInvalido(f"“{nome}” não é um nome de perfil")
    return pasta_de_dados() / "perfis" / f"{nome}.toml"


def carregar(nome: str) -> Perfil:
    arquivo = caminho(nome)
    try:
        conteudo = arquivo.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise PerfilInvalido(
            f'não existe o perfil {arquivo}. Crie com: peek novo {arquivo.stem} --janela "título da janela"'
        ) from None
    return interpretar(conteudo, arquivo.stem)


# --- confiança: perfil pode abrir programa, então a primeira vez pede um "sim" ---


def _confiados() -> set[str]:
    try:
        return set(json.loads((pasta_de_dados() / "confiados.json").read_text(encoding="utf-8")))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def confiado(perfil: Perfil) -> bool:
    return not (perfil.programa or perfil.passos or perfil.antes_de_cada) or perfil.impressao in _confiados()


def confiar(perfil: Perfil) -> None:
    lista = sorted(_confiados() | {perfil.impressao})
    (pasta_de_dados() / "confiados.json").write_text(json.dumps(lista), encoding="utf-8")


# --- mapa: nomes dados a campos que o programa não identifica -------------------


def _arquivo_do_mapa(perfil: Perfil) -> Path:
    pasta = pasta_de_dados() / "mapas"
    pasta.mkdir(exist_ok=True)
    return pasta / f"{perfil.nome}.json"


def ler_mapa(perfil: Perfil) -> dict | None:
    try:
        return json.loads(_arquivo_do_mapa(perfil).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def salvar_mapa(perfil: Perfil, assinatura: str, rotulos: list[str]) -> Path:
    arquivo = _arquivo_do_mapa(perfil)
    mapa = {"assinatura": assinatura, "rotulos": rotulos}
    arquivo.write_text(json.dumps(mapa, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivo


def _aspas(texto: str) -> str:
    return json.dumps(texto, ensure_ascii=False)


def modelo(janela: str, programa: str, rotulos: list[str], botoes: list[str]) -> str:
    """Um perfil inicial, já com os campos que estão na tela, para a pessoa ajustar."""
    salvar = next((b for b in botoes if normalizar(b) in ("salvar", "gravar", "confirmar", "ok")), "")
    linhas = [
        "# Perfil do Peek. Tudo que começa com # é explicação e não faz nada.",
        "",
        "[abrir]",
        f"janela = {_aspas(janela)}  # um pedaço do título da janela que tem os campos",
        "# Se a janela não estiver aberta, abre o programa e segue os passos:",
        f"{'' if programa else '# '}programa = {_aspas(programa or 'C:/ERP/erp.exe')}",
        "# passos = [",
        '#   { pausar = "Faça o login no ERP e aperte Enter aqui" },',
        '#   { clicar = "Movimento" },',
        '#   { clicar = "Pedidos" },',
        '#   { teclas = "ctrl+n" },',
        "# ]",
        "",
        "[preencher]",
        'modo = "direto"  # troque para "teclado" se o ERP só calcula ou valida ao sair do campo',
        "",
        "[salvar]",
        f"{'' if salvar else '# '}botao = {_aspas(salvar or 'Salvar')}",
        '# sucesso = "salvo com sucesso"  # texto que aparece quando deu certo',
        '# erro = "erro"                  # texto que aparece quando deu errado',
        "",
        "# [planilha]",
        '# antes_de_cada = [{ clicar = "Novo" }]  # se o ERP pede um registro novo a cada linha',
        "",
        "# Ajuste só os campos que precisarem. Tipos: " + ", ".join(TIPOS_DE_VALOR) + ".",
    ]
    for rotulo in rotulos:
        linhas += [f"# [campos.{_aspas(rotulo)}]", '# apelidos = ["outro nome que você usa"]']
    return "\n".join(linhas) + "\n"
