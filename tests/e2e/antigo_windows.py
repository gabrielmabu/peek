"""Programa no estilo dos antigos, como os feitos em Delphi: menu do próprio Windows, telas dentro da janela, nome dos
campos só desenhado, Enter para passar de campo, F10 para gravar e um “Confirma?” depois. “Novo” põe o número no campo
em que a pessoa está, sem tirar o cursor dali, e o código do vendedor vira o nome no próprio campo.

Uso: python tests/e2e/antigo_windows.py [enter]. Com enter, a pessoa não clica em “Novo”: aperta Enter com o Número
vazio, e o programa põe o número.
"""

import ctypes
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

PASTA = Path(os.environ["SAIDA"]).parent
FOTOS = Path(os.environ.get("FOTOS", "."))
mao, cartoes, problemas, programas = Mao(), [], [], []
COM_ENTER = "enter" in sys.argv[1:]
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


def abrir(arquivo, titulo, saida):
    comando = ["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / arquivo), str(saida)]
    programas.append(subprocess.Popen(comando))
    return janela(titulo, 60)


def janela(titulo, prazo=10):
    limite = time.time() + prazo
    while not (j := next((j for j in mao.janelas() if j.get("title") == titulo), None)):
        if time.time() > limite:
            raise RuntimeError(f"{titulo} não abriu")
        time.sleep(0.3)
    return j


def gravados(saida, pelo_menos=1):
    """O que o programa gravou. Ele demora um instante depois do clique."""
    limite = time.time() + 5
    while True:
        linhas = saida.read_text(encoding="utf-8").splitlines() if saida.exists() else []
        if len(linhas) >= pelo_menos or time.time() > limite:
            return [json.loads(x) for x in linhas]
        time.sleep(0.1)


def nomes(lida):
    return [normalizar(c["nome"]) for c in lida["conteudo_da_tela"]["campos"]]


def clicar(id_, nome):
    """Como uma pessoa: leva o mouse, para e aperta."""
    tela, u = f._ler(id_), ctypes.windll.user32
    c = next(b for b in tela.botoes if normalizar(b.rotulo).endswith(normalizar(nome))).caixa
    with teclado._pixels_reais():
        u.SetCursorPos(round(c.x + c.largura / 2), round(c.meio))
        time.sleep(0.3)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.08)
        u.mouse_event(4, 0, 0, 0, 0)
    time.sleep(0.9)


def apertar(codigo):
    u = ctypes.windll.user32
    u.keybd_event(codigo, u.MapVirtualKeyW(codigo, 0), 0, 0)
    time.sleep(0.09)
    u.keybd_event(codigo, u.MapVirtualKeyW(codigo, 0), 2, 0)
    time.sleep(0.5)


def a_pessoa_lanca():
    j = janela("Sistema Comercial")
    mao.trazer_para_frente(j["id"])
    clicar(j["id"], "Movimento")
    clicar(j["id"], "Pedido de venda")
    if not COM_ENTER:
        clicar(j["id"], "Novo")
    for texto in ("", "10", "", "Agua 20L", "50", "3", "23/12/2026"):
        teclado.digitar(texto, j["pid"])
        time.sleep(0.4)
        if not texto.endswith("2026"):
            teclado.tecla("enter", j["pid"])
            time.sleep(0.5)
    apertar(0x79)  # F10
    time.sleep(0.6)
    clicar(janela("Pedido de venda")["id"], "Yes")


def acompanhar(titulo, olheiro):
    olheiro.comecar()
    time.sleep(1.2)
    a_pessoa_lanca()
    time.sleep(0.8)
    olheiro.terminar()
    return True


try:
    print("1. A IA lança um pedido", flush=True)
    saida = PASTA / "antigo.jsonl"
    j = abrir("antigo_windows.ps1", "Sistema Comercial", saida)
    mao.trazer_para_frente(j["id"])
    f.novo_pedido("lança 50 de Agua 20L pro cliente 20, a Padaria Sol, entrega 24/12/2026, e grava")
    j1 = next(x["id"] for x in usar("listar_janelas")["janelas"] if x["titulo"] == "Sistema Comercial")
    usar("ler_tela", janela=j1)
    aberto = usar("clicar", janela=j1, botao="Movimento")
    conferir("o menu do Windows abriu", "Pedido de venda" in str(aberto), str(aberto))
    lida = usar("clicar", janela=j1, botao="Pedido de venda")
    lida = lida.get("tela") or usar("ler_tela", janela=j1)
    certos = ["numero", "codigo", "cliente", "produto", "quantidade", "vendedor", "entrega"]
    conferir("leu o nome desenhado de cada campo", nomes(lida) == certos, str(nomes(lida)))
    conferir("sabe qual tela está aberta", lida["conteudo_da_tela"].get("tela_aberta") == "Pedido de venda", str(lida))
    ids = {normalizar(c["nome"]): c["id"] for c in lida["conteudo_da_tela"]["campos"]}
    valores = {
        "codigo": "20",
        "cliente": "Padaria Sol",
        "produto": "Agua 20L",
        "quantidade": "50",
        "vendedor": "3",
        "entrega": "24/12/2026",
    }
    usar("preencher", janela=j1, campos=[{"campo": ids.get(n, n), "valor": v} for n, v in valores.items()])
    cartoes.clear()
    depois = usar("apertar_teclas", janela=j1, teclas="f10")
    conferir("o cartão do F10 tem os campos", cartoes and "50" in cartoes[0][1].values(), str(cartoes))
    pergunta = depois.get("janela_nova") or {}
    conferir("a pergunta do programa já veio lida", "Confirma" in str(pergunta), str(depois))
    usar("clicar", janela=pergunta.get("janela", ""), botao="Yes")
    conferir("e o cartão mostra a pergunta", "Confirma" in cartoes[-1][1].get("Está escrito", ""), str(cartoes[-1]))
    ultimo = (gravados(saida) or [{}])[-1]
    certo = ["pedido", "", "20", "Padaria Sol", "Agua 20L", "50", "3 - Ana Lima", "24/12/2026"]
    conferir("gravou o pedido", list(ultimo.values()) == certo, str(ultimo))

    print("2. A pessoa ensina, e ele repete", flush=True)
    f.novo_pedido("vou te ensinar a lançar pedido")
    f.acompanhar = acompanhar
    licao = f.ensinar_como("lançar pedido")
    print("  LIÇÃO:", licao and licao.descrever(), flush=True)
    for p in licao.passos:
        print("   ", p, flush=True)
    passos = [(p.acao, normalizar(p.alvo)) for p in licao.passos]
    certos = [
        ("clicar", "movimento"),
        ("clicar", "pedido de venda"),
        ("teclas", "enter") if COM_ENTER else ("clicar", "novo"),
        ("escrever", "codigo"),
        ("escrever", "produto"),
        ("escrever", "quantidade"),
        ("escrever", "vendedor"),
        ("escrever", "entrega"),
        ("teclas", "f10"),
        ("clicar", "yes"),
    ]
    conferir("os passos são os que ela fez", passos == certos, str(passos))
    codigo = next(p for p in licao.passos if normalizar(p.alvo) == "codigo")
    conferir("o cliente veio do código", (codigo.depois, codigo.calcula) == ("enter", ("Cliente",)), str(codigo))
    vendedor = next(p for p in licao.passos if normalizar(p.alvo) == "vendedor")
    certo = (vendedor.valor, vendedor.calcula) == ("3", ("Vendedor",))
    conferir("do vendedor, guardou o que ela digitou", certo, str(vendedor))
    f.novo_pedido("lança 30 de Agua 20L pro cliente 20, entrega 26/12/2026")
    f.tarefas_ensinadas("lança pedido")
    pedido = [("Código", "20"), ("Produto", "Agua 20L"), ("Quantidade", "30"), ("Entrega", "26/12/2026")]
    pedido += [("Vendedor", "3")] if vendedor.muda else []
    antes = len(gravados(saida))
    usar("seguir_licao", licao="l1", valores=[{"campo": n, "valor": v} for n, v in pedido], do_passo=1)
    ultimo = gravados(saida, antes + 1)[-1]
    certo = ["pedido", "1002", "20", "Padaria Sol", "Agua 20L", "30", "3 - Ana Lima", "26/12/2026"]
    conferir("repetiu com os valores novos, e o número é outro", list(ultimo.values()) == certo, str(ultimo))
    conferir("e gravou uma vez só", len(gravados(saida)) == antes + 1)

    print("3. Menu fechado e botão que é só desenho", flush=True)
    saida = PASTA / "novo.jsonl"
    j = abrir("erp_windows.ps1", "Contas a Receber", saida)
    mao.trazer_para_frente(j["id"])
    f.novo_pedido("clica em gerar remessa")
    j2 = next(x["id"] for x in usar("listar_janelas")["janelas"] if x["titulo"] == "Contas a Receber")
    usar("ler_tela", janela=j2)
    usar("clicar", janela=j2, botao="Gerar remessa")
    conferir("clicou no desenho pelo que está escrito", (gravados(saida) or [{}])[-1].get("botao") == "Gerar remessa")
    aberta = usar("clicar", janela=j2, botao="Baixar título")
    conferir("abriu o menu para chegar no item", "Vendedor" in str(aberta.get("janela_nova")), str(aberta))
except Exception:
    import traceback

    traceback.print_exc()
    problemas.append("parou no meio")
finally:
    try:
        mao.foto_do_monitor(0, str(FOTOS / f"antigo-{time.time():.0f}.png"))
    except Exception as erro:
        print("foto:", erro)
    for p in programas:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], check=False, capture_output=True)
print("PROBLEMAS:", problemas)
print("ANTIGO FALHOU" if problemas else "ANTIGO OK", flush=True)
os._exit(1 if problemas else 0)
