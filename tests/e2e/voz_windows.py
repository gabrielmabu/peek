"""Voz no Windows, sem microfone: gera a fala, ouve a própria fala e confere o texto."""

import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))
from piqui.assistente import modelos  # noqa: E402
from piqui.assistente.atencao import Atencao  # noqa: E402
from piqui.assistente.som import Eco, Ouvido, Transcritor, Voz  # noqa: E402

t = time.perf_counter()
modelos.baixar(lambda _: None)
print(f"modelos prontos em {time.perf_counter() - t:.0f}s")
voz = Voz(0, lambda _: None, lambda: None, None)
ouviu, parciais = [], []
eco = Eco()
print("cancelamento de eco:", eco.ativo)
ouvido = Ouvido(Transcritor(), parciais.append, lambda *fala: ouviu.append(fala), eco=eco)
frases = [
    "Píqui, lança cinquenta galões de água pro Mercado Bom Preço, entrega amanhã.",
    "Píqui, abre o Excel e faz um gráfico das vendas por mês.",
    "Píqui, manda um e-mail pra Ana dizendo que o pedido saiu hoje.",
    "Píqui, onde eu clico pra emitir a nota?",
    "Oi Píqui, que horas são?",
]
certas = 0
for frase in frases:
    t = time.perf_counter()
    amostras, taxa = voz.gerar(frase)
    gerou = time.perf_counter() - t
    n = int(len(amostras) * 16000 / taxa)
    fala = np.interp(np.arange(n) * taxa / 16000, np.arange(len(amostras)), amostras).astype(np.float32)
    # Dois segundos de sala quase quieta antes, como num microfone que já estava ligado.
    audio = np.concatenate([np.zeros(32000, np.float32), fala * 0.5, np.zeros(16000, np.float32)])
    audio += np.random.default_rng(1).normal(0, 0.002, len(audio)).astype(np.float32)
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
print("VOZ OK")
