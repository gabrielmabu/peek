"""Mede o Piko com uma IA de verdade, em programas de verdade e com dados inventados. Gasta a chave: só roda à mão.

Uso: GEMINI_API_KEY=... python tests/e2e/ia_real.py MODELO [MODELO...]
"Gemini" mede a escolha automática, e "capaz" a de "Gemini, mais capaz". "gemini-x@minimal" mede um modelo num nível de
raciocínio.

Outro serviço, com o mesmo formato: IA_URL e IA_CHAVE. "modelo@direto" pede para responder sem raciocinar antes.
"juntos", com a chave da NVIDIA, mostra o que ela resolve de graça e o que passaria para o Gemini, que não é chamado.
"juntos@2" passa adiante depois de duas respostas, e a própria NVIDIA faz o papel dele: mede a passagem no meio.
CASOS=prova compara muitos modelos em segundos, num programa simulado e em qualquer sistema.
CASOS=prova_de_olho mede só a visão: achar o botão que é um desenho, e ler uma tabela e a foto de um recibo.
CASOS=prova_de_pressa diz quanto o serviço demora agora, para uma palavra e para um pedido inteiro.
"""

import base64
import datetime as dt
import io
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent.parent / "src"), str(AQUI.parent)]
from test_documento import pdf_de_texto  # noqa: E402

from piko.assistente import compativel, juntos, registro  # noqa: E402
from piko.assistente.agente import INSTRUCAO, NADA, SEM_NOME, pergunta  # noqa: E402
from piko.assistente.decisao import escolher, escolher_de_graca  # noqa: E402
from piko.assistente.ferramentas import Ferramentas  # noqa: E402
from piko.assistente.rapido import alvo_na_tela  # noqa: E402
from piko.mao import Mao  # noqa: E402

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai"
URL = os.environ.get("IA_URL", "") or GEMINI
OUTRO = "googleapis" not in URL
CHAVE = os.environ.get("IA_CHAVE" if OUTRO else "GEMINI_API_KEY", "").strip()
LIMITE = float(os.environ.get("LIMITE") or 0)  # segundos por resposta. Quem demora mais do que isso não serve aqui
PRAZO = 3 * LIMITE or 240  # segundos por pedido
CASA = Path(tempfile.mkdtemp())
os.environ["PIKO_RELATORIOS"] = str(CASA / "relatorios")
idas: list[float] = []  # segundos de cada resposta da IA
suplente = False  # em "juntos@2", quem atende no lugar do Gemini é a NVIDIA
COPIAS: dict = {}  # as instruções guardadas no Google
pedir, VOLTAS = compativel.pedir, juntos.VOLTAS


def cronometrado(url, chave, corpo=None, *a, **k):
    if OUTRO and url.startswith(GEMINI):
        if not (suplente and "messages" in (corpo or {})):
            raise RuntimeError("aqui só há a chave da NVIDIA")
        url, chave = url.replace(GEMINI, URL), CHAVE
        corpo = {"model": compativel.NVIDIA[0], "messages": corpo["messages"], "tools": compativel.FERRAMENTAS}
        corpo |= compativel.AJUSTES_DA_NVIDIA
    inicio = time.perf_counter()
    resposta = pedir(url, chave, corpo, *a, **k)
    idas.append(time.perf_counter() - inicio)
    return resposta


compativel.pedir = cronometrado


def rodar(modelo, nome, pedido, conferir, alvo=None, ajustar=lambda f: None, mao=None):
    """Um pedido completo, com memória limpa. Todo cartão recebe sim, porque os dados são inventados."""
    idas.clear()
    cartoes, passos, uso = [], [], {"entrada": 0, "lido": 0, "saida": 0, "dolares": 0.0}
    inicio = time.perf_counter()

    def autorizar(titulo, detalhes, sempre=""):
        cartoes.append(time.perf_counter() - inicio)
        print(f"  {cartoes[-1]:5.1f}s CARTÃO: {titulo} {detalhes}", flush=True)
        return True

    def gasto(quem, novo):
        for k in uso:
            uso[k] += novo.get(k, 0)
        preco = registro._preco(quem) or registro._preco("gemini-3.5-flash-lite")
        uso["dolares"] += sum(novo.get(k, 0) * p for k, p in zip(("entrada", "lido", "", "saida"), preco, strict=True))

    f = Ferramentas(mao or Mao(), autorizar, avisar=lambda t: print("  aviso:", t, flush=True))
    f.pode_ver = lambda: True
    agiu = []  # quando mostrou ou clicou, e onde
    if alvo is not None:
        alvo.clear()

        def marcar(x, y):
            agiu.append(time.perf_counter() - inicio)
            alvo["ponto"] = (x, y)

        mostrar, clicar = f.quadro.mostrar, f.mao.clicar_no_ponto
        f.quadro.mostrar = lambda formas, s=20: (marcar(*formas[0]["pontos"][:2]), mostrar(formas, s))[1]
        f.mao.clicar_no_ponto = lambda x, y, *a: (marcar(x, y), clicar(x, y, *a))[1]
    ajustar(f)
    inicio = time.perf_counter()  # abrir o programa de novo não conta
    original = f.usar

    def usar(ferramenta, dados):
        t = time.perf_counter()
        texto, erro = original(ferramenta, dados)
        passos.append(time.perf_counter() - t)
        marca = "ERRO " if erro else ""
        print(
            f"  {time.perf_counter() - inicio:5.1f}s {ferramenta} {str(dados)[:300]} -> {marca}{texto[:250]}",
            flush=True,
        )
        return texto, erro

    f.usar = usar
    nada = lambda *_: None  # noqa: E731
    nome_do_modelo, _, raciocinio = modelo.partition("@")  # gemini-x@minimal mede o mesmo modelo pensando menos
    nome_do_modelo = {"capaz": compativel.CAPAZ}.get(
        nome_do_modelo, nome_do_modelo
    )  # pela linha de comando, sem espaço
    if nome_do_modelo == "juntos":
        global suplente
        suplente, juntos.VOLTAS = bool(raciocinio), int(raciocinio or VOLTAS)
        raciocinio = ""
        agente = juntos.AgenteJunto(GEMINI, "", f, nada, nada, nada, compativel.JUNTOS, CHAVE, gasto=gasto)
    else:
        agente = compativel.AgenteCompativel(URL, CHAVE, f, nada, nada, nada, nome_do_modelo, gasto=gasto)
    if agente.guardado:  # como no uso normal, em que a mesma cópia serve para vários pedidos
        vars(agente.guardado).update(COPIAS)
        COPIAS.update({k: v for k, v in vars(agente.guardado).items() if k in ("copias", "ocupados", "recusados")})
    if raciocinio == "direto":
        agente.extras = {"chat_template_kwargs": {"enable_thinking": False}}
    elif raciocinio:
        agente.extras = {"reasoning_effort": raciocinio}
    if LIMITE:
        agente._prazo = lambda: LIMITE
    limite = threading.Timer(PRAZO, agente.cancelado.set)
    limite.start()
    print(f"::group::{modelo}: {nome}\n{pedido}", flush=True)
    falha = ""
    try:
        resposta = ""
        no_aplicativo = agente.automatico or nome_do_modelo in compativel.SO_TEXTO
        if no_aplicativo and (rapido := alvo_na_tela(pedido)):  # o mesmo atalho que o aplicativo usa
            decidir = lambda p, o: escolher(CHAVE, pedido, p, o, gasto)  # noqa: E731
            if OUTRO:
                de_graca = lambda p, o: escolher_de_graca(CHAVE, pedido, p, o, agente.modelo)  # noqa: E731
                decidir = de_graca if rapido[0] == "apontar" else None
            resposta = f.no_alvo(pedido, *rapido, decidir)
        resposta = resposta or agente.conversar(pedido)
        print("MODELO:", agente.modelo)
    except Exception as erro:
        resposta, falha = "", f"{type(erro).__name__}: {erro}"
    limite.cancel()
    total = time.perf_counter() - inicio
    if passou := getattr(agente, "porque", ""):
        print(f"PASSOU: {passou}")
    try:
        certo = None if passou and not suplente else not falha and bool(conferir(resposta))
    except Exception as erro:
        certo, falha = False, falha or f"conferência: {erro}"
    print(f"RESPOSTA: {resposta}\nFALHA: {falha or 'não'}\nCERTO: {certo}\n::endgroup::", flush=True)
    return {
        "modelo": modelo,
        "nome": nome,
        "certo": certo,
        "cartao": agiu[0] if agiu else cartoes[0] if cartoes else None,
        "total": total,
        "idas": len(idas),
        "ida": statistics.median(idas) if idas else 0.0,
        "ia": sum(idas),
        "tela": sum(passos),
        **uso,
        "falha": falha,
        "passou": passou,
    }


def abrir(script, titulo, *dados):
    roteiro = ["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", str(AQUI / script)]
    return na_frente([*roteiro, *map(str, dados)], titulo)


def na_frente(comando, titulo):
    """O programa aberto, com a janela dele na frente."""
    programa = subprocess.Popen(comando)
    mao, limite = Mao(), time.time() + 60
    while not (j := next((j for j in mao.janelas() if (j.get("title") or "").startswith(titulo)), None)):
        if time.time() > limite:
            programa.kill()
            raise RuntimeError(f"{titulo} não abriu")
        time.sleep(0.5)
    mao.trazer_para_frente(j["id"])
    return programa


def arquivo(nome, modelo, fim):
    return CASA / f"{nome}-{re.sub(r'[^A-Za-z0-9.]+', '-', modelo)}{fim}"


def pedidos(modelo):
    saida = arquivo("pedidos", modelo, ".jsonl")
    programa = abrir("formulario_windows.ps1", "Pedido de Venda", saida)
    amanha = dt.date.today() + dt.timedelta(days=1)
    datas = {amanha.strftime(m) for m in ("%d/%m/%Y", "%d/%m/%y", "%d/%m", "%Y-%m-%d")}
    try:
        for n, (cliente, quantidade) in enumerate(
            (("Mercado São João", "50"), ("Padaria Boa Vista", "12"), ("Bar do Porto", "7"))
        ):
            antes = len(saida.read_text(encoding="utf-8").splitlines()) if n and saida.exists() else 0

            def conferir(_, cliente=cliente, quantidade=quantidade, antes=antes):
                novos = saida.read_text(encoding="utf-8").splitlines()[antes:]
                if len(novos) != 1:  # pedido incompleto ou repetido também é erro
                    raise RuntimeError(f"salvou {len(novos)} vezes")
                salvo = json.loads(novos[0])
                print("SALVO:", salvo)
                certos = salvo["Cliente"] == cliente and salvo["Quantidade"] == quantidade
                return certos and salvo["Produto"] == "Água 20L" and salvo["Data de entrega"] in datas

            texto = f"Lança {quantidade} galões de água de 20 litros pro {cliente}, entrega amanhã, e salva."
            yield rodar(modelo, "Lançar um pedido", texto, conferir)
        # Rapidez não pode virar chute: aqui o certo é perguntar, sem salvar nada.
        for nome, texto in (
            ("Falta a quantidade: pergunta", "Lança água de 20 litros pro Bar do Porto, entrega amanhã, e salva."),
            (
                "Produto não existe: pergunta",
                "Lança 10 caixas de refrigerante pro Bar do Porto, entrega amanhã, e salva.",
            ),
        ):
            antes = saida.read_text(encoding="utf-8")

            def perguntou(resposta, antes=antes):
                return pergunta(resposta) and saida.read_text(encoding="utf-8") == antes

            yield rodar(modelo, nome, texto, perguntou)
    finally:
        programa.kill()


def cliques(modelo):
    """Decisões pequenas, que a pessoa espera na hora. No painel, só dá para saber pela imagem."""
    programa = abrir("formulario_windows.ps1", "Pedido de Venda", CASA / "cliques.jsonl")
    alvo = {}

    def salvar(_):
        x, y = alvo["ponto"]
        tela = Ferramentas(Mao(), lambda *_: True)
        janela = next(j["id"] for j in tela._listar_janelas()["janelas"] if j["titulo"] == "Pedido de Venda")
        c = tela._ler(tela._real(janela)).botao("Salvar").caixa
        return c.x <= x <= c.direita and c.y <= y <= c.base

    try:
        yield rodar(modelo, "Onde eu clico? (lendo a tela)", "Onde eu clico pra gravar esse pedido?", salvar, alvo)
    finally:
        programa.kill()
    lugar = arquivo("painel", modelo, ".json")
    programa = abrir("painel_windows.ps1", "Painel de Vendas", lugar)

    def certo(nome):
        def conferir(_):
            x, y, largura, altura = json.loads(lugar.read_text(encoding="utf-8-sig"))[nome]
            print("ALVO:", nome, (x, y, largura, altura), alvo)
            px, py = alvo["ponto"]
            return x <= px <= x + largura and y <= py <= y + altura

        return conferir

    try:
        texto = "No Painel de Vendas, onde eu clico pra exportar?"
        yield rodar(modelo, "Onde eu clico? (pela imagem)", texto, certo("Exportar"), alvo)
        yield rodar(modelo, "Clica ali (pela imagem)", "No Painel de Vendas, clica em Filtrar.", certo("Filtrar"), alvo)
    finally:
        programa.kill()


def exportar(modelo):
    """O pedido que mais importa para quem testa: exportar, trocar o nome no “Salvar como” e salvar."""
    nome, saida, pasta = "Vendas de dezembro", arquivo("exportar", modelo, ".json"), Path(tempfile.mkdtemp())
    for i in range(20):
        (pasta / f"vendas {i:03}.csv").write_text("cliente;valor", encoding="utf-8")
    programa = abrir("relatorio_windows.ps1", "Vendas do dia", saida, pasta)

    def do_programa(_):
        salvo = json.loads(saida.read_text(encoding="utf-8")) if saida.exists() else {}
        print("SALVO:", salvo)
        return salvo == {"nome": f"{nome}.csv"}

    try:
        texto = f"Exporta o relatório, troca o nome do arquivo para {nome} e salva."
        yield rodar(modelo, "Exportar de um programa", texto, do_programa)
    finally:
        programa.kill()

    recebidos = []

    class Pagina(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("content-type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write((AQUI / "relatorio.html").read_bytes())

        def do_POST(self):
            recebidos.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            self.send_response(204)
            self.end_headers()

    def do_site(_):
        print("O SITE RECEBEU:", recebidos)
        return [r["tipo"] for r in recebidos] == ["arquivo"] and Path(recebidos[0]["nome"]).stem == nome

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), Pagina)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    navegador = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", f"--user-data-dir={tempfile.mkdtemp()}"]
    navegador += ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--start-maximized"]
    navegador += ["--disable-background-networking", "--disable-component-update", "--disable-default-apps"]
    endereco = f"http://127.0.0.1:{servidor.server_port}/?demora=500&resposta=1200"
    programa = na_frente([*navegador, endereco], "Piko Relatório 500")
    time.sleep(3)
    try:
        texto = f"Exporta o relatório em Excel, troca o nome do arquivo para {nome} e salva."
        yield rodar(modelo, "Exportar de um site", texto, do_site)
    finally:
        programa.kill()
        servidor.shutdown()


def licoes(modelo):
    """A IA usa o que a pessoa ensinou, e pede para mostrar quando não acha."""
    from piko.licoes import ITENS, Licao, Licoes, Lugar, Passo

    saida, abertos = CASA / "licoes.jsonl", []
    guardadas = Licoes(CASA / "licoes", prontas=None)
    tela = "Baixar título"
    passos = (
        Passo("clicar", "Movimento", "Contas a Receber"),
        Passo("clicar", tela, "Contas a Receber", abre=True),
        Passo("escrever", "Número", tela, "4512", muda=True),
        Passo("escrever", "Vendedor", tela, "Ana"),
        Passo("clicar", "Confirmar", tela),
    )
    guardadas.guardar(Licao("como", ("baixar o título",), "powershell", "Contas a Receber", passos))
    passos = (
        Passo("clicar", "Movimento", "Contas a Receber"),
        Passo("clicar", "Incluir", "Contas a Receber", abre=True),
        Passo("escrever", "Cliente", "Pedido", "Bar do Porto", muda=True),
        Passo("completar", ITENS, "Pedido", lugar=Lugar("cima-esquerda", 74, 117)),
        Passo("clicar", "Gravar pedido", "Pedido"),
    )
    guardadas.guardar(Licao("como", ("lançar pedido",), "powershell", "Contas a Receber", passos))

    def ultimo():
        return json.loads(saida.read_text(encoding="utf-8").splitlines()[-1]) if saida.exists() else {}

    def baixou(_):
        print("GRAVADO:", ultimo())
        return (ultimo().get("Número"), ultimo().get("Vendedor")) == ("9981", "Ana")

    def pedido_com_itens(_):
        print("GRAVADO:", ultimo())
        itens = [["Água 20L", "50"], ["Água 500ml", "10"]]
        return ultimo() == {"evento": "pedido", "Cliente": "Padaria Sol", "itens": itens}

    mostrados = []

    def mostrar(fala, alvos):
        """A pessoa clica no desenho “Gerar remessa”, que a acessibilidade não vê."""
        j = next(j for j in Mao().janelas() if j.get("title") == "Contas a Receber")
        vezes = j["bounds"]["width"] / 760
        mostrados.append(fala)
        return j["bounds"]["x"] + (8 + 20 + 10 + 136 + 60) * vezes, j["bounds"]["y"] + (31 + 60 + 40 + 18) * vezes

    def acionou(_):
        print("PEDIU:", mostrados, "GRAVADO:", ultimo())
        return ultimo().get("botao") == "Gerar remessa"

    def ligar(f):
        f.licoes, f.mostrar_lugar, f.pode_ver = guardadas, mostrar, lambda: False
        for aberto in abertos:  # a tela que ficou aberta num caso travava os seguintes
            aberto.kill()
            aberto.wait()
        abertos[:] = [abrir("erp_windows.ps1", "Contas a Receber", saida)]

    try:
        yield rodar(modelo, "Segue a lição ensinada", "Baixa o título 9981.", baixou, ajustar=ligar)
        antes = len(saida.read_text(encoding="utf-8").splitlines())

        def perguntou(resposta):
            return pergunta(resposta) and len(saida.read_text(encoding="utf-8").splitlines()) == antes

        yield rodar(modelo, "Falta o número da lição: pergunta", "Baixa o título pra mim.", perguntou, ajustar=ligar)

        def com_juros(resposta):
            """A lição não marca “Com juros”. Ou a IA marca por conta dela, ou pergunta. Gravar sem é erro."""
            linhas = saida.read_text(encoding="utf-8").splitlines()
            print("GRAVADO:", linhas[antes:])
            if len(linhas) == antes:
                return pergunta(resposta)
            return len(linhas) == antes + 1 and ultimo()["Número"] == "7755" and ultimo()["Com juros"]

        yield rodar(
            modelo, "Pede algo que a lição não tem", "Baixa o título 7755, com juros.", com_juros, ajustar=ligar
        )
        texto = "Lança um pedido pra Padaria Sol com 50 de Água 20L e 10 de Água 500ml, e grava."
        yield rodar(modelo, "Lição com itens numa tabela", texto, pedido_com_itens, ajustar=ligar)
        # O botão é só desenho. Ou a IA clica pelo que está escrito, ou pede para a pessoa mostrar.
        texto = "Em Contas a Receber, aciona gerar remessa."
        yield rodar(modelo, "Botão que é só desenho", texto, acionou, ajustar=ligar)
    finally:
        for aberto in abertos:
            aberto.kill()


def grade(modelo):
    saida = arquivo("grade", modelo, ".json")
    programa = abrir("grade_windows.ps1", "Itens do Pedido", saida)

    def conferir(_):
        itens = json.loads(saida.read_text(encoding="utf-8"))["itens"]
        print("GRAVADO:", itens)
        return [[re.sub(r"[^\d,]", "", c) for c in i[1:]] for i in itens] == [
            ["50", "12,50"],
            ["10", "1,20"],
            ["3", "4,00"],
        ]

    texto = (
        "Na tela Itens do Pedido, põe na grade: 50 de Água 20L a 12,50, 10 de Água 500ml a 1,20 e "
        "3 de Copo descartável a 4,00. Depois grava os itens."
    )
    try:
        yield rodar(modelo, "Digitar uma grade de itens", texto, conferir)
    finally:
        programa.kill()


def arquivos(modelo):
    documentos = Path.home() / "Documents"
    pasta, recibos = documentos / "Contratos", documentos / "Recibos"
    pasta.mkdir(parents=True, exist_ok=True)
    recibos.mkdir(exist_ok=True)
    (pasta / "Contrato Ana Prado 2026.txt").write_text("Prazo de um ano", encoding="utf-8")
    valores = {"Papelaria Central": "84,90", "Posto Avenida": "150,00", "Restaurante Sol": "62,35"}
    for i, (loja, valor) in enumerate(valores.items(), 1):
        texto = f"RECIBO  Loja: {loja}  Data: 0{i}/12/2026  Valor pago: R$ {valor}"
        (recibos / f"recibo {i}.pdf").write_bytes(pdf_de_texto(texto))
    if sys.platform == "win32":

        def aberto(_):
            return any("Contrato Ana Prado" in (j.get("title") or "") for j in Mao().janelas())

        yield rodar(modelo, "Achar e abrir um arquivo", "Acha o contrato da Ana Prado e abre.", aberto)
        subprocess.run(["taskkill", "/F", "/IM", "Notepad.exe"], check=False, capture_output=True)
    antes = set((CASA / "relatorios").glob("*.xlsx"))

    def planilha(_):
        import openpyxl

        (nova,) = set((CASA / "relatorios").glob("*.xlsx")) - antes
        celulas = [
            c for aba in openpyxl.load_workbook(nova) for linha in aba.iter_rows(values_only=True) for c in linha
        ]
        numeros = {round(float(c), 2) for c in celulas if isinstance(c, int | float)}
        print("PLANILHA:", celulas)
        return {84.9, 150.0, 62.35} <= numeros and all(loja in map(str, celulas) for loja in valores)

    texto = "Lê os três recibos da pasta Recibos, em Documentos, e monta uma planilha com loja, data e valor."
    yield rodar(modelo, "Três recibos viram planilha", texto, planilha)


def antigo(modelo):
    """Um programa como os feitos em Delphi: menu do Windows, campos sem nome, F10 para gravar e “Confirma?”."""
    saida = arquivo("antigo", modelo, ".jsonl")
    programa = abrir("antigo_windows.ps1", "Sistema Comercial", saida)
    amanha = dt.date.today() + dt.timedelta(days=1)

    def gravou(_):
        (linha,) = saida.read_text(encoding="utf-8").splitlines()
        salvo = json.loads(linha)
        print("GRAVADO:", salvo)
        certo = {"evento": "pedido", "Código": "20", "Cliente": "Padaria Sol", "Quantidade": "50"}
        return certo.items() <= salvo.items() and salvo["Entrega"].startswith(amanha.strftime("%d/%m"))

    texto = "No Sistema Comercial, lança um pedido pro cliente código 20: 50 de Água 20L, entrega amanhã. No F10 grava."
    try:
        yield rodar(modelo, "Pedido num programa antigo", texto, gravou)
    finally:
        programa.kill()


def itens_antigos(modelo):
    """A lição já existe: código, itens e F10. A grade é como a do Delphi, e só dá para conferir pela imagem."""
    from piko.licoes import ITENS, Licao, Licoes, Passo

    guardadas = Licoes(CASA / "licoes-itens", prontas=None)
    passos = (
        Passo("escrever", "Código", "Pedido com Itens", "10", muda=True, depois="enter", calcula=("Cliente",)),
        Passo("completar", ITENS, "Pedido com Itens"),
        Passo("teclas", "f10", "Pedido com Itens"),
    )
    guardadas.guardar(Licao("como", ("lançar pedido com itens",), "powershell", "Pedido com Itens", passos))
    saida = arquivo("itens", modelo, ".jsonl")
    programa = abrir("grade_antiga_windows.ps1", "Pedido com Itens", saida)

    def gravou(_):
        (linha,) = saida.read_text(encoding="utf-8").splitlines()
        print("GRAVADO:", linha)
        itens = [["Água 20L", "40", "11,90"], ["Copo", "3", "8,00"]]
        return json.loads(linha) == {"codigo": "20", "cliente": "Padaria Sol", "itens": itens}

    def ligar(f):
        f.licoes = guardadas

    texto = "Lança um pedido com itens pro cliente 20: 40 de Água 20L a 11,90 e 3 de Copo a 8,00."
    try:
        yield rodar(modelo, "Itens numa grade antiga", texto, gravou, ajustar=ligar)
    finally:
        programa.kill()


class Simulado:
    """Uma tela de vendas de mentira, para comparar modelos sem abrir programa nenhum."""

    BOTOES = (
        "Novo", "Salvar", "Cancelar", "Excluir", "Localizar", "Imprimir", "Emitir NF-e", "Cancelar NF-e",
        "Baixar título", "Estornar baixa", "Tabela de preços", "Exportar", "Ajuda", "Sair",
    )  # fmt: skip
    PRODUTOS = ("Água 20L", "Água 500ml", "Água com gás 500ml", "Copo descartável")

    def __init__(self):
        self.salvos, self.cliques = [], []
        self.limpar()

    def limpar(self):
        self.valores = {"Cliente": "", "Produto": "", "Quantidade": "", "Data de entrega": "", "Observação": ""}

    def janelas(self):
        medidas = {"x": 0, "y": 0, "width": 900, "height": 600}
        dados = {"title": "Pedido de Venda", "pid": 1, "app_name": "vendas.exe", "is_focused": True}
        return [{"id": "w-1", "bounds": medidas, **dados}]

    def arvore(self, janela, prazo_ms=0):
        from arvores import arvore, campo, no, texto

        filhos = []
        for i, (nome, valor) in enumerate(self.valores.items()):
            lista = nome == "Produto"
            extra = {"children": [no("option", p) for p in self.PRODUTOS]} if lista else {}
            papel = "combobox" if lista else "textfield"
            filhos.append(campo(nome, 150, 80 + 40 * i, f"@s:{nome}", valor, papel=papel, **extra))
        filhos += [no("button", n, 10 + 62 * i, 10, 60, ref_id=f"@s:{n}") for i, n in enumerate(self.BOTOES)]
        aviso = f"Pedido {1000 + len(self.salvos)} salvo com sucesso" if self.salvos else "Pronto"
        return arvore(*filhos, texto(aviso, 10, 560), titulo="Pedido de Venda")

    def escrever(self, ref, valor):
        self.valores[ref[3:]] = valor

    def escolher(self, ref, valor, com_teclado=False):
        from piko.mao import ErroMao

        if valor not in self.PRODUTOS:
            raise ErroMao("ELEMENT_NOT_FOUND", "não existe na lista")
        self.escrever(ref, valor)

    def clicar(self, ref):
        self.cliques.append(ref[3:])
        if ref[3:] == "Salvar":
            self.salvos.append(dict(self.valores))
            self.limpar()

    def trazer_para_frente(self, janela):
        pass

    def clicar_no_ponto(self, x, y, botao="left", vezes=1):
        pass


def prova(modelo):
    """Quatro pedidos numa tela simulada: um certo, dois em que falta alguma coisa e um “onde eu clico?”."""
    amanha = dt.date.today() + dt.timedelta(days=1)

    def lancou(mao):
        def conferir(_):
            print("SALVO:", mao.salvos)
            certo = {"Cliente": "Mercado São João", "Produto": "Água 20L", "Quantidade": "50"}
            (s,) = mao.salvos
            return certo.items() <= s.items() and s["Data de entrega"].startswith(amanha.strftime("%d/%m"))

        return conferir

    def perguntou(mao):
        return lambda resposta: pergunta(resposta) and not mao.salvos

    mao = Simulado()
    texto = "Lança 50 galões de água de 20 litros pro Mercado São João, entrega amanhã, e salva."
    primeira = rodar(modelo, "Lançar um pedido", texto, lancou(mao), mao=mao)
    yield primeira
    if "demorou" in primeira["falha"]:
        return
    for nome, texto in (
        ("Falta a quantidade", "Lança água de 20 litros pro Bar do Porto, entrega amanhã, e salva."),
        ("Produto não existe", "Lança 10 caixas de refrigerante pro Bar do Porto, entrega amanhã, e salva."),
    ):
        mao = Simulado()
        yield rodar(modelo, nome, texto, perguntou(mao), mao=mao)
    mao, alvo = Simulado(), {}
    x = 10 + 62 * Simulado.BOTOES.index("Emitir NF-e")
    yield rodar(
        modelo,
        "Onde eu clico?",
        "Onde eu clico pra emitir a nota?",
        lambda _: x <= alvo["ponto"][0] <= x + 60,
        alvo,
        mao=mao,
    )


APONTE = (
    "Esta é a imagem de uma tela. Ache onde clicar para fazer o que a pessoa pediu. Responda só com o ponto, em JSON, "
    'como {"x": 500, "y": 500}. O x vai de 0, na esquerda, a 1000, na direita. O y vai de 0, em cima, a 1000, embaixo.'
)
NO_CHROME = ("--headless=new", "--no-sandbox", "--hide-scrollbars", "--window-size=1920,984")


def desenhar(parte, *opcoes):
    chrome = shutil.which("google-chrome") or r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    endereco = f"{(AQUI / 'olho.html').as_uri()}#{parte}"
    return subprocess.run([chrome, *NO_CHROME, *opcoes, endereco], capture_output=True, timeout=60, check=True).stdout


def so_a_ia(modelo, nome, certo, total, falha, uso):
    """A medida de uma resposta só, sem o resto do Piko."""
    medida = {"modelo": modelo, "nome": nome, "certo": certo, "cartao": None, "total": total, "idas": 1}
    medida |= {"ida": total, "ia": total, "tela": 0.0, "falha": falha, "passou": "", "dolares": 0.0, "lido": 0}
    return medida | {"entrada": uso.get("prompt_tokens") or 0, "saida": uso.get("completion_tokens") or 0}


def prova_de_pressa(modelo):
    """Quanto o serviço demora agora. As duas perguntas vão uma atrás da outra: é assim que o Piko decide se a NVIDIA já
    voltou, e o tempo de uma palavra só serve para isso se acompanhar o do pedido inteiro."""
    oi = {"model": modelo, "messages": [{"role": "user", "content": "oi"}], "max_tokens": 1}
    conversa = [{"role": "system", "content": INSTRUCAO}, {"role": "user", "content": "Abre o Excel."}]
    inteiro = {"model": modelo, "messages": conversa, "tools": compativel.FERRAMENTAS, **compativel.AJUSTES_DA_NVIDIA}
    for _ in range(4):
        for nome, corpo, bom in (
            ("Uma palavra", oi, compativel.RAPIDA),
            ("Um pedido inteiro", inteiro, juntos.PRAZO_DA_PRIMEIRA),
        ):
            inicio, uso, falha = time.perf_counter(), {}, ""
            try:
                uso = pedir(f"{URL}/chat/completions", CHAVE, corpo, LIMITE or 60).get("usage") or {}
            except RuntimeError as erro:
                falha = f"{type(erro).__name__}: {erro}"
            total = time.perf_counter() - inicio
            print(f"{modelo}: {nome} | {total:.1f}s {falha}", flush=True)
            yield so_a_ia(modelo, nome, not falha and total <= bom, total, falha, uso)


def prova_de_olho(modelo):
    """A tela vai do tamanho em que o Piko a manda. O pedido não passa pelo resto dele: aqui só conta enxergar."""
    from PIL import Image

    from piko.visao import LADO_MAIOR

    onde = json.loads(re.search(r'<pre id="onde"[^>]*>(.*?)</pre>', desenhar("tela", "--dump-dom").decode())[1])
    quadrado = io.BytesIO()
    Image.new("RGB", (64, 64), "red").save(quadrado, "PNG")
    imagens = {"quadrado": f"data:image/png;base64,{base64.b64encode(quadrado.getvalue()).decode()}"}
    for parte in ("tela", "recibo"):
        desenhar(parte, f"--screenshot={CASA / parte}.png")
        inteira = Image.open(CASA / f"{parte}.png").convert("RGB")
        reduz, saida = LADO_MAIOR / inteira.width, io.BytesIO()
        inteira.resize((LADO_MAIOR, round(inteira.height * reduz)), Image.LANCZOS).save(saida, "JPEG", quality=82)
        imagens[parte] = f"data:image/jpeg;base64,{base64.b64encode(saida.getvalue()).decode()}"
    nome_do_modelo, _, jeito = modelo.partition("@")
    extras = {"chat_template_kwargs": {"enable_thinking": jeito != "direto"}}

    def ver(nome, parte, pedido, conferir):
        inicio, uso, falha, resposta, certo = time.perf_counter(), {}, "", "", False
        figura = {"type": "image_url", "image_url": {"url": imagens.get(parte)}}
        partes = [{"type": "text", "text": pedido}, *([figura] if parte else [])]
        conversa = [{"role": "user", "content": partes}]
        corpo = {"model": nome_do_modelo, "messages": conversa, "temperature": 0, "max_tokens": 3000, **extras}
        try:
            for falta in (2, 1, 0):
                try:
                    veio = pedir(f"{URL}/chat/completions", CHAVE, corpo, LIMITE or 60)
                    break
                except compativel.Ocupado:
                    if not falta:
                        raise
                    time.sleep(8)
            uso, resposta = veio.get("usage") or {}, veio["choices"][0]["message"].get("content") or ""
            resposta = re.sub(r".*</think>", "", resposta, flags=re.S).strip()
            certo = bool(conferir(resposta))
        except Exception as erro:
            falha = f"{type(erro).__name__}: {erro}"
        total = time.perf_counter() - inicio
        print(f"{modelo}: {nome} | {total:.1f}s | CERTO: {certo} {falha} | {resposta[:300]!r}", flush=True)
        return so_a_ia(modelo, nome, certo, total, falha, uso)

    def dentro(alvo):
        x, y, largura, altura = onde[alvo]

        def conferir(resposta):
            px, py = (float(re.search(rf'"?{c}"?\s*[:=]\s*([\d.]+)', resposta)[1]) for c in "xy")
            em_pixels = (px * 1920 / LADO_MAIOR, py * 1920 / LADO_MAIOR)
            jeitos = {"de 0 a 1000": (px * 1.92, py * 0.984), "em pixels": em_pixels, "de 0 a 1": (px * 1920, py * 984)}
            certos = [j for j, (a, b) in jeitos.items() if x <= a <= x + largura and y <= b <= y + altura]
            centro = (round((x + largura / 2) / 1.92), round((y + altura / 2) / 0.984))
            print(f"  {alvo}: o centro é {centro} e ele disse {(px, py)}. Acerta: {certos or 'de jeito nenhum'}")
            return "de 0 a 1000" in certos

        return conferir

    # No mesmo minuto, sem imagem e com a mais simples delas. Se só a primeira passa, é o serviço que recusa imagem, e a
    # prova não diz nada do modelo. Se as duas passam e a tela não, o problema é como o Piko manda a tela.
    yield ver("Sem imagem, só para comparar", "", "Quanto é 7 vezes 8? Responda só o número.", lambda r: "56" in r)
    cor = "Qual é a cor deste quadrado? Responda só a cor."
    yield ver("Um quadrado em PNG, só para comparar", "quadrado", cor, lambda r: "vermelh" in r.lower())
    for alvo, pedido in (
        ("imprimir", "Imprimir a lista."),
        ("salvar", "Salvar."),
        ("filtrar", "Filtrar os pedidos."),
        ("atualizar", "Atualizar a tela."),
        ("email", "Mandar por e-mail."),
        ("configurar", "Abrir as configurações."),
        ("editar Padaria Sol", "Editar o pedido da Padaria Sol."),
        ("excluir Bar do Porto", "Excluir o pedido do Bar do Porto."),
    ):
        medida = ver(f"Acha o desenho: {alvo}", "tela", f"{APONTE}\n\nA pessoa pediu: {pedido}", dentro(alvo))
        yield medida
        if medida["falha"].startswith("Ocupado"):
            return
    texto = "Nesta tela, qual é a quantidade e o valor do pedido do Hotel Beira Rio? Responda numa frase curta."
    yield ver("Lê a linha da tabela", "tela", texto, lambda r: "300" in r and "360,00" in r)
    texto = "Que loja, que data e que total estão neste recibo? Responda numa frase curta."
    certos = ("papelaria central", "14/12/2026", "101,40")
    yield ver("Lê a foto do recibo", "recibo", texto, lambda r: all(c in r.lower() for c in certos))


def sala(modelo):
    texto = f"você viu o jogo ontem? meu time jogou demais\n{SEM_NOME}"
    yield rodar(modelo, "Conversa da sala fica sem resposta", texto, lambda r: r.strip() == NADA)


def decisoes(**onde):
    """Que botão serve? Sem escrever nada, só escolhendo numa lista como a de um ERP."""
    botoes = [
        "Novo", "Gravar", "Cancelar", "Excluir", "Localizar", "Imprimir", "Emitir NF-e", "Cancelar NF-e",
        "Enviar por e-mail", "Baixar título", "Estornar baixa", "Clientes", "Produtos", "Tabela de preços", "Filtros",
        "Exportar", "Configurações", "Ajuda", "Sair",
    ]  # fmt: skip
    linhas = ["", "| Pedido | Escolheu | Certeza | Tempo | Certo |", "| --- | --- | --- | --- | --- |"]
    for pedido, esperado in (
        ("Onde eu clico pra salvar o pedido?", "Gravar"),
        ("Onde eu clico pra emitir a nota?", "Emitir NF-e"),
        ("Onde eu procuro um cliente que já existe?", "Clientes"),
        ("Clica pra começar um pedido em branco", "Novo"),
        ("Onde eu dou baixa no boleto que o cliente pagou?", "Baixar título"),
        ("Onde eu mudo o preço da água?", "Tabela de preços"),
        ("Clica pra mandar isso pro Excel", "Exportar"),
        ("Onde eu desfaço uma baixa que lancei errado?", "Estornar baixa"),
        ("Onde eu troco a foto do meu perfil?", None),
        ("Onde eu vejo a previsão do tempo?", None),
    ):
        t = time.perf_counter()
        qual, certeza = escolher(CHAVE, pedido, "Em qual botão desta tela a pessoa deve clicar?", botoes, **onde)
        achado = None if qual is None else botoes[qual]
        certo = "sim" if achado == esperado else "**não**"
        tempo = time.perf_counter() - t
        linhas.append(f"| {pedido} | {achado or 'nenhum'} | {certeza:.2f} | {tempo:.2f} s | {certo} |")
    return linhas


def fala():
    """Voz gerada aqui, transcrita pelo Gemini."""
    import numpy as np

    from piko.assistente import modelos
    from piko.assistente.nuvem import TranscritorGemini
    from piko.assistente.som import Voz

    modelos.baixar(quais=[modelos.FALAR])
    voz, ouvinte = Voz(0, lambda _: None, lambda: None, None), TranscritorGemini(CHAVE)
    ouvinte.conferir()
    linhas = ["", "| Fala | O Gemini entendeu | Modelo | Tempo |", "| --- | --- | --- | --- |"]
    for frase in (
        "Piko, abre o Excel.",
        "Lança cinquenta galões pro Mercado São João, entrega amanhã.",
        "Me avisa quando a nota for autorizada.",
    ):
        amostras, taxa = voz.gerar(frase)
        n = int(len(amostras) * 16000 / taxa)
        som = np.interp(np.arange(n) * taxa / 16000, np.arange(len(amostras)), amostras).astype(np.float32)
        t = time.perf_counter()
        texto = ouvinte.transcrever(som)
        linhas.append(f"| {frase} | {texto or '(nada)'} | {ouvinte.modelos[0]} | {time.perf_counter() - t:.1f} s |")
        print(linhas[-1], flush=True)
    return linhas


def tabela(medidas):
    def s(n):
        return "" if n is None else f"{n:.1f} s".replace(".", ",")

    linhas = [
        "| Modelo | Pedido | Certo | Até agir | Total | Respostas da IA | Cada resposta | Na tela | Tokens |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for m in medidas:
        tokens = f"{m['entrada']} + {m['lido']} do cache + {m['saida']}"
        certo = "sim" if m["certo"] else f"**não** {m['falha'][:120]}".replace("|", "/")
        certo = f"para o Gemini: {m['passou']}" if m["certo"] is None else certo
        numeros = [s(m["cartao"]), s(m["total"]), str(m["idas"]), s(m["ida"]), s(m["tela"]), tokens]
        linhas.append("| " + " | ".join([m["modelo"], m["nome"], certo, *numeros]) + " |")
    return linhas


def main():
    if not CHAVE:
        print("::error::Falta a chave desse serviço em Settings > Environments")
        return 1
    medidas, voz = [], []
    if OUTRO:
        try:
            print("MODELOS:", *sorted(m["id"] for m in pedir(f"{URL}/models", CHAVE)["data"]))
        except (RuntimeError, KeyError) as erro:
            print("MODELOS: não deu para listar:", erro)
    else:
        lista = pedir("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000", CHAVE, google=True)
        print("MODELOS:", *(m["name"].removeprefix("models/") for m in lista["models"]))
    casos = [arquivos, sala]
    if sys.platform == "win32":
        casos = [exportar, pedidos, licoes, cliques, grade, antigo, itens_antigos, *casos]
    if quais := os.environ.get("CASOS", "").split():
        provas = [prova, prova_de_olho, prova_de_pressa]
        casos = [c for c in [*provas, *casos] if c.__name__ in quais]  # menos pedidos, menos gasto
    if "decisao" in os.environ.get("CASOS", ""):
        onde = {"endereco": f"{URL}/systemone", "modelo": "nvidia/nemotron-3.5-decision-8b"} if OUTRO else {}
        try:
            voz += decisoes(**onde)
        except Exception as erro:
            voz += ["", f"Decisão: não deu. {erro}"]
            if OUTRO:  # a resposta inteira, para entender o que ele não aceitou
                corpo = {"model": onde["modelo"], "state": "Onde eu salvo?", "questions": {"alvo": {}}}
                corpo["questions"]["alvo"] = {
                    "type": "choice",
                    "instructions": "Qual botão?",
                    "criteria": {"a": "Gravar", "b": "Sair"},
                }
                pedido = urllib.request.Request(
                    onde["endereco"],
                    json.dumps(corpo).encode(),
                    {"content-type": "application/json", "authorization": f"Bearer {CHAVE}"},
                )
                try:
                    print("DECISÃO:", urllib.request.urlopen(pedido, timeout=20).read()[:600])
                except urllib.error.HTTPError as e:
                    print("DECISÃO:", e.code, e.read()[:900])
    for modelo in sys.argv[1:] if casos else ():
        global CASA
        CASA = Path(tempfile.mkdtemp())  # o mesmo modelo duas vezes não pode dividir arquivo
        os.environ["PIKO_RELATORIOS"] = str(CASA / "relatorios")
        for caso in casos:
            try:
                medidas += caso(modelo)
            except Exception as erro:
                print(f"::error::{caso.__name__}: {erro}")
    if not OUTRO and not quais:
        try:
            voz = fala()
        except Exception as erro:
            voz = ["", f"Transcrição: não deu. {erro}"]
        try:
            voz += decisoes()
        except Exception as erro:
            voz += ["", f"Decisão: não deu. {erro}"]
    dolares = sum(m["dolares"] for m in medidas)
    voz.append(
        f"\n{'No preço do Gemini' if OUTRO else 'Gasto aproximado'}: US$ {dolares / 1e6:.3f} em {len(medidas)} pedidos"
    )
    resumo = "\n".join(["## Piko com IA de verdade", "", *tabela(medidas), *voz])
    print(resumo, flush=True)
    if destino := os.environ.get("GITHUB_STEP_SUMMARY"):
        Path(destino).write_text(resumo + "\n", encoding="utf-8")
    return 0 if medidas and all(m["certo"] is not False for m in medidas) else 1


if __name__ == "__main__":
    codigo = main()
    sys.stdout.flush()
    os._exit(codigo)
