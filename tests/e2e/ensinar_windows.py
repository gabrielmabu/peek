"""Ensinar no Windows de verdade: a "pessoa" usa mouse e teclado, o Piko olha, guarda e depois repete sozinho.

Uso: python tests/e2e/ensinar_windows.py
"""

import ctypes
import faulthandler
import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent.parent / "src"), str(AQUI.parent)]

from anthropic import Anthropic  # noqa: E402
from claude_falso import servir  # noqa: E402
from PySide6.QtCore import QPoint, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from piko import teclado  # noqa: E402
from piko.assistente.app import Assistente  # noqa: E402
from piko.mao import Mao  # noqa: E402
from piko.texto import normalizar  # noqa: E402

faulthandler.dump_traceback_later(320, exit=True)  # se travar, mostra onde
SAIDA = Path(os.environ["SAIDA"])
FOTOS = Path(os.environ.get("FOTOS", "."))
logging.getLogger("piko.aula").addHandler(logging.StreamHandler(sys.stdout))
logging.getLogger("piko.aula").setLevel(logging.DEBUG)
programa = subprocess.Popen(
    ["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / "erp_windows.ps1"), str(SAIDA)]
)
mao = Mao()


def janela(titulo, prazo=60):
    limite = time.time() + prazo
    while not (j := next((j for j in mao.janelas() if j.get("title") == titulo), None)):
        if time.time() > limite:
            raise RuntimeError(f"{titulo} não abriu")
        time.sleep(0.3)
    return j


mao.trazer_para_frente(janela("Contas a Receber")["id"])
app = QApplication([])
app.setQuitOnLastWindowClosed(False)
PERGUNTA = "O que muda de um título para o outro: só o número?"
endereco, _ = servir(lambda n, corpo: [{"type": "text", "text": PERGUNTA}])
a = Assistente(cliente=Anthropic(api_key="x", base_url=endereco, max_retries=0))
a.config.falar = False
a.mostrar()
f = a._ferramentas()
dito, problemas = [], []
a.respondeu.connect(lambda t: dito.append(t))
a.falhou.connect(lambda t: (print("FALHOU:", t), dito.append(t)))


def conferir(nome, certo, extra=""):
    print(f"  {'ok  ' if certo else 'FALHA'} {nome} {'' if certo else extra}", flush=True)
    if not certo:
        problemas.append(nome)


def gravados():
    if not SAIDA.exists():
        return []
    return [json.loads(x) for x in SAIDA.read_text(encoding="utf-8").splitlines()]


def foto(nome):
    QTimer.singleShot(
        0, app, lambda: app.primaryScreen().grabWindow(0).save(str(FOTOS / f"ensinar-{nome}.jpg"), "JPG", 80)
    )
    time.sleep(0.5)


def na_janela(fazer):
    """Na thread das janelas, como um clique no menu faria."""
    QTimer.singleShot(0, app, fazer)
    time.sleep(0.3)


def esperar(teste, prazo=20):
    limite = time.time() + prazo
    while time.time() < limite:
        if teste():
            return True
        time.sleep(0.1)
    return False


def no_balao(nome, onde=None):
    """Clique de mouse de verdade num botão do balão, ou da lista dos passos."""
    botao = getattr(onde or a.balao, nome)  # sim ou nao
    p = botao.mapToGlobal(QPoint(botao.width() // 2, botao.height() // 2)) * app.primaryScreen().devicePixelRatio()
    mao.clicar_no_ponto(p.x(), p.y())


def pedir(texto):
    """Como quem escreveu na caixinha: o sinal leva o pedido para a thread das janelas."""
    a.escrever.enviado.emit(texto)


def clicar(x, y, toque=False):
    """Como uma pessoa: leva o mouse, para e aperta. Um toque no touchpad solta o botão na mesma hora."""
    u = ctypes.windll.user32
    with teclado._pixels_reais():
        u.SetCursorPos(round(x), round(y))
        time.sleep(0.25)
        u.mouse_event(2, 0, 0, 0, 0)
        if not toque:
            time.sleep(0.08)
        u.mouse_event(4, 0, 0, 0, 0)
    time.sleep(0.8)  # ninguém clica mais rápido do que isto numa tela que abre outra


def meio(tela, nome):
    c = next(c for c in (*tela.botoes, *tela.campos) if normalizar(c.rotulo) == normalizar(nome))
    return c.caixa.x + c.caixa.largura / 2, c.caixa.meio


def a_pessoa_da_baixa():
    principal = janela("Contas a Receber")
    clicar(*meio(f._ler(principal["id"]), "Movimento"))
    x, y = meio(f._ler(principal["id"]), "Baixar título")
    print("  o Windows diz que ali é:", teclado._nome_no_ponto(round(x), round(y)), flush=True)
    clicar(x, y, toque=True)  # solta antes de dar para perguntar ao Windows o que havia ali
    aberta = janela("Baixar título", 10)
    tela = f._ler(aberta["id"])
    clicar(*meio(tela, "Número"))
    teclado.digitar("4512", aberta["pid"])
    time.sleep(0.5)
    teclado.tecla("tab", aberta["pid"])
    time.sleep(0.3)
    mao.teclas("down", aberta["id"], trazer=False)  # escolhe Ana pela lista, com o teclado
    time.sleep(0.6)
    clicar(*meio(tela, "Com juros"))
    foto("passos")
    clicar(*meio(tela, "Confirmar"))


def primeira_celula(j, tela):
    """Logo abaixo do título da primeira coluna."""
    (tabela,), vezes = tela.tabelas, j["bounds"]["width"] / 520  # em 150%, o Windows estica o programa de teste
    return tabela.x + 50 * vezes, tabela.y + 34 * vezes


def a_pessoa_do_pedido():
    principal = janela("Contas a Receber")
    clicar(*meio(f._ler(principal["id"]), "Movimento"))
    clicar(*meio(f._ler(principal["id"]), "Incluir"))
    aberta = janela("Pedido", 10)
    tela = f._ler(aberta["id"])
    clicar(*meio(tela, "Código"))
    teclado.digitar("10", aberta["pid"])
    time.sleep(0.4)
    teclado.tecla("enter", aberta["pid"])  # o programa acha o cliente e vai para a tabela
    time.sleep(0.8)
    clicar(*primeira_celula(aberta, tela))
    teclado.digitar("Água 20L", aberta["pid"])
    time.sleep(0.3)
    teclado.tecla("tab", aberta["pid"])
    time.sleep(0.3)
    teclado.digitar("30", aberta["pid"])
    time.sleep(0.3)
    teclado.tecla("tab", aberta["pid"])
    time.sleep(0.5)
    foto("itens")
    clicar(*meio(tela, "Gravar pedido"))


def pessoa():
    try:
        print("1. Faz pra eu ver", flush=True)
        pedir("vou te ensinar a baixar o título 4512")
        conferir("a lista da aula abriu", esperar(lambda: a.ensinando and a.painel.isVisible()))
        time.sleep(1.5)
        a_pessoa_da_baixa()
        time.sleep(1)
        no_balao("sim", a.painel)
        conferir("mostrou os passos para guardar", esperar(lambda: a.painel.modo == "conferindo"))
        time.sleep(0.5)
        foto("guardar")
        no_balao("sim", a.painel)
        conferir("aprendeu", esperar(lambda: dito and "Aprendi" in dito[-1]), str(dito))
        (licao,) = f.licoes.lista
        print("  LIÇÃO:", licao.descrever(), flush=True)
        passos = [(p.acao, normalizar(p.alvo), p.valor) for p in licao.passos]
        certos = [
            ("clicar", "movimento", ""),
            ("clicar", "baixar titulo", ""),
            ("escrever", "numero", "4512"),
            ("escrever", "vendedor", "Ana"),
            ("escrever", "com juros", "sim"),
            ("clicar", "confirmar", ""),
        ]
        conferir("os passos são os que ela fez", passos == certos, str(passos))
        conferir("o programa recebeu uma baixa", len(gravados()) == 1)

        print("2. Repete sozinho com outro número", flush=True)
        cartoes = []

        def cartao(titulo, detalhes, sempre):
            cartoes.append(titulo)
            print("  CARTÃO:", titulo, detalhes, flush=True)
            QTimer.singleShot(700, app, lambda: a.decidir("sim"))

        a.pergunta.connect(cartao)
        f.novo_pedido("baixa o título 9981")
        f.tarefas_ensinadas("baixa o título 9981")
        inicio = time.perf_counter()
        dados = {"licao": "l1", "valores": [{"campo": "Número", "valor": "9981"}], "do_passo": 1}
        saida, erro = f.usar("seguir_licao", dados)
        print(f"  {time.perf_counter() - inicio:.1f}s", saida[:300], flush=True)
        ultimo = gravados()[-1]
        conferir("repetiu com o número novo", not erro and ultimo.get("Número") == "9981", f"{saida} {ultimo}")
        conferir("e com o que é sempre igual", (ultimo.get("Vendedor"), ultimo.get("Com juros")) == ("Ana", True))
        conferir("pediu o cartão antes de confirmar", any("Confirmar" in t for t in cartoes))
        a.pergunta.disconnect(cartao)

        print("2b. Pedido com itens numa tabela", flush=True)
        pedir("vou te ensinar a lançar pedido")
        conferir("a lista da aula abriu", esperar(lambda: a.ensinando and a.painel.isVisible()))
        time.sleep(1.5)
        a_pessoa_do_pedido()
        no_balao("sim", a.painel)
        conferir("mostrou os passos para guardar", esperar(lambda: a.painel.modo == "conferindo"))
        time.sleep(0.5)
        foto("guardar-pedido")
        no_balao("sim", a.painel)
        conferir("aprendeu", esperar(lambda: "lançar pedido" in dito[-1]), str(dito))
        licao = next(x for x in f.licoes.lista if x.nome == "lançar pedido")
        print("  LIÇÃO:", licao.descrever(), flush=True)
        passos = [(p.acao, normalizar(p.alvo)) for p in licao.passos]
        certos = [
            ("clicar", "movimento"),
            ("clicar", "incluir"),
            ("escrever", "codigo"),
            ("completar", "escrever os itens na tabela"),
            ("clicar", "gravar pedido"),
        ]
        conferir("os itens viraram um passo", passos == certos, str(passos))
        codigo = next(p for p in licao.passos if p.acao == "escrever")
        resumo = (codigo.muda, codigo.depois, codigo.calcula)
        conferir("Enter e cliente ficaram no campo", resumo == (True, "enter", ("Cliente",)), str(codigo))
        a.pergunta.connect(cartao)
        f.novo_pedido("lança um pedido de 50 galões pra Padaria Sol")
        f.tarefas_ensinadas("lança um pedido")
        dados = {"licao": "l1", "valores": [{"campo": "Código", "valor": "20"}], "do_passo": 1}
        saida, erro = f.usar("seguir_licao", dados)
        conferir("parou para a IA escrever os itens", not erro and "do_passo 5" in saida, saida)
        aberta = janela("Pedido", 10)
        conferir("com o cursor na primeira célula", "o cursor já está" in saida and " 0”" in saida, saida)
        apelido = f._apelido(aberta["id"])
        tabela = {"janela": apelido, "linhas": [["Água 20L", "50"]], "fim_da_linha": "tab"}
        print("  ", f.usar("digitar_tabela", tabela)[0][:200], flush=True)
        saida, erro = f.usar("seguir_licao", {**dados, "do_passo": 5})
        ultimo = gravados()[-1]
        certo = {"evento": "pedido", "Cliente": "Padaria Sol", "itens": [["Água 20L", "50"]]}
        conferir("gravou o pedido com os itens", not erro and ultimo == certo, f"{saida} {ultimo}")
        a.pergunta.disconnect(cartao)

        print("3. Me mostra onde está", flush=True)
        j = janela("Contas a Receber")
        dpr = app.primaryScreen().devicePixelRatio()
        antes = len(gravados())
        pedir("vou te mostrar onde fica gerar remessa")
        conferir("a mira abriu", esperar(lambda: bool(a.quadro.miras)))
        time.sleep(0.6)
        cheio = mao.foto(j["id"], str(FOTOS / f"erp-{time.time():.0f}.png"))
        print("  foto:", cheio, flush=True)
        # O segundo botão do desenho, medido pelo primeiro texto da janela.
        x, y = b_desenho(j, dpr)
        mao.clicar_no_ponto(x, y)
        conferir("aprendeu o lugar", esperar(lambda: "gerar remessa" in dito[-1]), str(dito[-1:]))
        foto("lugar")
        conferir("mostrar não apertou nada", len(gravados()) == antes, str(gravados()[antes:]))
        lugar = next(x for x in f.licoes.lista if x.tipo == "onde")
        conferir("guardou a aparência", bool(lugar.alvo.lugar and lugar.alvo.lugar.figura), lugar.descrever())
        a.pergunta.connect(cartao)
        pedir("clica em gerar remessa")
        conferir(
            "clicou no lugar certo", esperar(lambda: gravados()[-1].get("botao") == "Gerar remessa"), str(gravados())
        )
        a.pergunta.disconnect(cartao)
        esperar(lambda: not a.ocupado)

        print("4. O tour, por escrito", flush=True)
        na_janela(a.comecar_tour)
        conferir("a caixa abriu com o cursor", esperar(lambda: a.escrever.isVisible() and a.escrever.isActiveWindow()))
        respostas = (
            "Coordenador comercial",
            "ERP, Excel",
            "baixar os títulos",
            "Contas a Receber, todo dia",
            "não",
            "não",
        )
        for i, resposta in enumerate(respostas):
            time.sleep(0.5)
            teclado.digitar(resposta, os.getpid())
            if i == 1:
                foto("tour")
            teclado.tecla("enter", os.getpid())
        conferir("guardou o que ela contou", esperar(lambda: a.tour is None and a.config.rotina.get("tarefas")))
        print("  ", a.config.pessoal().replace("\n", " | "), flush=True)
        time.sleep(0.5)
        no_balao("nao")
        conferir("ofereceu observar", esperar(lambda: "observar" in a.balao.texto.text()))
        foto("observar")
        no_balao("sim")
        conferir("está observando", esperar(lambda: bool(a.observador and a.observador.ligado)))
        conferir("perguntou o que falta", esperar(lambda: PERGUNTA in a.balao.texto.text() and a.escrever.isVisible()))
        foto("falta")
        esperar(lambda: not a.ocupado)

        print("5. Oferece ajuda sozinho", flush=True)
        ofertas = []
        a.sugestao.connect(lambda s: (ofertas.append(s), print("  SUGESTÃO:", s, flush=True)))
        na_janela(a.balao.hide)
        na_janela(a.escrever.hide)
        mao.trazer_para_frente(janela("Contas a Receber")["id"])
        for chave in ("sei:baixar o titulo", "sei:lancar pedido"):  # aqui interessa a repetição
            a.observador.senso.feitas[chave] = time.monotonic()
        for _ in range(3):
            tela = f._ler(janela("Contas a Receber")["id"])
            clicar(*meio(tela, "Movimento"))
            clicar(*meio(f._ler(janela("Contas a Receber")["id"]), "Excluir"))  # neste programa ele não faz nada
            clicar(*meio(tela, "Cadastros"))
        conferir("percebeu a repetição", esperar(lambda: any(s.tipo == "repetiu" for s in ofertas)), str(ofertas))
        conferir(
            "e ofereceu no balão", esperar(lambda: "Quer me ensinar" in a.balao.texto.text()), a.balao.texto.text()
        )
        foto("oferta")
    except Exception as erro:
        import traceback

        traceback.print_exc()
        problemas.append(repr(erro))
        foto("erro")
    finally:
        print("DITO:", dito, flush=True)
        app.exit(1 if problemas else 0)


def b_desenho(j, dpr):
    """O meio de “Gerar remessa”: o desenho fica 20 e 60 pontos para dentro da área da janela."""
    from ctypes import wintypes

    ponto = wintypes.POINT(0, 0)
    with teclado._pixels_reais():
        ctypes.windll.user32.ClientToScreen(ctypes.c_void_p(int(j["id"].removeprefix("w-"))), ctypes.byref(ponto))
    print("  área da janela:", ponto.x, ponto.y, j["bounds"], dpr, flush=True)
    vezes = j["bounds"]["width"] / 760  # o programa de teste não sabe da escala: o Windows estica o desenho
    return ponto.x + (20 + 10 + 136 + 60) * vezes, ponto.y + (60 + 40 + 18) * vezes


QTimer.singleShot(1500, lambda: threading.Thread(target=pessoa, daemon=True).start())
QTimer.singleShot(290000, lambda: (print("DEMOROU"), app.exit(2)))
codigo = app.exec()
subprocess.run(["taskkill", "/F", "/T", "/PID", str(programa.pid)], check=False, capture_output=True)
print("PROBLEMAS:", problemas)
print("ENSINAR OK" if not codigo else "ENSINAR FALHOU", flush=True)
os._exit(codigo)
