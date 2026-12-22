"""Programas comuns do Windows: abrir, escrever, organizar a janela, abrir site e respeitar a pessoa."""

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent.parent / "src"))
from peek.assistente.atalho import escutar_atalho  # noqa: E402
from peek.assistente.ferramentas import Ferramentas  # noqa: E402
from peek.mao import Mao  # noqa: E402

cartoes, problemas = [], []


def autorizar(titulo, detalhes, sempre=""):
    cartoes.append(titulo)
    print("  CARTÃO:", titulo, detalhes, flush=True)
    return "sempre" if sempre else True


f = Ferramentas(Mao(), autorizar)
f.pode_ver = lambda: True
f.novo_pedido("abre o bloco de notas e o example.com")


def usar(nome, /, **dados):
    t = time.perf_counter()
    texto, erro = f.usar(nome, dados)
    print(f"{nome} {time.perf_counter() - t:.2f}s {'ERRO ' if erro else ''}{texto[:900]}", flush=True)
    return json.loads(texto)


def conferir(o_que, certo):
    print(("  certo: " if certo else "  ERRADO: ") + o_que, flush=True)
    if not certo:
        problemas.append(o_que)


def foto(nome):
    if os.environ.get("FOTOS") and f.imagem:
        Path(os.environ["FOTOS"], f"{nome}.jpg").write_bytes(base64.b64decode(f.imagem))


def limites(j):
    return next(k["bounds"] for k in f.mao.janelas() if k["id"] == f.apelidos[j])


print("ATALHO:", escutar_atalho(lambda: None))
r = usar("abrir_programa", nome="bloco de notas")
j = r.get("janela")
if not j:
    time.sleep(3)
    j = next(x["id"] for x in usar("listar_janelas")["janelas"] if "otepad" in x["titulo"] + x["programa"])
time.sleep(1)
tela = usar("ler_tela", janela=j, procurar="")
texto = "Olá! Relatório de dezembro:\n1. Água 20L — R$ 12,50 ✔"
usar("digitar", janela=j, texto=texto, enter=False)
tela = json.dumps(usar("ler_tela", janela=j, procurar=""), ensure_ascii=False)
conferir("escreveu no Bloco de Notas", "Relatório de dezembro" in tela and "R$ 12,50 ✔" in tela)
usar("olhar", janela=j)
foto("bloco")
usar("organizar_janela", janela=j, acao="metade_esquerda")
b = limites(j)
print("  metade esquerda:", b)
conferir("ficou na metade esquerda", b["x"] <= 10 and 400 < b["width"] < 700)
usar("organizar_janela", janela=j, acao="maximizar")
conferir("maximizou", limites(j)["width"] >= 1000)
usar("apertar_teclas", janela=j, teclas="ctrl+a")
usar("apertar_teclas", janela=j, teclas="delete")

r = usar("abrir_site", endereco="https://example.com")
conferir("perguntou antes de abrir site desconhecido", "Abrir este site?" in cartoes)
time.sleep(4)
abertas = usar("listar_janelas")["janelas"]
site = next((x["id"] for x in abertas if "Example Domain" in x["titulo"]), None)
conferir("abriu o site no navegador", bool(site))
if site:
    time.sleep(1)
    tela = usar("ler_tela", janela=site, procurar="")
    conferir("leu a página", "Example Domain" in json.dumps(tela))
    usar("olhar", janela=site)
    foto("site")

# Outra pessoa (outro processo) mexe no mouse: a próxima ação tem de parar e avisar.
mexer = "import ctypes,time\nfor i in range(12):\n    ctypes.windll.user32.mouse_event(1, 5, 5, 0, 0); time.sleep(0.05)"
subprocess.run([sys.executable, "-c", mexer], check=True)
r = usar("digitar", janela=j, texto="não devia aparecer", enter=False)
conferir("parou quando a pessoa mexeu no mouse", "a pessoa está usando" in r.get("erro", ""))
subprocess.run(["taskkill", "/F", "/IM", "Notepad.exe"], check=False, capture_output=True)
print("PROBLEMAS:", problemas or "nenhum")
os._exit(bool(problemas))
