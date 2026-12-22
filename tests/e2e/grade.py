"""Digita uma tabela na grade de itens de um programa do Windows e confere o que ele gravou."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent.parent / "src"))
from piko.assistente.ferramentas import Ferramentas  # noqa: E402
from piko.mao import Mao  # noqa: E402
from piko.teclado import ponto_livre  # noqa: E402

saida = Path(os.environ["SAIDA"])
programa = subprocess.Popen(
    ["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / "grade_windows.ps1"), str(saida)]
)
cartoes = []
f = Ferramentas(
    Mao(), lambda titulo, detalhes, sempre="": cartoes.append(titulo) or print("  CARTÃO:", titulo, detalhes) or True
)
f.pode_ver = lambda: True
f.novo_pedido("teste")


def usar(nome, /, **dados):
    t = time.perf_counter()
    texto, erro = f.usar(nome, dados)
    print(f"{nome} {time.perf_counter() - t:.2f}s {'ERRO ' if erro else ''}{texto[:700]}", flush=True)
    assert not erro, texto
    return json.loads(texto)


def achar(titulo):
    limite = time.time() + 60
    while time.time() < limite:
        for j in usar("listar_janelas")["janelas"]:
            if j["titulo"] == titulo:
                return j["id"]
        time.sleep(1)
    raise AssertionError("a janela não abriu")


tampa = None
try:
    j = achar("Itens do Pedido")
    usar("ler_tela", janela=j)
    usar("olhar", janela=j)
    if os.environ.get("FOTOS"):
        import base64

        Path(os.environ["FOTOS"], "grade.jpg").write_bytes(base64.b64decode(f.imagem))
    foto = f.fotos[j]
    # Primeira célula: logo abaixo do título da coluna.
    usar("clicar_em", janela=j, x=60 * foto.escala, y=82 * foto.escala, descricao="primeira célula", tipo="simples")
    linhas = [["Água 20L", "50", "12,50"], ["Água 500ml", "10", "1,20"], ["Copo descartável", "3", "4,00"]]
    usar("digitar_tabela", janela=j, linhas=linhas, fim_da_linha="tab")
    usar("olhar", janela=j)
    if os.environ.get("FOTOS"):
        Path(os.environ["FOTOS"], "grade2.jpg").write_bytes(base64.b64decode(f.imagem))
    # Outra janela, sempre por cima, tapa o botão. Pela imagem ele recusa; pelo nome, clica mesmo assim.
    b = f.telas[j].botao("Gravar itens").caixa
    lugar = f"{round(b.largura) + 80}x{round(b.altura) + 40}+{round(b.x) - 40}+{round(b.y) - 20}"
    tapa = (
        "import ctypes, tkinter; ctypes.windll.shcore.SetProcessDpiAwareness(2); r = tkinter.Tk(); r.title('Tampa');"
        f"r.attributes('-topmost', 1); r.overrideredirect(1); r.geometry('{lugar}'); r.mainloop()"
    )
    for _ in range(3):  # de vez em quando, no servidor, a janela de apoio não abre
        tampa, limite = subprocess.Popen([sys.executable, "-c", tapa]), time.time() + 20
        while (livre := ponto_livre(b.x + b.largura / 2, b.meio, f._real(j))) and time.time() < limite:
            time.sleep(0.3)
        if not livre:
            break
        print("a janela que tapa o botão não abriu:", tampa.poll(), flush=True)
        tampa.kill()
    assert not livre, "a janela que tapa o botão não abriu"
    x, y = (b.x + b.largura / 2 - foto.x) * foto.escala, (b.meio - foto.y) * foto.escala
    pedido = {"janela": j, "x": x, "y": y, "descricao": "gravar", "tipo": "simples"}
    resposta, erro = f.usar("clicar_em", pedido)
    print("clicar_em coberto:", resposta[:200])
    assert erro and "outra janela por cima" in resposta
    usar("clicar", janela=j, botao="Gravar itens")
    tampa.kill()
    time.sleep(1)
    gravado = json.loads(saida.read_text(encoding="utf-8"))["itens"]
    print("GRAVADO:", gravado)
    assert gravado == linhas, "a grade ficou diferente"
    assert any("Gravar itens" in c for c in cartoes)
    # Pergunta de confirmação: o botão só responde quando ela fecha.
    r = usar("clicar", janela=j, botao="Excluir tudo")
    pergunta = next((x["id"] for x in r["janelas_novas"] if x["titulo"] == "Confirme"), None)
    assert pergunta, "não viu a pergunta que abriu"
    usar("ler_tela", janela=pergunta)
    sim = next(b.rotulo for b in f.telas[pergunta].botoes if b.rotulo in ("Yes", "Sim"))
    usar("clicar", janela=pergunta, botao=sim)
    time.sleep(1)
    assert "Tudo excluído" in json.dumps(usar("ler_tela", janela=j), ensure_ascii=False)
    print("GRADE OK")
finally:
    if tampa:
        tampa.kill()  # aberta, ela prenderia a saída do teste
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(programa.pid)], check=False, capture_output=True)
