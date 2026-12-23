"""O celular manda no Piko, num Windows de verdade. A página abre no Chrome, pequena, pelo endereço da rede.

O pedido, o cartão e a resposta passam por ela, e o “sim” tocado ali é o que libera o Ctrl+S no Bloco de Notas.
"""

import ctypes
import faulthandler
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent.parent / "src"), str(AQUI.parent)]

from anthropic import Anthropic  # noqa: E402
from claude_falso import servir  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from piko import teclado  # noqa: E402
from piko.assistente.app import Assistente  # noqa: E402
from piko.assistente.celular import enderecos  # noqa: E402
from piko.assistente.ferramentas import Ferramentas  # noqa: E402
from piko.assistente.janelas import Escuta, LigarCelular  # noqa: E402
from piko.mao import Mao  # noqa: E402

faulthandler.dump_traceback_later(240, exit=True)
FOTOS = Path(os.environ.get("FOTOS", "."))
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NOTA = Path(tempfile.mkdtemp()) / "nota do celular.txt"
NOTA.write_text("antes", encoding="utf-8")


def ia(n, corpo):
    """Acha a nota, manda salvar e conta que salvou."""
    if n == 1:
        return [{"type": "tool_use", "name": "listar_janelas", "input": {}}]
    if n == 2:
        abertas = json.loads(corpo["messages"][-1]["content"][0]["content"][0]["text"])["janelas"]
        nota = next(j["id"] for j in abertas if "nota do celular" in j["titulo"])
        return [{"type": "tool_use", "name": "apertar_teclas", "input": {"janela": nota, "teclas": "ctrl+s"}}]
    return [{"type": "text", "text": "Salvei a nota."}]


app = QApplication([])
app.setQuitOnLastWindowClosed(False)
endereco, _ = servir(ia)
a = Assistente(cliente=Anthropic(api_key="x", base_url=endereco, max_retries=0))
a.config.falar = False
a.mostrar()
olho = Ferramentas(Mao(), lambda *_: False)  # os olhos de quem está com o celular na mão
problemas, ditos = [], []
a.respondeu.connect(ditos.append)
a.falhou.connect(ditos.append)


def conferir(nome, certo, extra=""):
    print(f"  {'ok  ' if certo else 'FALHA'} {nome} {'' if certo else extra}", flush=True)
    if not certo:
        problemas.append(nome)


def esperar(teste, prazo=20):
    limite = time.time() + prazo
    while time.time() < limite:
        if achado := teste():
            return achado
        time.sleep(0.1)
    return None


def foto(nome):
    QTimer.singleShot(
        0, app, lambda: app.primaryScreen().grabWindow(0).save(str(FOTOS / f"celular-{nome}.jpg"), "JPG", 80)
    )
    time.sleep(0.6)


def janela(titulo, prazo=30):
    j = esperar(lambda: next((j for j in olho.mao.janelas() if titulo in j.get("title", "")), None), prazo)
    if not j:
        raise RuntimeError(f"{titulo} não abriu. Abertas: {[j.get('title') for j in olho.mao.janelas()]}")
    return j


def tocar(j, nome):
    def achar():
        tela = olho._ler(j["id"])
        return next((c.caixa for c in (*tela.botoes, *tela.campos) if c.rotulo == nome and c.caixa), None)

    caixa = esperar(achar, 15)
    if not caixa:
        raise RuntimeError(f"não achei {nome}: {olho._ler(j['id'])}")
    u = ctypes.windll.user32
    with teclado._pixels_reais():
        u.SetCursorPos(round(caixa.x + caixa.largura / 2), round(caixa.meio))
        time.sleep(0.2)
        u.mouse_event(2, 0, 0, 0, 0)
        time.sleep(0.08)
        u.mouse_event(4, 0, 0, 0, 0)
    time.sleep(0.6)


def pessoa():
    try:
        os.startfile(str(NOTA))
        nota = janela("nota do celular")
        time.sleep(1.5)
        # O “celular” fica à esquerda, na mesma tela. A nota vai para a direita, para não o cobrir.
        tela, alca = olho.mao.monitores()[0]["bounds"], int(nota["id"].removeprefix("w-"))
        lugar = [round(n) for n in (tela["width"] / 2, 40, tela["width"] / 3, tela["height"] / 2)]
        with teclado._pixels_reais():
            ctypes.windll.user32.SetWindowPos(alca, 0, *lugar, 0x14)
        olho.mao.trazer_para_frente(nota["id"])
        time.sleep(0.5)
        teclado.digitar("mudei daqui: ", nota["pid"])

        QTimer.singleShot(0, app, a.ligar_microfone)  # neste computador não há nenhum
        conferir("sem microfone, oferece o celular", esperar(lambda: isinstance(app.activeModalWidget(), Escuta), 8))
        foto("0-sem-microfone")
        QTimer.singleShot(0, app, lambda: app.activeModalWidget().botoes[0].click())
        conferir("o QR code abriu", esperar(lambda: isinstance(app.activeModalWidget(), LigarCelular)))
        print("  endereços:", enderecos(), "porta:", a.celular.porta, flush=True)
        foto("1-qrcode")
        link = a.celular.link(enderecos()[0])
        alto = min(820, app.primaryScreen().availableGeometry().height() - 20)
        subprocess.Popen(
            [CHROME, f"--app={link}", f"--window-size=430,{alto}", "--window-position=20,10", "--no-first-run"]
            + ["--no-default-browser-check", f"--user-data-dir={tempfile.mkdtemp()}"]
        )
        conferir("o celular chegou, e o QR code saiu da frente", esperar(lambda: not app.activeModalWidget(), 40))
        pagina = janela("Piko")
        time.sleep(1)
        tocar(pagina, "O seu pedido")
        teclado.digitar("salva a nota pra mim", pagina["pid"])
        time.sleep(0.3)
        foi = time.time()
        teclado.tecla("enter", pagina["pid"])
        conferir("o pedido chegou", esperar(lambda: a.ocupado, 5))
        print(f"  em {time.time() - foi:.2f} s", flush=True)
        conferir("o cartão abriu no computador", esperar(lambda: a.balao.perguntando, 30), str(ditos))
        foto("2-cartao")
        conferir("sem o sim, não salvou", NOTA.read_text(encoding="utf-8") == "antes")
        tocar(pagina, "Sim, pode")
        conferir("a resposta veio", esperar(lambda: ditos, 30))
        conferir("salvou", esperar(lambda: "mudei daqui" in NOTA.read_text(encoding="utf-8"), 5), str(ditos))
        conferir("a página conta", esperar(lambda: "Salvei a nota." in " ".join(olho._ler(pagina["id"]).textos), 8))
        foto("3-salvou")
        olho.mao.janela("minimize", pagina["id"])  # como quem vai a outro aplicativo do celular
        time.sleep(3)
        olho.mao.janela("restore", pagina["id"])
        voltou = time.time()
        ligada = esperar(lambda: "Ligado ao seu computador" in " ".join(olho._ler(pagina["id"]).textos), 15)
        conferir("sair da página e voltar não diz que caiu", ligada and time.time() - voltou < 5)
        print(f"  em {time.time() - voltou:.1f} s", flush=True)
        a.celular.desligar()  # como quando o Piko fecha
        conferir(
            "sem o Piko, a página avisa",
            esperar(lambda: "Sem ligação" in " ".join(olho._ler(pagina["id"]).textos), 45),
            str(olho._ler(pagina["id"]).textos),
        )
    except Exception as erro:
        import traceback

        traceback.print_exc()
        problemas.append(f"parou: {type(erro).__name__}: {erro}")
        foto("parou")
    print("PROBLEMAS:", problemas or "nenhum", flush=True)
    os._exit(bool(problemas))


threading.Thread(target=pessoa, daemon=True).start()
app.exec()
