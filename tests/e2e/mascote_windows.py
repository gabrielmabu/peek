"""O programa inteiro no Windows: pedido escrito, tela preenchida, desenho, cartão clicado com o mouse."""

import atexit
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent), str(AQUI.parent.parent / "src")]
import anthropic  # noqa: E402
from claude_falso import servir  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from piko import teclado  # noqa: E402
from piko.assistente.app import Assistente  # noqa: E402
from piko.mao import Mao  # noqa: E402
from piko.teclado import janela_da_frente  # noqa: E402

FOTOS, SAIDA = Path(os.environ["FOTOS"]), Path(os.environ["SAIDA"])
formulario = str(AQUI / "formulario_windows.ps1")
programa = subprocess.Popen(["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", formulario, str(SAIDA)])
atexit.register(programa.kill)  # ele segura a saída: sem isto, um erro aqui prenderia o teste até o fim do prazo
limite = time.time() + 60
while not (alvo := next((j for j in Mao().janelas() if j.get("title") == "Pedido de Venda"), None)):
    assert time.time() < limite, "o formulário não abriu"
    time.sleep(0.5)
Mao().trazer_para_frente(alvo["id"])


def campos(corpo):
    for m in reversed(corpo["messages"]):
        for r in m["content"] if isinstance(m["content"], list) else []:
            if r["type"] == "tool_result":
                tela = json.loads(r["content"][0]["text"]).get("conteudo_da_tela", {})
                if tela.get("campos"):
                    return {c["nome"]: c["id"] for c in tela["campos"]}


def roteiro(n, corpo):
    usa = lambda nome, **i: {"type": "tool_use", "name": nome, "input": i}  # noqa: E731
    if n == 1:
        print("PEDIDO:", corpo["messages"][0]["content"][:120], flush=True)
        assert "Pedido de Venda" in corpo["messages"][0]["content"], "a lista de janelas não foi no pedido"
        return [usa("ler_tela", janela="j1", procurar="")] if ID == "j1" else [usa("ler_tela", janela=ID, procurar="")]
    if n == 2:
        ids = campos(corpo)
        valores = {"Cliente": "Mercado São João", "Produto": "Água 20L", "Quantidade": "50"}
        return [
            usa("preencher", janela=ID, campos=[{"campo": ids[k], "valor": v} for k, v in valores.items()]),
            usa("apontar", janela=ID, alvo="Salvar", x=0, y=0, texto="É só salvar"),
        ]
    if n == 3:
        return [{"type": "text", "text": "Preenchi. Posso salvar?"}, usa("clicar", janela=ID, botao="Salvar")]
    return [{"type": "text", "text": "Pronto, pedido salvo."}]


url, pedidos = servir(roteiro)
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
a = Assistente(cliente=anthropic.Anthropic(api_key="teste", base_url=url))
a.mostrar()
f = a._ferramentas()
original = f.usar
listas = [c.opcoes for c in f._ler(alvo["id"]).campos if c.tipo == "lista"]
assert listas == [("Água 20L", "Água 500ml")], f"não li as opções da lista fechada: {listas}"


def usar(nome, dados):
    t = time.perf_counter()
    saida = original(nome, dados)
    print(f"  {nome} {time.perf_counter() - t:.2f}s {'ERRO ' if saida[1] else ''}{saida[0][:260]}", flush=True)
    return saida


f.usar = usar
f._listar_janelas()
ID = f._apelido(alvo["id"])
inicio = time.perf_counter()
fatos = {}


def foto(nome):
    app.primaryScreen().grabWindow(0).save(str(FOTOS / f"{nome}.jpg"), "JPG", 70)


def cartao(titulo, detalhes, sempre):
    print(f"CARTÃO {time.perf_counter() - inicio:.1f}s:", titulo, detalhes, flush=True)
    QTimer.singleShot(1500, clicar_no_sim)


def clicar_no_sim():
    foto("cartao")
    # O mascote fica bem em cima do botão Salvar: o clique tem de atravessar.
    salvar = f.telas[ID].botao("Salvar").caixa
    dpr = app.primaryScreen().devicePixelRatio()
    centro = QPoint(round((salvar.x + salvar.largura / 2) / dpr), round(salvar.meio / dpr))
    a.avatar.voo.stop()
    a.avatar.move(centro - QPoint(a.avatar.width() // 2, a.avatar.height() // 2))
    fatos["mascote_cobre_o_botao"] = a.avatar.frameGeometry().contains(centro)
    fatos["frente_no_cartao"] = janela_da_frente()
    sim = next(b for b in a.balao.findChildren(QPushButton) if b.objectName() == "sim")
    p = sim.mapToGlobal(QPoint(sim.width() // 2, sim.height() // 2)) * app.primaryScreen().devicePixelRatio()
    Mao().clicar_no_ponto(p.x(), p.y())
    QTimer.singleShot(400, lambda: fatos.setdefault("frente_depois", janela_da_frente()))


def fim(texto):
    print(f"DISSE {time.perf_counter() - inicio:.1f}s:", texto, flush=True)
    foto("pronto")
    QTimer.singleShot(1200, lambda: (a.apresentar(), QTimer.singleShot(7600, tour)))


def tour():
    foto("demonstracao")
    app.exit(0)


a.pergunta.connect(cartao)
a.respondeu.connect(fim)
a.falhou.connect(lambda t: (print("FALHOU:", t), app.exit(1)))


def chamar_pelo_atalho():
    """Como a pessoa faz: Ctrl+Alt+P, escreve e aperta Enter."""
    import ctypes

    u = ctypes.windll.user32
    for tecla, soltar in ((0x11, 0), (0x12, 0), (0x50, 0), (0x50, 2), (0x12, 2), (0x11, 2)):
        u.keybd_event(tecla, 0, soltar, 0)
        time.sleep(0.03)
    time.sleep(0.7)
    fatos["caixa_abriu"] = a.escrever.isVisible()
    fatos["frente_ao_escrever"] = janela_da_frente()
    if fatos["frente_ao_escrever"] == os.getpid():
        teclado.digitar("lança cinquenta galões de água pro Mercado São João", os.getpid())
        teclado.tecla("enter", os.getpid())
    else:
        app.exit(3)


QTimer.singleShot(800, lambda: threading.Thread(target=chamar_pelo_atalho, daemon=True).start())
QTimer.singleShot(60000, lambda: (print("DEMOROU"), app.exit(2)))
codigo = app.exec()
subprocess.run(["taskkill", "/F", "/T", "/PID", str(programa.pid)], check=False, capture_output=True)
print("FATOS:", fatos, "formulário:", alvo["pid"])
gravado = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {}
print("GRAVADO:", gravado)
assert codigo == 0
assert (gravado.get("Cliente"), gravado.get("Produto"), gravado.get("Quantidade")) == (
    "Mercado São João",
    "Água 20L",
    "50",
)
assert fatos["frente_no_cartao"] == alvo["pid"], "o cartão roubou o foco do programa"
assert fatos["frente_depois"] == alvo["pid"], "o clique no cartão roubou o foco do programa"
print("MASCOTE OK", flush=True)
os._exit(0)
