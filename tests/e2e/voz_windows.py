"""Voz no Windows, sem microfone: gera a fala, ouve a própria fala e confere o texto."""

import base64
import io
import json
import sys
import threading
import time
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
from piqui.assistente import modelos  # noqa: E402
from piqui.assistente.atencao import Atencao  # noqa: E402
from piqui.assistente.nuvem import TranscritorGemini  # noqa: E402
from piqui.assistente.som import Eco, Ouvido, Transcritor, Voz  # noqa: E402

t = time.perf_counter()
modelos.baixar(lambda _: None)
print(f"modelos prontos em {time.perf_counter() - t:.0f}s")
voz = Voz(0, lambda _: None, lambda: None, None)
ouviu, parciais = [], []
eco = Eco()
print("cancelamento de eco:", eco.ativo)
transcritor = Transcritor()
ouvido = Ouvido(transcritor, parciais.append, lambda *fala: ouviu.append(fala), eco=eco)
frases = [
    "Píqui, lança cinquenta galões de água pro Mercado Bom Preço, entrega amanhã.",
    "Píqui, abre o Excel e faz um gráfico das vendas por mês.",
    "Píqui, manda um e-mail pra Ana dizendo que o pedido saiu hoje.",
    "Píqui, onde eu clico pra emitir a nota?",
    "Oi Píqui, que horas são?",
]


def gravar(frase):
    """A fala, e ela no meio de uma sala quase quieta, como num microfone que já estava ligado."""
    amostras, taxa = voz.gerar(frase)
    n = int(len(amostras) * 16000 / taxa)
    fala = np.interp(np.arange(n) * taxa / 16000, np.arange(len(amostras)), amostras).astype(np.float32)
    audio = np.concatenate([np.zeros(32000, np.float32), fala * 0.5, np.zeros(24000, np.float32)])
    return fala, audio + np.random.default_rng(1).normal(0, 0.002, len(audio)).astype(np.float32)


certas = 0
for frase in frases:
    t = time.perf_counter()
    fala, audio = gravar(frase)
    gerou = time.perf_counter() - t
    ouviu.clear()
    t = time.perf_counter()
    for i in range(0, len(audio) - 160, 160):
        ouvido.processar(audio[i : i + 160])
    pedido = Atencao().filtrar(*ouviu[0]) if ouviu else None
    print("  cru:", ouviu, parciais[-2:])
    print(f"fala {len(fala) / 16000:.1f}s, gerada em {gerou:.1f}s, ouvida em {time.perf_counter() - t:.1f}s: {pedido}")
    certas += bool(pedido)
print(f"reconheceu o nome em {certas} de {len(frases)}")
assert certas >= len(frases) - 1, "perdeu o nome mais de uma vez"  # a voz sintética muda a cada vez

# Com o Gemini ouvindo: um servidor de mentira recebe o som, como o do Google, e transcreve com a voz local.
mandou = []


class Google(BaseHTTPRequestHandler):
    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
        som = base64.b64decode(corpo["contents"][0]["parts"][0]["inlineData"]["data"])
        with wave.open(io.BytesIO(som)) as w:
            recebido = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        mandou.append(len(recebido) / 16000)
        partes = [{"text": transcritor.transcrever(recebido)}]
        texto = json.dumps({"candidates": [{"content": {"parts": partes}}]}).encode()
        self.send_response(200)
        self.send_header("content-length", str(len(texto)))
        self.end_headers()
        self.wfile.write(texto)

    def log_message(self, *_):
        pass


servidor = HTTPServer(("127.0.0.1", 0), Google)
threading.Thread(target=servidor.serve_forever, daemon=True).start()
nuvem = TranscritorGemini("chave", base=f"http://127.0.0.1:{servidor.server_port}/v1beta")
falhas = []
ouvido = Ouvido(nuvem, parciais.append, lambda *fala: ouviu.append(fala), eco=eco, falhou=falhas.append)
ouviu.clear(), parciais.clear()
fala, audio = gravar("Lança cinquenta galões de água pro Mercado Bom Preço, entrega amanhã.")
for i in range(0, len(audio) - 160, 160):
    ouvido.processar(audio[i : i + 160])
print("pelo Gemini:", ouviu, falhas, f"mandou {sum(mandou):.1f}s de {len(audio) / 16000:.1f}s", set(parciais))
assert len(ouviu) == 1 and "gal" in ouviu[0][0].lower() and not falhas, "a fala não chegou inteira"
assert sum(mandou) < len(fala) / 16000 + 2.2, "mandou silêncio demais"
assert set(parciais) == {"…"}, "não pode transcrever aos pedaços: cada um custaria um envio"
print("VOZ OK")
