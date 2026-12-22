"""Acha o programa pelo nome que a pessoa usa: o mesmo da área de trabalho e do menu Iniciar."""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from .texto import normalizar

EXTENSOES = {".lnk", ".url", ".appref-ms"}
FORA = re.compile(r"\b(desinstalar|uninstall|remover|remove|reparar|repair)\b")
SOBRAM = {"o", "a", "os", "as", "de", "do", "da", "meu", "minha", "programa", "aplicativo", "app"}


def _pastas() -> tuple[list[Path], list[Path]]:
    """(áreas de trabalho, menus). A empresa pode ter mudado a área de trabalho para o OneDrive ou para a rede."""
    import winreg

    mesas = [Path(os.environ.get("PUBLIC", r"C:\Users\Public"), "Desktop")]
    caminho = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, caminho) as chave:
        mesas.insert(0, Path(os.path.expandvars(winreg.QueryValueEx(chave, "Desktop")[0])))
    menus = [Path(os.environ[v], "Microsoft/Windows/Start Menu/Programs") for v in ("APPDATA", "PROGRAMDATA")]
    return mesas, menus


def dos_arquivos(mesas: list[Path], menus: list[Path]) -> dict[str, str]:
    """Nome do atalho e caminho. A área de trabalho ganha: é onde costuma ficar o sistema da empresa."""
    achados: dict[str, str] = {}
    for pasta, busca in [*((p, "*") for p in mesas), *((p, "**/*") for p in menus)]:
        with contextlib.suppress(OSError):
            for arquivo in sorted(pasta.glob(busca)):
                if arquivo.suffix.lower() in EXTENSOES and not FORA.search(normalizar(arquivo.stem)):
                    achados.setdefault(arquivo.stem, str(arquivo))
    return achados


def _da_loja() -> dict[str, str]:
    """Programa instalado pela loja não tem arquivo de atalho, mas o Windows sabe listar."""
    comando = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
    try:
        saida = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", comando],
            capture_output=True,
            timeout=15,
            creationflags=0x08000000,  # sem janela preta
        ).stdout
        lista = json.loads(saida.decode("utf-8", "replace") or "[]")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return {}
    lista = lista if isinstance(lista, list) else [lista]
    return {a["Name"]: rf"shell:AppsFolder\{a['AppID']}" for a in lista if not FORA.search(normalizar(a["Name"]))}


def escolher(nome: str, atalhos: dict[str, str], exato: bool = False) -> dict[str, str]:
    """Os atalhos que servem para esse nome. Mais de um só quando não dá para saber qual."""
    pedido = normalizar(nome)
    iguais = {n: c for n, c in atalhos.items() if normalizar(n) == pedido}
    palavras = set(pedido.split()) - SOBRAM
    if not iguais and not exato and palavras:
        iguais = {n: c for n, c in atalhos.items() if palavras == set(normalizar(n).split()) - SOBRAM}
        iguais = iguais or {n: c for n, c in atalhos.items() if palavras <= set(normalizar(n).split())}
    return iguais


def achar(nome: str, exato: bool = False) -> dict[str, str]:
    if sys.platform != "win32":
        return {}
    for fonte in (lambda: dos_arquivos(*_pastas()), _da_loja):
        if servem := escolher(nome, fonte(), exato):
            return servem
    return {}


def endereco_do_site(caminho: str) -> str:
    """Atalho de site guarda o endereço em texto."""
    if not caminho.lower().endswith(".url"):
        return ""
    with contextlib.suppress(OSError):
        texto = Path(caminho).read_text(encoding="utf-8", errors="replace")
        if m := re.search(r"^URL=(https?://\S+)", texto, re.MULTILINE | re.IGNORECASE):
            return m[1]
    return ""
