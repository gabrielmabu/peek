"""Troca o nome do projeto inteiro: textos, pacote, instalador e página.

Uso, na pasta do repositório: python instalador/renomear.py Piqui
Antes, troque o nome do repositório em Settings > General, para os links baterem.
O nome chamado por voz não muda sozinho: confira NOME em src/peek/assistente/atencao.py.
"""

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TEXTOS = {".py", ".md", ".html", ".toml", ".yml", ".iss", ".spec", ".ps1", ".cff", ""}
FORA = {".git", "dist", "build", "node_modules", "ferramenta", "__pycache__", ".pytest_cache", ".ruff_cache"}


def trocar(antigo: str, novo: str) -> int:
    pares = [(antigo.lower(), novo.lower()), (antigo.capitalize(), novo), (antigo.upper(), novo.upper())]
    mudados = 0
    arquivos = [p for p in RAIZ.rglob("*") if p.is_file() and not FORA & set(p.relative_to(RAIZ).parts)]
    for arquivo in arquivos:
        if arquivo.suffix not in TEXTOS or arquivo.name in ("renomear.py", "atencao.py"):
            continue
        texto = original = arquivo.read_text(encoding="utf-8")
        for de, para in pares:
            texto = re.sub(rf"(?<![A-Za-z]){de}(?![a-z])", para, texto)
        if texto != original:
            arquivo.write_text(texto, encoding="utf-8")
            mudados += 1
    for caminho in sorted(arquivos, key=lambda p: -len(p.parts)):
        if antigo.lower() in caminho.name:
            caminho.rename(caminho.with_name(caminho.name.replace(antigo.lower(), novo.lower())))
    pasta = RAIZ / "src" / antigo.lower()
    if pasta.exists():
        pasta.rename(RAIZ / "src" / novo.lower())
    return mudados


if __name__ == "__main__":
    if len(sys.argv) < 2 or not re.fullmatch(r"[A-Z][a-z]{2,20}", sys.argv[1]):
        raise SystemExit("Uso: python instalador/renomear.py Piqui   (uma palavra, sem acento)")
    print(trocar(sys.argv[2] if len(sys.argv) > 2 else "Peek", sys.argv[1]), "arquivos mudados. Rode: pytest")
