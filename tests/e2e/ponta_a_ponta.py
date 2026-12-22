"""Fala, escuta, conversa com um Claude de mentira, formulário de verdade, cartão e arquivo salvo."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent), str(AQUI.parent.parent / "src")]
from claude_falso import servir  # noqa: E402

FOTOS, SAIDA = Path(os.environ["FOTOS"]), Path(os.environ["SAIDA"])


def achar(corpo, nome):
    for m in reversed(corpo["messages"]):
        if m["role"] == "user" and isinstance(m["content"], list):
            for r in m["content"]:
                if r["type"] != "tool_result":
                    continue
                dados = json.loads(r["content"][0]["text"])
                tela = dados.get("conteudo_da_tela") or dados.get("tela", {}).get("conteudo_da_tela")
                if tela:
                    return next(c["id"] for c in tela["campos"] if c["nome"] == nome)


def roteiro(n, corpo):
    usa = lambda nome, **i: {"type": "tool_use", "name": nome, "input": i}  # noqa: E731
    if n == 1:
        return [usa("listar_janelas")]
    if n == 2:
        return [usa("ler_tela", janela="j1")]
    if n == 3:
        valores = {
            "Cliente": "Mercado Bom Preço", "Produto": "Água 20L", "Quantidade": "50",
            "Data de entrega": "22/12/2026", "Entrega urgente": "sim",
        }  # fmt: skip
        return [
            usa(
                "preencher",
                janela="j1",
                campos=[{"campo": achar(corpo, k), "valor": v} for k, v in valores.items()],
            )
        ]
    if n == 4:
        texto = "Preenchi cinquenta galões para o Mercado Bom Preço, entrega amanhã. Posso salvar?"
        return [{"type": "text", "text": texto}, usa("clicar", janela="j1", botao="Salvar")]
    return [{"type": "text", "text": "Pronto, pedido salvo."}]


os.environ["PIQUI_COMPOSITOR"] = "1"
import anthropic  # noqa: E402
from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from piqui.assistente.app import Assistente  # noqa: E402
from piqui.assistente.som import Ouvido, Transcritor, Voz  # noqa: E402

form = subprocess.Popen(["/usr/bin/python3.12", str(AQUI / "formulario_gtk.py"), str(SAIDA), "--sem-rotulo"])
time.sleep(2)
url, pedidos = servir(roteiro)
app = QApplication([])
a = Assistente(cliente=anthropic.Anthropic(api_key="teste", base_url=url))
a.mostrar()
voz = Voz(int(os.environ.get("VOZ", 0)), a.nivel_voz.emit, a.voz_acabou.emit, None)
a.config.falar = False
a.ouvido = Ouvido(Transcritor(), a.parcial.emit, a.final.emit, a.nivel_mic.emit)
a.ouvido.vivo = True
original = a._ferramentas().usar


def usar(nome, dados):
    saida = original(nome, dados)
    print(f"  {nome} {'ERRO ' if saida[1] else ''}{saida[0][:200]}", flush=True)
    return saida


a.ferramentas.usar = usar
marcos, inicio = {}, time.perf_counter()
marca = lambda n: marcos.setdefault(n, round(time.perf_counter() - inicio, 2))  # noqa: E731
a.final.connect(lambda t, chamou: (print("OUVIU:", t, flush=True), marca("ouviu")))
a.passo.connect(lambda t: marca(t))


def foto(nome):
    app.primaryScreen().grabWindow(0).save(str(FOTOS / f"{nome}.png"))


def pergunta(titulo, detalhes, sempre):
    marca("cartao")
    print("CARTÃO:", titulo, detalhes, flush=True)
    QTimer.singleShot(400, lambda: (foto("cartao"), a.balao.respondido.emit("sim")))


a.pergunta.connect(pergunta)
a.respondeu.connect(lambda t: (marca("respondeu"), print("DISSE:", t), QTimer.singleShot(600, fim)))
a.falhou.connect(lambda t: (print("FALHOU:", t), app.exit(1)))


def fim():
    foto("pronto")
    print("TEMPOS:", marcos)
    app.exit(0)


def falar():
    import threading

    def roda():
        amostras, taxa = voz.gerar("Píqui, lança cinquenta galões de água pro Mercado Bom Preço, entrega amanhã.")
        n = int(len(amostras) * 16000 / taxa)
        fala = np.interp(np.arange(n) * taxa / 16000, np.arange(len(amostras)), amostras).astype(np.float32)
        audio = np.concatenate([np.zeros(8000, np.float32), fala, np.zeros(16000, np.float32)])
        t0 = time.perf_counter()
        for i in range(0, len(audio) - 160, 160):
            if i == 8000 + n // 160 * 160:
                marca("fim_da_fala")
            a.ouvido.processar(audio[i : i + 160])
            time.sleep(max(0, t0 + i / 16000 - time.perf_counter()))

    threading.Thread(target=roda, daemon=True).start()


QTimer.singleShot(500, falar)
QTimer.singleShot(3500, lambda: foto("ouvindo"))
QTimer.singleShot(60000, lambda: (print("DEMOROU"), app.exit(2)))
codigo = app.exec()
form.kill()
print("SALVO:", SAIDA.read_text(encoding="utf-8") if SAIDA.exists() else "nada")
print("MODELO:", pedidos[0]["model"] if pedidos else None, "turnos:", len(pedidos))
os._exit(codigo)
