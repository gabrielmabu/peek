"""Onde a pessoa está: em que programa, em que site, com que documento aberto.

Numa aula, abrir o Chrome, entrar no sistema e abrir o arquivo que acabou de baixar são passos como os outros, mesmo
quando não há clique para ver: o ícone da barra de tarefas é do Windows, e o endereço é digitado. Aqui se descobre o que
foi aberto, com que nome mostrar e como abrir de novo outro dia.
"""

from __future__ import annotations

import contextlib
import re
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit

from .. import arquivos
from ..tela import Tela
from ..texto import normalizar
from .mesa import NAVEGADORES

DE_BUSCA = {"google.com", "google.com.br", "bing.com", "duckduckgo.com", "search.yahoo.com", "br.search.yahoo.com"}
NOMES = {
    "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "brave": "Brave", "opera": "Opera",
    "excel": "Excel", "winword": "Word", "powerpnt": "PowerPoint", "outlook": "Outlook", "olk": "Outlook",
    "notepad": "Bloco de Notas", "wordpad": "WordPad", "explorer": "Explorador de Arquivos", "calc": "Calculadora",
    "calculatorapp": "Calculadora", "acrobat": "Acrobat", "acrord32": "Acrobat Reader", "soffice": "LibreOffice",
    "whatsapp": "WhatsApp",
}  # fmt: skip
# Nestes, o que está aberto é um documento, e o nome dele vem no começo do título.
DE_DOCUMENTO = {
    "excel", "winword", "powerpnt", "notepad", "wordpad", "acrobat", "acrord32", "soffice", "soffice.bin", "et", "wps",
    "foxitpdfreader", "sumatrapdf", "notepad++",
}  # fmt: skip
EM_BRANCO = re.compile(r"(pasta|livro|book|planilha|documento?|apresentacao|presentation|sem titulo|untitled) ?\d*")
# A caixa que o Office mostra antes do arquivo: “o formato e a extensão não correspondem. Deseja abrir?”.
AVISO = re.compile(r"microsoft (office|excel|word|powerpoint)")
HABILITA = {"habilitar edicao", "enable editing"}  # a faixa amarela do arquivo que veio da internet
SEPARA = re.compile(r"\s+[-–—|·•]\s+|\s*[|·•]\s*|:\s+")
COMUNS = {
    "www", "app", "web", "com", "br", "net", "org", "gov", "login", "portal", "sistema", "sistemas", "erp", "home",
}  # fmt: skip
NOVO = 5  # segundos de folga entre o relógio do disco e o da aula
PELA_METADE = {".crdownload", ".tmp", ".part", ".partial", ".download"}


@dataclass(frozen=True)
class Onde:
    programa: str  # chrome, excel
    nome: str  # Chrome, Saibweb, vendas.xlsx
    chave: str = ""  # o site, o documento ou o aplicativo: o que faz deste um lugar diferente no mesmo programa
    endereco: str = ""  # do site
    documento: str = ""  # como está no título

    def mesmo(self, outro: Onde | None) -> bool:
        return outro is not None and (self.programa, self.chave) == (outro.programa, outro.chave)


def de_quem(endereco: str) -> str:
    """O site, sem o www: “app.saibweb.com.br”. Vazio quando não é um site, como a página de nova guia."""
    try:
        partes = urlsplit(_com_esquema(endereco))
        site = (partes.hostname or "").removeprefix("www.")
        porta = f":{partes.port}" if partes.port else ""
    except ValueError:
        return ""
    e_site = (
        partes.scheme in ("http", "https") and ("." in site or site == "localhost" or porta) and " " not in endereco
    )
    return site + porta if e_site else ""


def _com_esquema(endereco: str) -> str:
    """O navegador esconde o https. Sem ele, só o que é da rede da empresa costuma ser http."""
    if "://" in endereco or re.match(r"(about|chrome|edge|file|data|javascript|view-source):", endereco):
        return endereco
    site = endereco.split("/")[0]
    da_rede = ":" in site or "." not in site or re.fullmatch(r"[\d.]+", site)
    return f"{'http' if da_rede else 'https'}://{endereco}"


def _para_abrir(endereco: str, no_login: bool) -> str:
    """Só o caminho. O que vem depois de ? pode ser um código de acesso, e a página de login é só de passagem."""
    partes = urlsplit(_com_esquema(endereco))
    return f"{partes.scheme}://{partes.netloc}{'/' if no_login else partes.path or '/'}"


def _nome_do_site(titulo: str, site: str) -> str:
    """“Saibweb - Vendas” em app.saibweb.com.br é o Saibweb. Sem nada parecido no título, vale o endereço."""
    host = site.split(":")[0]
    partes = [p for p in host.split(".") if p not in COMUNS and not p.isdigit()]
    for pedaco in (p.strip() for p in SEPARA.split(titulo)):
        junto = normalizar(pedaco).replace(" ", "")
        if junto and any(junto in p or p in junto for p in partes) and len(pedaco.split()) <= 4:
            return pedaco
    if partes:
        return max(partes, key=len).capitalize()
    comeco = SEPARA.split(titulo)[0].strip()  # na rede da empresa o endereço é um número: vale o título
    return comeco if 0 < len(comeco) <= 40 else site


def _sem_o_programa(titulo: str) -> str:
    """O nome do navegador e a contagem de abas não fazem parte do título da página."""
    limpo = re.sub(r"\s+[-–—]\s+(Google Chrome|Chromium|Mozilla Firefox|Brave|Opera|Vivaldi)$", "", titulo)
    limpo = re.sub(r"\s+[-–—]\s+Microsoft\W*Edge$", "", limpo)
    limpo = re.sub(r"\s+(and|e mais) \d+ .*$", "", limpo) if limpo != titulo else limpo
    return re.sub(r"\s+[-–—]\s+(Profile|Perfil|Pessoa|Person)\W*\w*$", "", limpo).strip()


def documento_do_titulo(titulo: str) -> str:
    """“vendas.xlsx  -  Modo de Exibição Protegido - Excel” é vendas.xlsx. Vazio se não há documento."""
    pedacos = re.split(r"\s+[-–—]\s+", titulo.strip().lstrip("*"))
    nome = re.sub(r"\s*\[[^\]]*\]$|\s*\((Somente leitura|Read-Only)\)$", "", pedacos[0]).strip()
    return nome if len(pedacos) > 1 and nome else ""


def e_aviso(titulo: str) -> bool:
    return bool(AVISO.fullmatch(normalizar(titulo)))


@lru_cache(64)
def _pela_descricao(caminho: str) -> str:
    """O nome que o fabricante deu ao programa: “SIGA Comercial”, e não siga32."""
    with contextlib.suppress(Exception):
        import win32api

        idioma, pagina = win32api.GetFileVersionInfo(caminho, r"\VarFileInfo\Translation")[0]
        dito = win32api.GetFileVersionInfo(caminho, rf"\StringFileInfo\{idioma:04x}{pagina:04x}\FileDescription")
        return " ".join((dito or "").split())[:40]
    return ""


def caminho_do_programa(pid: int) -> str:
    """O .exe de um processo. Vazio se o Windows não deixar ver."""
    if sys.platform != "win32" or not pid:
        return ""
    with contextlib.suppress(Exception):
        import win32api
        import win32process

        processo = win32api.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        try:
            return win32process.GetModuleFileNameEx(processo, 0)
        finally:
            win32api.CloseHandle(processo)
    return ""


def nome_do_programa(j: dict, programa: str) -> str:
    if programa in NOMES:
        return NOMES[programa]
    descricao = _pela_descricao(caminho_do_programa(j.get("pid") or 0))
    return descricao or PureWindowsPath(j.get("app_name") or programa).stem.capitalize()


def onde(j: dict, tela: Tela, programa: str) -> Onde | None:
    """O lugar em que a pessoa está. None enquanto não dá para saber: ela ainda está escrevendo o endereço."""
    titulo = j.get("title", "")
    if programa in NAVEGADORES:
        if tela.foco_na_barra:
            return None
        if site := de_quem(tela.site or tela.endereco):
            nome = _nome_do_site(_sem_o_programa(titulo), site)
            return Onde(programa, nome, site, _para_abrir(tela.site or tela.endereco, pede_login(tela)))
        return Onde(programa, NOMES.get(programa, programa.capitalize()))
    if programa in DE_DOCUMENTO and (documento := documento_do_titulo(titulo)):
        return Onde(programa, documento, normalizar(documento), documento=documento)
    if programa == "explorer":
        pasta = documento_do_titulo(titulo) or titulo
        return Onde(programa, pasta, normalizar(pasta), documento=pasta)
    return Onde(programa, nome_do_programa(j, programa))


def pede_login(tela: Tela) -> bool:
    """É a tela de entrar no sistema? Um campo de senha no meio de um formulário, como a do gerente, não conta."""
    escritos = [c for c in tela.campos if c.tipo in ("texto", "lista")]
    return bool(tela.secretos or tela.foco_secreto) and len(escritos) <= 3


def com_artigo(aqui: Onde) -> str:
    """“o Chrome”, “a Calculadora”, “a pasta Downloads”. Arquivo vai sem: “vendas.xlsx”."""
    if aqui.programa == "explorer":
        return f"a pasta {aqui.nome}"
    if aqui.documento:
        return aqui.nome
    primeira = normalizar(aqui.nome).split(" ")[0]
    return f"{'a' if primeira.endswith('a') and primeira not in ('sistema', 'programa') else 'o'} {aqui.nome}"


def e_busca(onde_: Onde) -> bool:
    """Página de busca ou de nova guia: só leva a outro lugar."""
    return onde_.programa in NAVEGADORES and (not onde_.endereco or onde_.chave in DE_BUSCA)


# --- o documento aberto ---


def _pastas_provaveis() -> Iterable[Path]:
    pastas = arquivos.pastas_da_pessoa()
    return [pastas[n] for n in ("Downloads", "Área de Trabalho", "Documentos") if n in pastas]


def achar_documento(nome: str, pastas: Iterable[Path] | None = None) -> Path | None:
    """O arquivo desse nome, o mais novo. O Windows pode esconder a extensão no título."""
    alvo, achados = normalizar(nome), []
    for pasta in _pastas_provaveis() if pastas is None else pastas:
        achados += [
            a
            for a in arquivos.listar(pasta)
            if not a.pasta and alvo in (normalizar(a.caminho.name), normalizar(a.caminho.stem))
        ]
    if achados:
        return max(achados, key=lambda a: a.modificado).caminho
    return _dos_recentes(nome)


def _dos_recentes(nome: str) -> Path | None:
    """O Windows guarda um atalho para cada documento aberto, onde quer que ele esteja."""
    if sys.platform != "win32":
        return None
    import os

    pasta = Path(os.environ.get("APPDATA", ""), "Microsoft/Windows/Recent")
    alvo = normalizar(nome)
    with contextlib.suppress(Exception):
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        for atalho in sorted(pasta.glob("*.lnk"), key=lambda a: -a.stat().st_mtime)[:60]:
            if alvo in (normalizar(atalho.stem), normalizar(Path(atalho.stem).stem)):
                destino = Path(win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(atalho)).TargetPath)
                if destino.is_file():
                    return destino
    return None


def pasta_da_janela(id_: str) -> Path | None:
    """A pasta aberta nessa janela do Explorador."""
    with contextlib.suppress(Exception):
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        for janela in win32com.client.Dispatch("Shell.Application").Windows():
            if f"w-{janela.HWND}" == id_:
                return Path(janela.Document.Folder.Self.Path)
    return None


def acabou_de_nascer(caminho: Path, desde: float) -> bool:
    """O arquivo foi criado depois dessa hora (do relógio de parede)? Então foi baixado ou gerado na própria aula."""
    try:
        dados = caminho.stat()
    except OSError:
        return False
    return max(dados.st_mtime, dados.st_ctime) >= desde - NOVO


def com_curinga(caminho: Path) -> str:
    """“base_vendas_20261222.xlsx” e “base_vendas (1).xlsx” viram “base_vendas*.xlsx”: outro dia, o número é outro."""
    fixo = re.split(r"[\s_.-]*\(?\d", caminho.stem)[0]
    if sum(c.isalpha() for c in fixo) < 3:  # começa por um código: só a extensão se repete
        fixo = ""
    return str(caminho.with_name(f"{fixo}*{caminho.suffix}"))


def que_servem(modelo: str) -> dict[str, float]:
    """Os arquivos que servem no modelo e a hora de cada um. Download pela metade não conta."""
    caminho = Path(modelo)
    achados = [a for a in arquivos.listar(caminho.parent) if not a.pasta and a.caminho.match(caminho.name)]
    return {str(a.caminho): a.modificado for a in achados if a.caminho.suffix.lower() not in PELA_METADE}


def esperar_novo(modelo: str, antes: dict[str, float], prazo: float, parou=lambda: False) -> Path | None:
    """Espera chegar um que não estava lá, ou que foi trocado. O da vez passada tem quase o mesmo nome, e não serve."""
    limite = time.monotonic() + prazo
    while True:
        novos = {c: hora for c, hora in que_servem(modelo).items() if hora > antes.get(c, 0.0)}
        if novos or time.monotonic() > limite or parou():
            return Path(max(novos, key=novos.get)) if novos else None
        time.sleep(0.5)
