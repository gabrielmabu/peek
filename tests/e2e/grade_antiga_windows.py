"""Itens numa grade como a do Delphi, que para o Windows é só uma janela de classe TDBGrid: a pessoa lança um pedido, e
ele repete com outros itens.

Uso: python tests/e2e/grade_antiga_windows.py
"""

import json
import logging
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent.parent / "src"))
from piko import teclado  # noqa: E402
from piko.assistente.ferramentas import Ferramentas  # noqa: E402
from piko.mao import Mao  # noqa: E402
from piko.texto import normalizar  # noqa: E402

SAIDA = Path(os.environ["SAIDA"]).parent / "itens.jsonl"
FOTOS = Path(os.environ.get("FOTOS", "."))
mao, cartoes, problemas = Mao(), [], []
logging.getLogger("piko.aula").addHandler(logging.StreamHandler(sys.stdout))
logging.getLogger("piko.aula").setLevel(logging.DEBUG)


def autorizar(titulo, detalhes, sempre=""):
    cartoes.append((titulo, dict(detalhes)))
    print("  CARTÃO:", titulo, detalhes, flush=True)
    return True


f = Ferramentas(mao, autorizar)
f.pode_ver = lambda: False


def conferir(nome, certo, extra=""):
    print(f"  {'ok  ' if certo else 'FALHA'} {nome} {'' if certo else extra}", flush=True)
    if not certo:
        problemas.append(nome)


def usar(nome, /, **dados):
    inicio = time.perf_counter()
    saida, erro = f.usar(nome, dados)
    print(f"  {nome} {time.perf_counter() - inicio:.1f}s {'ERRO ' if erro else ''}{saida[:900]}", flush=True)
    return json.loads(saida)


def janela():
    limite = time.time() + 60
    while not (j := next((j for j in mao.janelas() if j.get("title") == "Pedido com Itens"), None)):
        if time.time() > limite:
            raise RuntimeError("o programa não abriu")
        time.sleep(0.3)
    return j


def gravados(pelo_menos=1):
    limite = time.time() + 5
    while True:
        linhas = SAIDA.read_text(encoding="utf-8").splitlines() if SAIDA.exists() else []
        if len(linhas) >= pelo_menos or time.time() > limite:
            return [json.loads(x) for x in linhas]
        time.sleep(0.1)


def a_pessoa_lanca():
    j = janela()
    mao.trazer_para_frente(j["id"])
    time.sleep(0.4)
    for texto, sai in (("10", "enter"), ("Agua 20L", "tab"), ("30", "tab"), ("12,50", "tab"), ("Copo", "enter")):
        teclado.digitar(texto, j["pid"])
        time.sleep(0.3)
        teclado.tecla(sai, j["pid"])
        time.sleep(0.4)
    teclado.digitar("5", j["pid"])
    time.sleep(0.5)
    mao.teclas("f10", j["id"], trazer=False)
    time.sleep(0.6)


def acompanhar(titulo, olheiro):
    olheiro.comecar()
    time.sleep(1.2)
    a_pessoa_lanca()
    time.sleep(0.8)
    olheiro.terminar()
    return True


comando = [
    "powershell",
    "-STA",
    "-ExecutionPolicy",
    "Bypass",
    "-File",
    str(AQUI / "grade_antiga_windows.ps1"),
    str(SAIDA),
]
programa = subprocess.Popen(comando)
try:
    j = janela()
    time.sleep(1)
    print("  CLASSES:", [c[4] for c in teclado.classes(j["id"])], flush=True)
    mao.trazer_para_frente(j["id"])
    f.novo_pedido("vou te ensinar a lançar pedido com itens")
    f.acompanhar = acompanhar
    licao = f.ensinar_como("lançar pedido com itens")
    for p in licao.passos:
        print("   ", p, flush=True)
    itens = [["Agua 20L", "30", "12,50"], ["Copo", "5", None]]
    feito = gravados()[-1]
    conferir("a pessoa lançou", feito == {"codigo": "10", "cliente": "Bar do Porto", "itens": itens}, str(feito))
    passos = [(p.acao, normalizar(p.alvo)) for p in licao.passos]
    certos = [("escrever", "codigo"), ("completar", "escrever os itens na tabela"), ("teclas", "f10")]
    conferir("os itens viraram um passo só", passos == certos, str(passos))

    f.novo_pedido("lança pedido pro cliente 20: 40 Agua 20L a 11,90 e 3 Copo a 8,00")
    f.tarefas_ensinadas("lança pedido com itens")
    parou = usar("seguir_licao", licao="l1", valores=[{"campo": "Código", "valor": "20"}], do_passo=1)
    conferir("o cursor já está na grade", "o cursor já está" in parou.get("agora_e_com_voce", ""), str(parou))
    j1 = parou.get("janela") or next(k for k, v in f.apelidos.items() if v == j["id"])
    linhas = [["Agua 20L", "40", "11,90"], ["Copo", "3", "8,00"]]
    usar("digitar_tabela", janela=j1, linhas=linhas, fim_da_linha="tab")
    usar("ler_tela", janela=j1)
    usar("seguir_licao", licao="l1", valores=[{"campo": "Código", "valor": "20"}], do_passo=3)
    certo = {"codigo": "20", "cliente": "Padaria Sol", "itens": linhas}
    conferir("repetiu com outros itens", gravados(2)[-1] == certo, str(gravados(2)[-1]))
except Exception:
    import traceback

    traceback.print_exc()
    problemas.append("parou no meio")
finally:
    try:
        mao.foto_do_monitor(0, str(FOTOS / f"grade-antiga-{time.time():.0f}.png"))
    except Exception as erro:
        print("foto:", erro)
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(programa.pid)], check=False, capture_output=True)
print("PROBLEMAS:", problemas)
print("GRADE ANTIGA FALHOU" if problemas else "GRADE ANTIGA OK", flush=True)
os._exit(1 if problemas else 0)
