"""Grava a demonstração do README num Windows de verdade.

A janela, a leitura, o preenchimento e os cliques são reais. O pedido falado e as
respostas da IA são simulados, para a gravação sair sempre igual e sem gastar.
Uso: python docs/gravar_demo.py PASTA_DOS_QUADROS
"""

import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).parent.parent
sys.path[:0] = [str(RAIZ / "tests"), str(RAIZ / "src")]
import anthropic  # noqa: E402
from claude_falso import servir  # noqa: E402
from PySide6.QtCore import QPoint, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from peek.assistente.app import Assistente  # noqa: E402
from peek.mao import Mao  # noqa: E402
from peek.teclado import mouse_em  # noqa: E402

destino = Path(sys.argv[1])
destino.mkdir(parents=True, exist_ok=True)
u = ctypes.windll.user32
subprocess.run(["taskkill", "/F", "/IM", "SystemPropertiesPerformance.exe"], check=False, capture_output=True)
mao = Mao()
saida = destino / "pedido.jsonl"
formulario = str(RAIZ / "tests" / "e2e" / "formulario_windows.ps1")
programa = subprocess.Popen(["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", formulario, str(saida)])
limite = time.time() + 60
while not (alvo := next((j for j in mao.janelas() if j.get("title") == "Pedido de Venda"), None)):
    assert time.time() < limite, "o formulário não abriu"
    time.sleep(0.5)
for j in mao.janelas():
    if j["id"] != alvo["id"] and not j.get("minimized"):
        try:
            mao.janela("minimize", j["id"])
        except Exception as erro:
            print("não minimizou", j.get("title"), erro)
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
tela = app.primaryScreen()
dpr = tela.devicePixelRatio()
fundo = QWidget()  # um fundo liso no lugar da área de trabalho da máquina de teste
fundo.setWindowTitle("Peek: fundo")
fundo.setStyleSheet("background: #CFC6FF")
fundo.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
fundo.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
fundo.setGeometry(tela.geometry())
fundo.show()
u.SetWindowPos(ctypes.c_void_p(int(fundo.winId())), ctypes.c_void_p(-2), 0, 0, 0, 0, 0x13)  # deixa de ficar por cima
mao.por_em(alvo["id"], round(130 * dpr), round(56 * dpr), round(600 * dpr), round(370 * dpr))
mao.trazer_para_frente(alvo["id"])


def roteiro(n, corpo):
    usa = lambda nome, **i: {"type": "tool_use", "name": nome, "input": i}  # noqa: E731
    if n == 1:
        return [usa("ler_tela", janela=ID, procurar="")]
    if n == 2:
        ids = {c.rotulo: c.id for c in f.telas[ID].campos}
        valores = {"Cliente": "Mercado São João", "Produto": "Água 20L", "Quantidade": "50"}
        valores["Data de entrega"] = "23/12/2026"
        pares = [[{"campo": ids[k], "valor": v}] for k, v in valores.items()]
        return [
            *(usa("preencher", janela=ID, campos=p) for p in pares),
            usa("apontar", janela=ID, alvo="Salvar", x=0, y=0, texto="Confere pra mim?"),
        ]
    if n == 3:
        return [usa("clicar", janela=ID, botao="Salvar")]
    return [{"type": "text", "text": "Pronto! Pedido de 50 galões salvo, com entrega amanhã."}]


url, _ = servir(roteiro)
a = Assistente(cliente=anthropic.Anthropic(api_key="teste", base_url=url))
a.config.x, a.config.y = 850, 400
a.mostrar()
a.balao.hide()
a.config.devagar = True
a.ouvido = SimpleNamespace(vivo=True, desligar=lambda: None)  # acordado, sem microfone na máquina de teste
a.avatar.mudar("repouso")
f = a._ferramentas()
f._listar_janelas()
ID = f._apelido(alvo["id"])
quadros, inicio = [], time.perf_counter()


def quadro():
    n = len(quadros)
    tela.grabWindow(0).save(str(destino / f"q{n:04d}.jpg"), "JPG", 82)
    quadros.append({"t": round(time.perf_counter() - inicio, 3), "mouse": mouse_em()})


FALA = "Peek, lança cinquenta galões pro Mercado São João, entrega amanhã".split()


def falar(i=1):
    a._parcial(" ".join(FALA[:i]))
    a.avatar.ouvir_nivel(0.25 + 0.5 * (i % 3) / 2)
    if i < len(FALA):
        QTimer.singleShot(170, lambda: falar(i + 1))
    else:
        QTimer.singleShot(500, lambda: a.pedir("lança 50 galões pro Mercado São João, entrega amanhã"))


def cartao(*_):
    def clicar():
        sim = next(b for b in a.balao.findChildren(QPushButton) if b.objectName() == "sim")
        p = sim.mapToGlobal(QPoint(sim.width() // 2, sim.height() // 2)) * dpr
        x0, y0 = mouse_em()
        passos = 14

        def andar(i=1):
            k = 1 - (1 - i / passos) ** 3
            u.SetPhysicalCursorPos(round(x0 + (p.x() - x0) * k), round(y0 + (p.y() - y0) * k))
            if i < passos:
                QTimer.singleShot(35, lambda: andar(i + 1))
            else:
                QTimer.singleShot(350, lambda: mao.clicar_no_ponto(p.x(), p.y()))

        andar()

    QTimer.singleShot(2300, clicar)


def fim(_):
    QTimer.singleShot(3200, lambda: app.exit(0))


a.pergunta.connect(cartao)
a.respondeu.connect(fim)
a.falhou.connect(lambda t: (print("FALHOU", t), app.exit(1)))
u.SetPhysicalCursorPos(round(790 * dpr), round(300 * dpr))
relogio = QTimer()
relogio.timeout.connect(quadro)
relogio.start(100)
QTimer.singleShot(900, falar)
QTimer.singleShot(45000, lambda: app.exit(2))
codigo = app.exec()
subprocess.run(["taskkill", "/F", "/T", "/PID", str(programa.pid)], check=False, capture_output=True)
(destino / "quadros.json").write_text(json.dumps(quadros))
print(
    "quadros:", len(quadros), "código:", codigo, saida.read_text(encoding="utf-8") if saida.exists() else "nada salvo"
)
os._exit(codigo)
