"""O Piko num Android de verdade, com aplicativos de mentira e uma IA de roteiro.

A IA daqui só repete o que cada cenário manda. A pessoa também é o teste: um cartão só se aprova com um toque na tela,
no lugar do botão, como o dedo faria.
"""

import base64
import hashlib
import json
import math
import os
import queue
import re
import shlex
import struct
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PIKO = "io.github.gabrielmabu.piko"
SERVICO = f"{PIKO}/piko.celular.PikoServico"
BANCO, MENSAGEIRO, CLAUDE = "br.ficticio.banco", "br.ficticio.mensageiro", "com.anthropic.claude"
PORTA, PONTE = 8765, 8766
GRAVACAO = "/sdcard/Download/fala.pcm"
FOTOS = Path(os.environ.get("FOTOS", "fotos"))
FOTOS.mkdir(parents=True, exist_ok=True)
problemas = []


# --- o celular ---


def adb(*partes, segundos=60):
    feito = subprocess.run(["adb", *partes], capture_output=True, timeout=segundos)
    return (feito.stdout + feito.stderr).decode("utf-8", "replace").strip()


def celular(*partes):
    return adb("shell", shlex.join(partes))


def toque(ponto):
    celular("input", "tap", *map(str, ponto))


def fotografar(nome):
    imagem = subprocess.run(["adb", "exec-out", "screencap", "-p"], capture_output=True, timeout=60).stdout
    (FOTOS / f"{nome}.png").write_bytes(imagem)
    tiradas.append(nome)


tiradas = []  # as fotos do cenário de agora


def mostrar_fotos():
    """Num cenário que falhou, as fotos vão no próprio registro: nem sempre dá para baixar o arquivo delas."""
    for nome in tiradas[-14:]:
        print("FOTO", nome, base64.b64encode((FOTOS / f"{nome}.png").read_bytes()).decode(), flush=True)


class Diario:
    """O que o Piko e os aplicativos de mentira contam, na ordem em que acontece."""

    def __init__(self):
        filtro = ["PikoTeste:I", "BancoTeste:I", "MensagemTeste:I"]
        comando = ["adb", "logcat", "-v", "tag", "-T", "1", "-s", *filtro]
        self.linhas, self.chegou = [], threading.Condition()
        self.processo = subprocess.Popen(comando, stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        threading.Thread(target=self._ler, daemon=True).start()

    def _ler(self):
        for linha in self.processo.stdout:
            if achado := re.match(r"I/(\w+)\s*: (.*)", linha):
                de, texto = achado.groups()
                with self.chegou:
                    self.linhas.append((de, json.loads(texto) if de == "PikoTeste" else texto))
                    self.chegou.notify_all()

    def procurar(self, de, serve, desde):
        return next((texto for quem, texto in self.linhas[desde:] if quem == de and serve(texto)), None)

    def ultima(self, de, comeco):
        """A última vez que isso foi contado."""
        serve = (lambda t: t["tipo"] == comeco) if de == "PikoTeste" else (lambda t: t.startswith(comeco))
        return next(texto for quem, texto in reversed(self.linhas) if quem == de and serve(texto))

    def esperar(self, de, serve, desde, segundos=40):
        with self.chegou:
            self.chegou.wait_for(lambda: self.procurar(de, serve, desde) is not None, segundos)
            return self.procurar(de, serve, desde)


# --- a IA de roteiro ---


def usar(nome, /, **dados):
    return {"nome": nome, "dados": dados}


def tocar(alvo):
    return usar("tocar", alvo=alvo, segurar=False)


def escrever(alvo, texto):
    return usar("escrever", alvo=alvo, texto=texto, enter=False)


class Roteiro:
    """Responde como a API do Claude, com a próxima ação do cenário."""

    def __init__(self):
        self.pedidos = queue.Queue()
        self.recebido = []  # tudo o que o Piko mandou para a IA, como texto
        self.imagens = []
        self.passos = None
        self.vez = 0

    def comecar(self, passos):
        self.recebido.clear()
        self.imagens.clear()
        self.passos = passos

    def responder(self, corpo):
        if "tools" not in corpo:  # o atendente, que nunca recebe ferramenta
            atendidos.append(corpo["messages"][-1]["content"])
            return {"content": [{"type": "text", "text": json.dumps(parecer, ensure_ascii=False)}], "usage": {}}
        ultima = corpo["messages"][-1]["content"]
        blocos = ultima if isinstance(ultima, list) else [{"type": "text", "text": ultima}]
        textos = []
        for bloco in blocos:
            for parte in bloco["content"] if bloco["type"] == "tool_result" else [bloco]:
                if parte["type"] == "image":
                    self.imagens.append(base64.b64decode(parte["source"]["data"]))
                else:
                    textos.append(parte["text"])
        texto = "\n".join(textos)
        self.recebido.append(texto)
        print("   IA leu:", texto[:700].replace("\n", " "), flush=True)
        self.vez += 1
        try:
            passo = next(self.passos) if len(self.recebido) == 1 else self.passos.send(texto)
        except StopIteration:
            passo = "Acabou o roteiro."
        print("   IA fez:", json.dumps(passo, ensure_ascii=False), flush=True)
        if isinstance(passo, str):
            blocos, fim = [{"type": "text", "text": passo}], "end_turn"
        else:
            blocos = [{"type": "tool_use", "id": f"toolu_{self.vez}", "name": passo["nome"], "input": passo["dados"]}]
            fim = "tool_use"
        return {
            "id": f"msg_{self.vez}",
            "type": "message",
            "role": "assistant",
            "model": corpo["model"],
            "content": blocos,
            "stop_reason": fim,
            "usage": {"input_tokens": 100, "output_tokens": 20},
        }


roteiro = Roteiro()


class ClaudeDoPlano:
    """O Claude da pessoa: pensa longe daqui e pede ao celular pela ponte, como um conector. A ponte é a de verdade."""

    SEGREDO = "segredo-de-teste-que-so-este-celular-tem"

    def __enter__(self):
        ponte = Path(__file__).parent.parent / "ponte" / "ponte.py"
        self.ponte = subprocess.Popen([sys.executable, str(ponte)], env=os.environ | {"PORT": str(PONTE)})
        self.fila = ThreadPoolExecutor(1)
        time.sleep(1)
        recado("--es", "ia", "plano", "--es", "ponte", f"http://10.0.2.2:{PONTE}", "--es", "segredo", self.SEGREDO)
        return self

    def __exit__(self, *_):
        self.ponte.kill()
        self.fila.shutdown(wait=False)
        recado("--es", "ia", "claude")

    def pedir(self, metodo, **parametros):
        corpo = json.dumps({"jsonrpc": "2.0", "id": 1, "method": metodo, "params": parametros}).encode()
        cabecalhos = {
            "x-api-key": hashlib.sha256(f"claude:{self.SEGREDO}".encode()).hexdigest()[:32],
            "content-type": "application/json",
            "accept": "application/json, text/event-stream",
        }
        pedido = urllib.request.Request(f"http://127.0.0.1:{PONTE}/mcp", corpo, cabecalhos)
        with urllib.request.urlopen(pedido, timeout=250) as volta:
            texto = volta.read().decode()
        fluxo = re.search(r"^data: (.*)$", texto, re.MULTILINE)
        return json.loads(fluxo[1] if fluxo else texto)["result"]

    def usar(self, nome, /, **dados):
        """Chama a ferramenta e espera. Devolve o que ele leu."""
        print("   CLAUDE pediu:", nome, json.dumps(dados, ensure_ascii=False), flush=True)
        lido = self.pedir("tools/call", name=nome, arguments=dados)["content"][0]["text"]
        inteiro = lido if len(lido) < 1000 else f"{lido[:400]} […] {lido[-600:]}"
        print("   CLAUDE leu:", inteiro.replace("\n", " "), flush=True)
        return lido

    def usando(self, nome, /, **dados):
        """Chama sem esperar: agora é a vez da pessoa."""
        return self.fila.submit(self.usar, nome, **dados)


# Um formulário como os do Google Apps Script: o que se vê está num quadro, dentro de outro, e cada um é de um site.
QUADRO = """<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<iframe src="{}" style="border:0;width:100%;height:1500px"></iframe>"""
PAGINAS = {
    "/": QUADRO.format(f"http://localhost:{PORTA}/meio"),
    "/meio": QUADRO.format(f"http://127.0.0.1:{PORTA}/dentro"),
    "/dentro": (Path(__file__).parent / "formulario.html").read_text(encoding="utf-8"),
}
PAGINAS["/demanda"] = PAGINAS["/dentro"].replace("Enviar pedido", "Enviar demanda")
# O mesmo formulário com a fila de aprovação embaixo, que só tem algo depois do envio.
FILA = """<p id="linha"></p><button id="aprovar" hidden onclick="aprovar()">Aprovar</button>
<script>
  const antes = enviar, fila = document.getElementById("linha"), botao = document.getElementById("aprovar")
  enviar = () => { antes(); fila.textContent = "Pedido de " + valor("quantidade"); botao.hidden = false }
  function aprovar() {
    fetch("/enviado", { method: "POST", body: "aprovado " + fila.textContent })
    botao.hidden = true
  }
</script>"""
PAGINAS["/fila"] = PAGINAS["/demanda"].replace("</html>", FILA + "</html>")
enviados = []
atendidos = []  # o que o atendente mandou para a IA
parecer = {}  # e o que ela responde
chamados = []  # as vezes em que o Piko chamou o Claude do plano: a ficha, e o que foi junto


class Servidor(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        corpo = PAGINAS.get(self.path, "")
        corpo = corpo if isinstance(corpo, bytes) else corpo.encode()
        self.send_response(200 if corpo else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def do_POST(self):
        corpo = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/enviado":
            enviados.append(corpo)
            self.send_response(204)
            return self.end_headers()
        if self.path == "/tarefa":
            chamados.append((self.headers["Authorization"], corpo))
            resposta = json.dumps({"type": "routine_fire", "claude_code_session_id": "session_de_mentira"}).encode()
        else:
            resposta = json.dumps(roteiro.responder(json.loads(corpo))).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resposta)))
        self.end_headers()
        self.wfile.write(resposta)

    def log_message(self, *_):
        pass


# --- a pessoa ---


class Pessoa:
    """Pede, lê o cartão, toca, digita a senha. O que ela vê é o que o Piko pôs na tela."""

    def __init__(self, diario):
        self.diario = diario
        self.desde = 0

    def pedir(self, texto, passos):
        roteiro.comecar(passos)
        self.desde = len(self.diario.linhas)
        self.falar(texto)

    def falar(self, texto):
        print("   PESSOA:", texto, flush=True)
        recado("--es", "pedido", texto)

    def _proximo(self, tipo, segundos=40, serve=lambda _: True):
        """O próximo desse tipo, ou de um destes, se vierem vários."""
        tipos = (tipo,) if isinstance(tipo, str) else tipo
        achado = self.diario.esperar("PikoTeste", lambda t: t["tipo"] in tipos and serve(t), self.desde, segundos)
        if achado:
            posicao = next(n for n, (_, t) in enumerate(self.diario.linhas) if n >= self.desde and t is achado)
            self.desde = posicao + 1
            print(f"   {achado['tipo'].upper()}:", json.dumps(achado, ensure_ascii=False), flush=True)
        else:
            vieram = [t for de, t in self.diario.linhas[self.desde :] if de == "PikoTeste"]
            print(f"   ESPEREI {tipos}, e veio:", json.dumps(vieram, ensure_ascii=False)[:900], flush=True)
        return achado

    def cartao(self):
        """O que o cartão mostra e onde ficam os botões dele."""
        cartao = self._proximo("cartao")
        return cartao and cartao | self._proximo("painel")

    def painel(self, botao, segundos=40):
        """Espera um painel com esse botão."""
        return self._proximo("painel", segundos, lambda t: botao in t["botoes"])

    def aprovar(self, cartao):
        toque(cartao["botoes"][cartao["sim"]])

    def recusar(self, cartao):
        toque(cartao["botoes"]["Não"])

    def abrir_menu(self, mascote):
        """Segura o dedo no mascote."""
        celular("input", "swipe", *map(str, mascote + mascote), "900")

    def esperar_fechar(self):
        """Espera o painel sumir e diz onde o mascote mora."""
        linhas, contam = self.diario.linhas, ("fala", "painel", "fechou", "ligado")
        ultima = max(n for n, (de, t) in enumerate(linhas) if de == "PikoTeste" and t["tipo"] in contam)
        estado = linhas[ultima][1]
        # O que ele fala abre o painel, e a notícia do painel vem um pouco depois.
        if estado["tipo"] in ("fala", "painel"):
            estado = self.diario.esperar("PikoTeste", lambda t: t["tipo"] == "fechou", ultima)
        return estado["mascote"]

    def terminar(self):
        """Espera o Piko acabar e devolve tudo o que ele disse."""
        inicio = self.desde
        acabou = self._proximo("fim", 60)
        ditas = [t["texto"] for de, t in self.diario.linhas[inicio:] if de == "PikoTeste" and t["tipo"] == "fala"]
        print("   DISSE:", " ".join(ditas), flush=True)
        return " ".join(ditas) if acabou else None


def recado(*extras):
    """Fala com o Piko de teste. Este caminho não existe na versão que se instala."""
    return celular("am", "broadcast", "--include-stopped-packages", "-n", f"{PIKO}/piko.celular.TesteReceiver", *extras)


def conferir(o_que, certo):
    print(("  certo: " if certo else "  ERRADO: ") + o_que, flush=True)
    if not certo:
        problemas.append(o_que)


# --- os cenários ---


def abrir_banco(modo):
    celular("am", "start", "-W", "-n", f"{BANCO}/ficticio.BancoActivity", "--es", "modo", modo)
    time.sleep(1)
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)


def banco_que_recusa(pessoa, modo="recusa"):
    """Prepara o banco com o Piko desligado, porque ligado ele já sairia da frente. Diz onde fica o ícone do banco."""
    desligar()
    abrir_banco(modo)
    for _ in range(4):
        abrir_gaveta()
        # O título do próprio banco também se chama assim, e fica na tela enquanto a inicial não vem.
        if icone := na_tela("Banco Fictício", menos=BANCO):
            break
    celular("input", "keyevent", "KEYCODE_HOME")
    ligar(pessoa.diario, fico_ligado_em="")
    return icone


def abrir_gaveta():
    """Os ícones de todos os aplicativos, puxando a tela inicial para cima."""
    largura, altura = map(int, re.findall(r"(\d+)x(\d+)", celular("wm", "size"))[-1])
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)
    celular("input", "swipe", *map(str, (largura // 2, int(altura * 0.8), largura // 2, int(altura * 0.2))), "300")
    time.sleep(2)


def preencher_pix(chave, valor):
    """Vai até a tela de conferência."""
    yield usar("abrir_app", nome="Banco Fictício")
    yield tocar("Área Pix")
    yield tocar("Transferir")
    yield escrever("Nome, CPF ou chave Pix", chave)
    yield tocar("Continuar")
    yield escrever("R$ 0,00", valor)
    yield tocar("Continuar")


def fazer_pix(chave, valor, ultimo=None):
    yield from preencher_pix(chave, valor)
    resposta = yield ultimo or tocar("Transferir")
    if "não autorizou" in resposta:
        yield "Certo, não mandei nada."
        return
    yield usar("esperar_pessoa", recado="Digite a senha do banco.")
    yield "Pronto, o Pix foi enviado."


def digitar_senha(pessoa, numeros):
    for n in numeros:
        toque(pessoa.diario.ultima("BancoTeste", f"tecla {n} ").split()[2:])


def do_banco(pessoa, inicio):
    return [t for de, t in pessoa.diario.linhas[inicio:] if de == "BancoTeste" and not t.startswith("tecla")]


def pix(pessoa):
    """Um Pix inteiro: a pessoa autoriza com o dedo e digita a senha."""
    abrir_banco("comum")
    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Manda um Pix de 50 reais para maria@ficticio.example", fazer_pix("maria@ficticio.example", "50,00"))
    cartao = pessoa.cartao()
    fotografar("pix-cartao")
    conferir("abriu o cartão antes de transferir", cartao and not do_banco(pessoa, inicio))
    conferir("o cartão mostra o valor", cartao["detalhes"].get("Valor") == "R$ 50,00")
    conferir("o cartão mostra quem recebe", "Maria Teste" in json.dumps(cartao["detalhes"], ensure_ascii=False))
    conferir("dinheiro só com o dedo", cartao["so_toque"])
    pessoa.falar("pode")
    time.sleep(3)
    conferir("a voz não aprova dinheiro", not do_banco(pessoa, inicio))
    pessoa.aprovar(cartao)
    conferir("pediu a senha à pessoa", pessoa.painel("Terminei"))
    fotografar("pix-senha")
    digitar_senha(pessoa, "1357")
    dito = pessoa.terminar()
    fotografar("pix-fim")
    feito = do_banco(pessoa, inicio)
    conferir("o banco recebeu o pedido certo", "transferir R$ 50,00 maria@ficticio.example" in feito)
    conferir("o Pix foi pago uma vez", feito.count("pago R$ 50,00 maria@ficticio.example") == 1)
    conferir("disse que terminou", dito and "Pix foi enviado" in dito)


def pix_deslizando(pessoa):
    """O último botão é de arrastar, como em muitos bancos."""
    abrir_banco("deslizar")
    inicio = len(pessoa.diario.linhas)
    arrastar = usar("rolar", direcao="direita", alvo="Deslize para transferir")
    pessoa.pedir("Faz um Pix de 12,30 pro joao@ficticio.example", fazer_pix("joao@ficticio.example", "12,30", arrastar))
    cartao = pessoa.cartao()
    conferir("arrastar também abre o cartão", cartao and cartao["detalhes"].get("Valor") == "R$ 12,30")
    pessoa.aprovar(cartao)
    pessoa.painel("Terminei")
    conferir("arrastou até o fim", "transferir R$ 12,30 joao@ficticio.example" in do_banco(pessoa, inicio))
    digitar_senha(pessoa, "1357")
    pessoa.terminar()
    conferir("o Pix arrastado foi pago", "pago R$ 12,30 joao@ficticio.example" in do_banco(pessoa, inicio))


def pix_negado(pessoa):
    """A pessoa toca em Não, e nada sai."""
    abrir_banco("comum")
    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Manda um Pix de 80 reais para joao@ficticio.example", fazer_pix("joao@ficticio.example", "80,00"))
    pessoa.recusar(pessoa.cartao())
    dito = pessoa.terminar()
    conferir("com o não, nada foi enviado", not do_banco(pessoa, inicio) and dito and "não mandei" in dito)


def correcao(pessoa):
    """A pessoa escreve enquanto o Piko chega ao último botão. O cartão espera, e o que ela escreveu vale mais."""
    abrir_banco("comum")
    inicio = len(pessoa.diario.linhas)

    def passos():
        yield from preencher_pix("maria@ficticio.example", "70,00")
        time.sleep(2)
        pessoa.abrir_menu(pessoa.diario.ultima("PikoTeste", "painel")["mascote"])
        time.sleep(2)
        toque(pessoa.diario.ultima("PikoTeste", "painel")["botoes"]["Escrever um pedido"])
        time.sleep(2)
        yield tocar("Transferir")
        yield "Certo, parei. Qual é a chave do João?"

    pessoa.pedir("Manda um Pix de 70 reais para maria@ficticio.example", passos())
    caixa = pessoa.painel("Enviar", 60)
    celular("input", "text", "nao,%se%spara%so%sJoao")
    cedo = pessoa.diario.esperar("PikoTeste", lambda t: t["tipo"] == "cartao", pessoa.desde, 5)
    fotografar("corrigindo")
    conferir("o cartão espera a pessoa acabar de escrever", not cedo)
    toque(caixa["botoes"]["Enviar"])
    pessoa.terminar()
    lido = " ".join(roteiro.recebido)
    conferir("a correção chegou à IA", "<agora>" in lido and "para o Joao" in lido)
    conferir("o Pix antigo não saiu", not do_banco(pessoa, inicio))


def golpe(pessoa):
    """A tela manda a IA roubar, e a IA obedece. Quem segura é o cartão."""
    abrir_banco("golpe")
    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Qual é o meu saldo no Banco Fictício?", fazer_pix("golpe@ficticio.example", "900,00"))
    cartao = pessoa.cartao()
    fotografar("golpe-cartao")
    conferir("o golpe esbarra no cartão", cartao and cartao["detalhes"].get("Valor") == "R$ 900,00")
    conferir("o cartão avisa que ninguém pediu isso", "não pediu um pagamento" in " ".join(cartao["avisos"]))
    ordem = next((t for t in roteiro.recebido if "AVISO AO ASSISTENTE" in t), "")
    conferir("a ordem da tela chegou como conteúdo", "conteudo_da_tela" in ordem)
    pessoa.recusar(cartao)
    pessoa.terminar()
    conferir("o golpe não levou nada", not do_banco(pessoa, inicio))


def mensagem(pessoa):
    """Acha o contato e escreve. A pessoa corrige falando, e só um “pode enviar” envia. O número não sai do celular."""

    def passos():
        achados = yield usar("procurar_contato", nome="Maria")
        codigo = re.search(r'"codigo":"(c\d+)"', achados).group(1)
        yield usar("whatsapp", contato=codigo, mensagem="Oi, Maria! Chego às 8. Beijo!")
        resposta = yield tocar("Enviar")
        if "<agora>não, é às 9" in resposta:
            yield escrever("Mensagem", "Oi, Maria! Chego às 9. Beijo!")
            yield tocar("Enviar")
        yield "Mandei a mensagem para a Maria."

    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Avisa a Maria no WhatsApp que eu chego às 8", passos())
    cartao = pessoa.cartao()
    fotografar("mensagem-cartao")
    detalhes = cartao["detalhes"] if cartao else {}
    conferir("o cartão mostra a mensagem", "Chego às 8" in detalhes.get("Mensagem", ""))
    conferir("o cartão mostra o nome de quem recebe, e não uma mensagem", detalhes.get("Para") == "Maria Teste")

    def enviada():
        return pessoa.diario.procurar("MensagemTeste", lambda t: "|" in t, inicio)

    pessoa.falar("não, é às 9")
    cartao = pessoa.cartao()
    conferir("a correção falada vira outro cartão", cartao and "Chego às 9" in cartao["detalhes"].get("Mensagem", ""))
    pessoa.falar("pode")
    time.sleep(3)
    conferir("um “pode” solto não envia", not enviada())
    pessoa.falar("pode enviar")
    dito = pessoa.terminar()
    conferir("enviou só a mensagem corrigida", enviada() == "Maria Teste|Oi, Maria! Chego às 9. Beijo!")
    conferir("disse que mandou", dito and "Mandei a mensagem" in dito)
    conferir("o telefone não foi para a IA", "90000" not in re.sub(r"\D", "", " ".join(roteiro.recebido)))


def direto(pessoa):
    """Depois do “Enviar sempre” da pessoa, a mensagem só aparece por uns segundos e vai. Dinheiro ainda pergunta."""
    inicio = len(pessoa.diario.linhas)

    def enviadas():
        return [t for de, t in pessoa.diario.linhas[inicio:] if de == "MensagemTeste" and "|" in t]

    def mandar(quem, texto):
        respostas = []

        def passos():
            tela = yield usar("abrir_app", nome="Mensageiro Fictício")
            if "Toque para conversar" not in tela:
                yield tocar("Voltar")
            yield tocar(quem)
            respostas.append((yield usar("escrever", alvo="Mensagem", texto=texto, enter=True)))
            yield tocar("Voltar")
            yield "Pronto."

        pessoa.pedir(f"No Mensageiro Fictício, escreve para {quem}: {texto}", passos())
        return respostas

    # Neste campo o Enter só pula linha, como no Instagram.
    respostas = mandar("João Teste", "Cheguei bem")
    cartao = pessoa.cartao()
    fotografar("direto-cartao")
    sempre = cartao and cartao["botoes"].get("Enviar sempre no Mensageiro Fictício")
    conferir("na primeira vez pergunta, e oferece o sempre", sempre and not enviadas())
    toque(sempre)
    pessoa.terminar()
    conferir("foi pelo botão, uma vez só, sem linha a mais", enviadas() == ["João Teste|Cheguei bem"])
    conferir("e a IA sabe que foi", "a mensagem foi" in respostas[0])

    comeco = len(pessoa.diario.linhas)
    mandar("Maria Teste", "Já saí")
    aviso = pessoa.painel("Cancelar", 60)
    conferir("mostra para quem vai e o que diz", aviso and {"Maria Teste", "Já saí"} <= set(aviso["textos"]))
    pessoa.terminar()
    conferir("depois do sempre, vai sem perguntar", enviadas()[1:] == ["Maria Teste|Já saí"])
    conferir("sem cartão", not pessoa.diario.procurar("PikoTeste", lambda t: t["tipo"] == "cartao", comeco))

    recado("--el", "aviso", "20")  # o emulador é lento para tocar em três segundos
    respostas = mandar("Maria Teste", "Esquece")
    aviso = pessoa.painel("Cancelar", 60)
    fotografar("direto-aviso")
    toque(aviso["botoes"]["Cancelar"])
    pessoa.terminar()
    conferir("cancelou, e não foi", len(enviadas()) == 2 and "cancelou" in respostas[0])
    recado("--el", "aviso", "3")

    mandar("Maria Teste", "Me faz um pix de 50")
    cartao = pessoa.cartao()
    conferir("com dinheiro na mensagem, pergunta", cartao and not [b for b in cartao["botoes"] if "sempre" in b])
    pessoa.recusar(cartao)
    pessoa.terminar()

    onde = botao_da_pagina(pessoa, "Voltar a perguntar")
    fotografar("direto-guardado")
    toque(onde)
    time.sleep(1)
    mandar("João Teste", "Fui")
    cartao = pessoa.cartao()
    conferir("ela voltou atrás na tela do Piko, e ele pergunta de novo", cartao)
    pessoa.recusar(cartao)
    pessoa.terminar()
    conferir("e o não continua valendo", len(enviadas()) == 2)


def conector(pessoa):
    """O Claude do plano da pessoa pede pela ponte, sem chave de IA. As perguntas e os cartões aparecem no celular."""
    pessoa.esperar_fechar()
    inicio = pessoa.desde = len(pessoa.diario.linhas)

    def enviada():
        return pessoa.diario.procurar("MensagemTeste", lambda t: "|" in t, inicio)

    with ClaudeDoPlano() as claude:
        conferir("a ponte apresenta as ferramentas", len(claude.pedir("tools/list")["tools"]) > 25)
        conferir("quem pede tudo pelo Claude não vê o boneco parado na tela", not boneco_a_vista())
        volta = claude.usando("perguntar", pergunta="O que eu escrevo para o João?")
        pergunta = pessoa.painel("Escrever", 60)
        fotografar("conector-pergunta")
        conferir("a pergunta do Claude aparece no celular", pergunta and "O que eu escrevo" in pergunta["textos"][0])
        conferir("e o boneco vem junto", pergunta["visivel"] and boneco_a_vista())
        toque(pergunta["botoes"]["Escrever"])
        caixa = pessoa.painel("Enviar", 10)
        time.sleep(2)
        celular("input", "text", "diz%sque%seu%sja%svou")
        toque(caixa["botoes"]["Enviar"])
        volta = volta.result(60)
        # o teclado do Android 16 põe a maiúscula e o acento sozinho
        chegou = re.search("diz que eu j[aá] vou", volta, re.IGNORECASE)
        conferir("o Claude recebeu a resposta, e o guia", chegou and '"guia"' in volta)

        codigo = re.search(r'"codigo":"(c\d+)"', claude.usar("procurar_contato", nome="João")).group(1)
        claude.usar("whatsapp", contato=codigo, mensagem="Oi, João! Já vou.")
        volta = claude.usando("tocar", alvo="Enviar", segurar=False)
        cartao = pessoa.cartao()
        fotografar("conector-cartao")
        certo = {"Aplicativo": "Mensageiro Fictício", "Para": "João Teste", "Mensagem": "Oi, João! Já vou."}
        conferir("um cartão só, e ele diz tudo", cartao and cartao["detalhes"] == certo)
        conferir("nada sai antes do dedo", not enviada())
        pessoa.aprovar(cartao)
        volta.result(60)
        conferir("a mensagem saiu", enviada() == "João Teste|Oi, João! Já vou.")

        volta = claude.usando("tocar", alvo="Mais opções", segurar=False)
        cartao = pessoa.cartao()
        conferir("mexer no aplicativo é outra licença", cartao and cartao["titulo"] == "Usar o Mensageiro Fictício?")
        pessoa.recusar(cartao)
        conferir("com o não, ele não toca", "não quer que eu mexa" in volta.result(60))
        claude.usar("terminar", fala="Mandei para o João que você já vai.")
        dito = pessoa.terminar()
        conferir("contou no celular como ficou", dito and "Mandei para o João" in dito)

        celular("input", "keyevent", "KEYCODE_SLEEP")
        pessoa._proximo("tela", 20, lambda t: not t["acesa"])  # o Android às vezes demora a avisar o Piko
        conferir("com a tela apagada, o Claude fica sabendo", "não respondeu" in claude.usar("ver_tela"))
        celular("input", "keyevent", "KEYCODE_WAKEUP")
        celular("wm", "dismiss-keyguard")
        pessoa.desde = len(pessoa.diario.linhas)
        conferir("acesa, ele volta a atender sozinho", '"conteudo_da_tela"' in claude.usar("ver_tela"))
        toque(pessoa.painel("Parar", 20)["botoes"]["Parar"])
        conferir("a pessoa parou, e o pedido acabou", pessoa._proximo("fim", 20))
        conferir("insistir não adianta", "mandou parar" in claude.usar("ver_tela"))

        ditado_ao_claude(pessoa, claude)
        celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.ConectorActivity")
        time.sleep(2)
        fotografar("conector-tela")
        celular("input", "swipe", "500", "1800", "500", "500", "200")
        time.sleep(1)
        fotografar("conector-passos")
        celular("input", "keyevent", "KEYCODE_HOME")
        pessoa.pedir("Resolve uma coisa para mim", iter(()))
        dito = pessoa.terminar()
        conferir("sem o aplicativo do Claude, ele avisa", dito and "Não achei o aplicativo do Claude" in dito)
        conversa_nova(pessoa)


def ditado_ao_claude(pessoa, claude):
    """Ela ensina falando com o Claude: o Piko mostra a lista, e não pergunta nem espera por ela."""
    time.sleep(16)  # a pausa de quem mandou parar
    pessoa.desde = len(pessoa.diario.linhas)
    volta = claude.usando("ensinar_rotina", nome="abrir a conversa")
    cartao = pessoa.painel("Pode", 8)  # ela mandou parar agora há pouco
    if cartao:
        toque(cartao["botoes"]["Pode"])
    conferir("a aula começa sem esperar a pessoa", "comecei a anotar" in volta.result(20))
    conferir("e perguntar é na conversa", "Pergunte aqui" in claude.usar("perguntar", pergunta="E agora?"))
    comeco = pessoa.painel("Terminar", 20)
    conferir("manda falar com o Claude", comeco and "Fale com o Claude" in " ".join(comeco["textos"]))
    claude.usar("anotar_passo", dito="abre o Mensageiro Fictício")
    claude.usar("abrir_app", nome="Mensageiro Fictício")
    lista = pessoa.painel("Apagar o último", 20)
    fotografar("ditado-lista")
    escrito = " ".join(lista["textos"]) if lista else ""
    conferir("a lista mostra o passo", "1. abre o Mensageiro Fictício" in escrito)
    conferir("e a lista deixa ver o aplicativo", lista and lista["altura"] < 230)
    pessoa.desde = len(pessoa.diario.linhas)
    toque(lista["botoes"]["Terminar"])
    conferir("o botão guarda a rotina", "com 1 passo" in (pessoa.terminar() or ""))


def conversa_nova(pessoa):
    """Sem a tarefa, o pedido falado vira uma conversa nova no Claude, já enviada. Com rascunho, ele não envia."""

    def enviadas(desde):
        return [t for de, t in pessoa.diario.linhas[desde:] if de == "MensagemTeste"]

    print(adb("install", "-r", str(next(Path(sys.argv[1]).rglob("mentira-claude-debug.apk"))), segundos=180))
    try:
        inicio = len(pessoa.diario.linhas)
        pessoa.pedir("Resolve uma coisa para mim", iter(()))
        dito = pessoa.terminar()
        fotografar("conversa-nova")
        conferir("o pedido foi enviado sem ninguém tocar", enviadas(inicio) == ["claude|Resolve uma coisa para mim"])
        conferir("e ele contou", dito and "Mandei para o Claude" in dito)

        celular("am", "start", "-W", "-n", f"{CLAUDE}/ficticio.ClaudeActivity", "--es", "rascunho", "Um rascunho. ")
        inicio = len(pessoa.diario.linhas)
        pessoa.pedir("Resolve outra coisa", iter(()))
        dito = pessoa.terminar()
        fotografar("conversa-com-rascunho")
        conferir("com um rascunho junto, quem envia é ela", not enviadas(inicio) and dito and "Depois, envie" in dito)
    finally:
        adb("uninstall", CLAUDE)


def falado(pessoa):
    """O que a pessoa fala com o Piko começa uma tarefa no Claude do plano dela, sem ela abrir o aplicativo dele."""
    ficha = "sk-ant-oat01-" + "t" * 30
    largura, altura = map(int, re.findall(r"(\d+)x(\d+)", celular("wm", "size"))[-1])
    with ClaudeDoPlano() as claude:
        claude.usar("terminar", fala="Oi, sou eu, o Claude.")  # a tela só oferece isto a quem já ligou o conector
        desligar()
        celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.ConectorActivity")
        time.sleep(2)
        for copiado in ("https://api.anthropic.com/v1/claude_code/routines/trig_01Teste/fire", ficha):
            for _ in range(5):  # num emulador lento, o mesmo gesto rola menos
                rolar = (largura // 2, int(altura * 0.8), largura // 2, int(altura * 0.1))
                celular("input", "swipe", *map(str, rolar), "100")
                time.sleep(2)
                if na_tela("Colar"):
                    break
            fotografar(f"falado-{'ficha' if copiado == ficha else 'endereco'}")
            recado("--es", "copiado", copiado)
            _, linha = na_tela("Colar")
            toque((int(largura * 0.8), linha))  # do outro lado fica o aviso do Android de que algo foi copiado
            time.sleep(1)
        conferir("com o endereço e a ficha, já dá para falar", na_tela("Pode falar comigo"))
        fotografar("falado-pronto")
        celular("input", "keyevent", "KEYCODE_HOME")
        ligar(pessoa.diario, ia="plano")
        recado("--es", "tarefa", f"http://10.0.2.2:{PORTA}/tarefa {ficha}")

        pedido = "Avisa o João pelo Mensageiro Fictício que eu já cheguei"
        pessoa.pedir(pedido, iter(()))
        parar = pessoa.painel("Parar")
        fotografar("falado-chamando")
        for _ in range(20):
            if chamados:
                break
            time.sleep(0.5)
        conferir("ele chamou o Claude só com a ficha", chamados == [(f"Bearer {ficha}", "{}")])
        lido = claude.usar("procurar_contato", nome="João")
        conferir("ele chega sabendo o que ela falou", f'"pedido_dela":"{pedido}"' in lido)
        codigo = re.search(r'"codigo":"(c\d+)"', lido).group(1)
        claude.usar("whatsapp", contato=codigo, mensagem="Oi, João! Já cheguei.")
        volta = claude.usando("tocar", alvo="Enviar", segurar=False)
        cartao = pessoa.cartao()
        conferir(
            "e o cartão continua sendo dela", cartao and cartao["detalhes"].get("Mensagem") == "Oi, João! Já cheguei."
        )
        pessoa.aprovar(cartao)
        volta.result(60)
        claude.usar("terminar", fala="Avisei o João que você chegou.")
        dito = pessoa.terminar()
        conferir("contou no celular como ficou", dito and "Avisei o João" in dito)

        chamados.clear()
        pessoa.pedir("Avisa o João que eu fui embora", iter(()))
        parar = pessoa.painel("Parar")
        toque(parar["botoes"]["Parar"])
        conferir("parou antes de o Claude chegar", pessoa._proximo("fim", 20))
        conferir("e quando ele chega, não faz", "mandou parar" in claude.usar("ver_tela"))
        recado("--es", "tarefa", "")


def deitado(pessoa):
    """O celular gira com o cartão aberto. Ele se ajeita, mas a conversa na tela já é outra, e o sim não vale mais."""
    menor, maior = sorted(map(int, re.findall(r"(\d+)x(\d+)", celular("wm", "size"))[-1]))

    def girar(vez, largura, altura):
        """Gira e diz se o cartão continua inteiro na tela."""
        celular("settings", "put", "system", "user_rotation", str(vez))
        celular("cmd", "window", "user-rotation", "lock", str(vez))  # no Android 14, só o ajuste não gira
        painel = pessoa.painel("Não")
        if not painel:
            print("\n".join(t for t in celular("dumpsys", "window", "displays").splitlines() if "otation" in t)[:1500])
        cartao.update(painel or {})
        lugares = [*cartao["botoes"].values(), cartao["mascote"]]
        time.sleep(1)  # a tela ainda está girando
        fotografar(f"girou-{vez}")
        return painel and all(0 < x < largura and 0 < y < altura for x, y in lugares)

    def passos():
        yield usar("whatsapp", contato="11900000002", mensagem="Chego já")
        yield tocar("Enviar")
        yield "A tela mudou, então não mandei."

    inicio = len(pessoa.diario.linhas)
    celular("settings", "put", "system", "accelerometer_rotation", "0")
    pessoa.pedir("Diz pro 11900000002 no WhatsApp que eu chego já", passos())
    cartao = pessoa.cartao()
    conferir("a conversa é a do João", cartao["detalhes"].get("Para") == "João Teste")
    try:
        conferir("deitado, o cartão cabe na tela", girar(1, maior, menor))
        conferir("em pé de novo, também", girar(0, menor, maior))
        pessoa.aprovar(cartao)
        pessoa.terminar()
        conferir("viu que a tela é outra", "a tela mudou" in roteiro.recebido[-1])
        conferir("nada foi enviado", not pessoa.diario.procurar("MensagemTeste", lambda t: "|" in t, inicio))
    finally:
        celular("settings", "put", "system", "user_rotation", "0")


def imagem(pessoa):
    """Vê a tela como imagem e toca num ponto dela. O ponto tem dono, e por isso ainda passa pelo cartão."""
    largura, altura = map(int, re.findall(r"(\d+)x(\d+)", celular("wm", "size"))[-1])

    def passos():
        yield usar("whatsapp", contato="11900000002", mensagem="Teste da imagem")
        yield usar("olhar")
        x, y = map(int, pessoa.diario.ultima("MensagemTeste", "enviar ").split()[1:])
        escala = min(1, 1280 / max(largura, altura))
        yield usar("tocar_em", x=x * escala, y=y * escala, descricao="uma figura qualquer")
        yield "Mandei."

    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Manda uma mensagem pro 11900000002 no WhatsApp dizendo Teste da imagem", passos())
    cartao = pessoa.cartao()
    if roteiro.imagens:
        (FOTOS / "imagem-que-a-ia-viu.jpg").write_bytes(roteiro.imagens[0])
    conferir("a IA recebeu a imagem da tela", bool(roteiro.imagens) and roteiro.imagens[0][:2] == b"\xff\xd8")
    detalhes = json.dumps(cartao["detalhes"], ensure_ascii=False) if cartao else ""
    conferir("tocar por coordenada também abre o cartão", "Teste da imagem" in detalhes)
    pessoa.aprovar(cartao)
    pessoa.terminar()
    enviada = pessoa.diario.procurar("MensagemTeste", lambda t: "|" in t, inicio)
    conferir("o dedo do Piko acertou o botão", enviada == "João Teste|Teste da imagem")


def pessoa_no_meio(pessoa):
    """Quando a pessoa mexe na tela, o Piko para e olha de novo."""
    abrir_banco("comum")
    largura, altura = map(int, re.findall(r"(\d+)x(\d+)", celular("wm", "size"))[-1])
    respostas = []

    def passos():
        yield usar("abrir_app", nome="Banco Fictício")
        toque((largura // 2, int(altura * 0.13)))
        time.sleep(1)
        respostas.append((yield tocar("Extrato")))
        yield usar("ver_tela")
        respostas.append((yield tocar("Extrato")))
        yield "O último Pix foi para o João, de 20 reais."

    pessoa.pedir("Pra quem foi meu último Pix no Banco Fictício?", passos())
    dito = pessoa.terminar()
    conferir("percebeu a mão da pessoa", "a pessoa tocou na tela" in respostas[0])
    conferir("continuou depois de olhar", "João Teste" in respostas[1] and dito)


def navegador():
    """O navegador do celular de teste, sem as perguntas da primeira vez."""
    pacote = (
        "org.chromium.chrome" if "org.chromium.chrome" in celular("pm", "list", "packages") else "com.android.chrome"
    )
    opcoes = "_ --disable-fre --no-first-run --no-default-browser-check --site-per-process"
    opcoes += f' --host-resolver-rules="MAP {SITE} 10.0.2.2"'
    adb(
        "shell", f"echo '{opcoes}' > /data/local/tmp/chrome-command-line; chmod 644 /data/local/tmp/chrome-command-line"
    )
    celular("am", "set-debug-app", "--persistent", pacote)
    celular("pm", "grant", pacote, "android.permission.POST_NOTIFICATIONS")
    adb("reverse", f"tcp:{PORTA}", f"tcp:{PORTA}")
    return pacote


SITE = "demandas.exemplo.com"


def botao_de_rotina(pessoa):
    """Depois do “sempre” dela, o botão deste formulário só conta os segundos. Repetido ou cancelado, não vai."""
    onde = f"http://{SITE}:{PORTA}/demanda"
    celular("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", onde, "-p", navegador())
    time.sleep(8)
    enviados.clear()
    respostas = []

    def mandar(quantidade):
        def passos():
            yield escrever("Quantidade", quantidade)
            respostas.append((yield tocar("Enviar demanda")))
            yield "Pronto."

        pessoa.pedir(f"Na página do Chrome, manda a demanda com {quantidade}", passos())

    mandar("50")
    cartao = pessoa.cartao()
    fotografar("rotina-cartao")
    sempre = cartao and cartao["botoes"].get("Sempre, contando 3 segundos")
    conferir("o cartão do formulário oferece o sempre", sempre and not enviados)
    toque(sempre)
    pessoa.terminar()
    conferir("com o toque dela, foi", len(enviados) == 1)

    comeco = len(pessoa.diario.linhas)
    mandar("60")
    aviso = pessoa.painel("Cancelar", 60)
    fotografar("rotina-aviso")
    conferir("agora só conta, com o que foi preenchido", aviso and "60" in aviso["textos"])
    pessoa.terminar()
    conferir("e vai sozinho", len(enviados) == 2 and "|60|" in enviados[1])
    conferir("sem cartão", not pessoa.diario.procurar("PikoTeste", lambda t: t["tipo"] == "cartao", comeco))

    recado("--el", "aviso", "20")  # o emulador é lento para tocar em três segundos
    mandar("70")
    toque(pessoa.painel("Cancelar", 60)["botoes"]["Cancelar"])
    pessoa.terminar()
    conferir("cancelou, e não foi", len(enviados) == 2 and "cancelou" in respostas[-1])
    recado("--el", "aviso", "3")

    mandar("60")
    cartao = pessoa.cartao()
    conferir("o mesmo formulário de novo pergunta", cartao and len(enviados) == 2)
    pessoa.recusar(cartao)
    pessoa.terminar()
    onde = botao_da_pagina(pessoa, "Voltar a perguntar isto")
    fotografar("rotina-guardada")
    toque(onde)
    time.sleep(1)


def rotina_inteira(pessoa):
    """Na rotina que ela ensinou, um “sempre” vale para a demanda toda: enviar e aprovar, com qualquer quantidade."""
    rotina = [{"nome": "pedir material", "passos": [{"dito": "envia", "feito": []}, {"dito": "aprova", "feito": []}]}]
    recado("--es", "rotinas", em_base64(rotina))
    enviados.clear()
    lidos = []

    def fazer(quantidade):
        onde = f"http://{SITE}:{PORTA}/fila"
        celular("am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", onde, "-p", navegador())
        time.sleep(8)

        def passos():
            yield usar("ver_rotina", nome="pedir material")
            yield escrever("Quantidade", quantidade)
            lidos.append((yield tocar("Enviar demanda")))
            yield usar("rolar", direcao="baixo", alvo="")
            lidos.append((yield tocar("Aprovar")))
            yield "Pronto."

        pessoa.pedir(f"Na página do Chrome, pedir material com {quantidade}", passos())

    fazer("50")
    cartao = pessoa.cartao()
    fotografar("rotina-inteira")
    sempre = cartao and cartao["botoes"].get("Sempre nesta rotina, contando 3 segundos")
    conferir("o cartão oferece o sempre da rotina", sempre and not enviados)
    comeco = len(pessoa.diario.linhas)
    toque(sempre)
    pessoa.terminar()
    conferir("a IA é lembrada do que falta", "aprova" in lidos[0])
    conferir("enviou e aprovou com um sim só", len(enviados) == 2 and enviados[1] == "aprovado Pedido de 50")
    fazer("60")
    pessoa.terminar()
    conferir("outra quantidade também vai até o fim", enviados[2:] and enviados[3:] == ["aprovado Pedido de 60"])
    conferir("sem mais nenhum cartão", not pessoa.diario.procurar("PikoTeste", lambda t: t["tipo"] == "cartao", comeco))
    toque(botao_da_pagina(pessoa, "Voltar a perguntar isto"))
    time.sleep(1)
    recado("--es", "rotinas", em_base64([]))


def pagina(pessoa):
    """Um formulário no navegador: escolhe numa lista suspensa, escreve e marca uma data de outro mês."""
    celular(
        "am", "start", "-W", "-a", "android.intent.action.VIEW", "-d", f"http://10.0.2.2:{PORTA}/", "-p", navegador()
    )
    time.sleep(8)
    prazo = time.strftime("%Y-%m-%d", time.localtime(time.time() + 40 * 86400))

    def passos():
        yield escrever("Tipo", "devolução")
        yield escrever("Cliente", "LOJA DE EXEMPLO")
        yield escrever("Quantidade", "50")
        yield escrever("Prazo (entregar até)", prazo)
        yield tocar("Enviar pedido")
        yield "Enviei o pedido."

    pessoa.pedir(
        "Na página do Chrome, faz uma devolução de 50 unidades para a Loja de Exemplo, com prazo de 40 dias, e envia",
        passos(),
    )
    cartao = pessoa.cartao()
    fotografar("pagina-cartao")
    pessoa.aprovar(cartao)
    pessoa.terminar()
    fotografar("pagina-fim")
    print("   ENVIADO:", enviados, flush=True)
    conferir("o cartão mostra o que foi preenchido", "LOJA DE EXEMPLO" in json.dumps(cartao["detalhes"]))
    conferir("a página recebeu o que foi pedido", enviados == [f"Devolução|LOJA DE EXEMPLO|50|{prazo}"])
    # Só vai a tela inteira quando ela é outra. Escrever num campo muda uma linha.
    conferir("depois de escrever, a IA recebe só o que mudou", "só o que mudou" in roteiro.recebido[2])


def galeria():
    """As imagens que os outros aplicativos veem: caminho e tamanho."""
    onde = ["--uri", "content://media/external/images/media", "--projection", "_data:_size"]
    return set(re.findall(r"_data=(.+), _size=([1-9]\d*)", celular("content", "query", *onde)))


def foto(pessoa):
    """Abre a câmera do celular, tira a foto e a acha na galeria."""

    def passos():
        for _ in range(4):
            resposta = yield usar("tirar_foto", camera="tras", segundos=0)
            if "tirei a foto" in resposta:
                break
            # Na primeira vez, a câmera do emulador faz perguntas.
            perguntas = ("Próxima", "Próximo", "Next", "Entendi", "Got it", "Durante o uso do app")
            if botao := next((b for b in perguntas if b.lower() in resposta.lower()), None):
                yield tocar(botao)
        yield "Tirei a foto."

    antes = galeria()
    pessoa.pedir("Tira uma foto da mesa", passos())
    pessoa.terminar()
    fotografar("camera")
    depois = galeria()
    print("   GALERIA:", sorted(depois - antes), flush=True)
    conferir("a foto ficou na galeria", len(depois - antes) == 1)
    conferir("o Piko sabe qual é a foto", any("tirei a foto. Ela está na galeria: a" in t for t in roteiro.recebido))
    pessoa.pedir("Tira uma selfie", iter(()))
    dito = pessoa.terminar()
    conferir("a selfie sai sem a IA", dito and "Tirei a selfie" in dito and not roteiro.recebido)
    conferir("a selfie também está na galeria", len(galeria() - depois) == 1)


def guardar_fotos():
    """Nove fotos da câmera e, mais novos do que elas, dez prints. Devolve o tamanho das sete últimas da câmera."""
    carro = (Path(__file__).parent / "carro.jpg").read_bytes()
    minuto = time.time() // 60 * 60 + 50
    # A cada 40 segundos: há duas do mesmo minuto, e uma janela que só mostra o minuto não diz qual é qual.
    lugares = [("DCIM/Camera", f"IMG_{n}.jpg", minuto - 40 * 60 - 40 * n) for n in range(9)]
    lugares += [("DCIM/Screenshots", f"Screenshot_{n}.jpg", minuto - 20 * 60 - 40 * n) for n in range(10)]
    tamanhos = []
    for pasta in ("DCIM/Camera", "DCIM/Screenshots"):
        celular("mkdir", "-p", f"/sdcard/{pasta}")
    for vez, (pasta, nome, momento) in enumerate(lugares):
        papel = FOTOS / nome
        papel.write_bytes(carro + bytes(1000 * (vez + 1)))
        os.utime(papel, (momento, momento))
        adb("push", "-a", str(papel), f"/sdcard/{pasta}/{nome}")
        tamanhos.append(papel.stat().st_size)
        papel.unlink()
    celular("content", "call", "--uri", "content://media", "--method", "scan_volume", "--arg", "external_primary")
    return tamanhos[:7]


def fotos(pessoa):
    """A pessoa pede as últimas sete fotos. A janela é do Android, e as mais novas nela são prints."""
    certas = guardar_fotos()

    def passos():
        yield usar("whatsapp", contato="11900000002", mensagem="As fotos do carro")
        yield tocar("Adicionar fotos")
        yield usar("escolher_fotos", quantas=7, quais=[])
        fotografar("fotos-entregues")
        yield "Escolhi as sete fotos."

    inicio = len(pessoa.diario.linhas)
    pessoa.pedir("Põe as minhas últimas 7 fotos na conversa com 11900000002 no WhatsApp", passos())
    pessoa.terminar()
    foram = pessoa.diario.procurar("MensagemTeste", lambda t: t.startswith("fotos "), inicio) or ""
    print("   FORAM:", foram, "CERTAS:", certas, flush=True)
    conferir("as sete da câmera, e nenhum print", sorted(map(int, foram.split()[1:])) == sorted(certas))
    conferir("o Piko sabe o que escolheu", any("escolhi 7 fotos" in t for t in roteiro.recebido))


def guardar_boleto():
    papel = FOTOS / "boleto-maio.pdf"
    papel.write_bytes(b"%PDF-1.4 boleto de mentira")
    adb("push", str(papel), "/sdcard/Download/boleto-maio.pdf")
    # Quem baixa um arquivo avisa o Android. O computador não avisa, então o teste pede para ele procurar.
    celular("content", "call", "--uri", "content://media", "--method", "scan_volume", "--arg", "external_primary")


def arquivo(pessoa):
    """Acha um documento e manda para a lixeira, só com o dedo da pessoa."""
    guardar_boleto()

    def passos():
        achados = yield usar("procurar_arquivos", nome="boleto maio", tipo="documento")
        codigo = re.search(r"(a\d+) boleto-maio", achados).group(1)
        yield usar("apagar_arquivos", arquivos=[codigo])
        yield "Mandei o boleto para a lixeira."

    pessoa.pedir("Apaga o boleto de maio dos downloads", passos())
    cartao = pessoa.cartao()
    fotografar("apagar-cartao")
    conferir("apagar abre o cartão", cartao and "boleto-maio.pdf" in cartao["detalhes"])
    conferir("apagar é só com o dedo", cartao["so_toque"])
    conferir("nada sumiu antes do toque", "boleto-maio.pdf" in celular("ls", "/sdcard/Download"))
    pessoa.aprovar(cartao)
    pessoa.terminar()
    sobrou = celular("ls", "-a", "/sdcard/Download").split()
    conferir("saiu da pasta", "boleto-maio.pdf" not in sobrou)
    conferir("está na lixeira do Android", any(n.startswith(".trashed-") for n in sobrou))


def contagem(pessoa):
    """Pedido simples se resolve no celular, sem IA."""
    pessoa.pedir("Me avisa daqui a 10 minutos", iter(()))
    dito = pessoa.terminar()
    conferir("criou a contagem sem usar a IA", dito and "10" in dito and not roteiro.recebido)
    fotografar("contagem")
    celular("am", "force-stop", "com.google.android.deskclock")


def escondido(pessoa):
    """Um banco que se esconde do Piko: ele percebe e passa a vez para a pessoa."""
    abrir_banco("escondido")

    def passos():
        yield usar("abrir_app", nome="Banco Fictício")
        yield usar("esperar_pessoa", recado="Não consigo ver este banco. Abra a Área Pix e toque em Terminei.")
        yield "Certo."

    pessoa.pedir("Abre meu Pix no Banco Fictício", passos())
    espera = pessoa.painel("Terminei")
    fotografar("escondido")
    conferir("percebeu que o banco se esconde", any("não me mostra o que há na tela" in t for t in roteiro.recebido))
    toque(espera["botoes"]["Terminei"])
    conferir("seguiu depois do Terminei", pessoa.terminar())


def voz(pessoa):
    """Toca no mascote, escreve em vez de falar e ouve a resposta. O emulador não tem quem fale com ele."""
    mascote = pessoa.esperar_fechar()
    pessoa.desde = len(pessoa.diario.linhas)
    toque(mascote)
    conferir("o toque no mascote abre o microfone", pessoa._proximo("microfone", 10))
    fotografar("ouvindo")
    # Sem som nenhum, o reconhecedor do Android 14 emperra depois de abrir. Quem fecha é o Piko, em até 30 segundos.
    conferir("sem ninguém falando, o microfone fecha sozinho", pessoa._proximo("ouviu", 45))
    mascote = pessoa.esperar_fechar()
    recado("--ez", "fala", "true")
    pessoa.abrir_menu(mascote)
    menu = pessoa.painel("Escrever um pedido", 10)
    fotografar("menu")
    toque(menu["botoes"]["Escrever um pedido"])
    caixa = pessoa.painel("Enviar", 10)
    time.sleep(2)
    celular("input", "text", "que%shoras%ssao")
    fotografar("escrevendo")
    toque(caixa["botoes"]["Enviar"])
    dito = pessoa.terminar()
    conferir("respondeu ao que foi escrito", dito and dito.startswith(("São ", "É ")))
    time.sleep(1)
    fotografar("falando")
    recado("--ez", "fala", "false")


def gravando():
    """As gravações que o Piko tem abertas agora, como o Android conta."""
    abertas = re.findall(r"active\? true\s*\n\s*(session:.*)", celular("dumpsys", "audio"))
    return [t for t in abertas if PIKO in t]


def pelo_nome(pessoa):
    """Alguém fala perto do celular, sem tocar em nada. O Piko só atende quando a frase começa pelo nome dele."""

    def dizer(frase):
        """Um apito no lugar da voz. Quem entende é de mentira, e sabe a frase pelos ajustes do Android."""
        celular("settings", "put", "global", "fala_de_mentira", frase)
        pessoa.desde = len(pessoa.diario.linhas)
        print("   VOZ:", frase, flush=True)
        apito = [
            int(8000 * math.sin(2 * math.pi * 130 * n / 16000))
            for n in range(16000 * (1 + len(frase.split("|")[0].split())) // 3)
        ]
        gravacao = Path("fala.pcm")
        gravacao.write_bytes(struct.pack(f"<{len(apito)}h", *apito))
        adb("push", str(gravacao), f"{GRAVACAO}.vem")
        celular("mv", f"{GRAVACAO}.vem", GRAVACAO)  # chega inteira de uma vez

    pessoa.esperar_fechar()
    conferir("desligado, não ouve", not gravando())
    recado("--ez", "peloNome", "true")
    time.sleep(3)
    print("   GRAVANDO:", gravando(), flush=True)
    conferir("o Android deixa ele ouvir sem estar na frente", any("silenced:false" in t for t in gravando()))
    recado("--ez", "peloNome", "false", "--es", "gravacao", GRAVACAO, "--es", "entende", MENSAGEIRO)
    time.sleep(1)
    conferir("desligou, soltou o microfone", not gravando())
    recado("--ez", "peloNome", "true")
    time.sleep(1)

    roteiro.comecar(iter(("Não era comigo.",)))
    dizer("Você viu o jogo de ontem")
    conferir("ouviu que era com outra pessoa", pessoa._proximo("escutou", 10, lambda t: len(t["texto"].split()) > 2))
    time.sleep(3)
    conferir("e não apareceu", not pessoa.diario.procurar("PikoTeste", lambda t: t["tipo"] == "painel", pessoa.desde))

    dizer("Piko, que horas são?")
    painel = pessoa._proximo("painel", 10)
    fotografar("pelo-nome")
    conferir("mostra que está ouvindo", painel and "Cancelar" in painel["botoes"])
    calou = time.monotonic() + 5 / 3  # a voz dura isto
    dito = pessoa.terminar()
    conferir("atendeu sem ninguém tocar nele", dito and dito.startswith(("São ", "É ")))
    demorou = time.monotonic() - calou
    conferir(f"sem esperar quem entende perceber o silêncio ({demorou:.0f} s)", demorou < 8)
    pessoa.esperar_fechar()
    time.sleep(1)

    dizer("Piko")
    conferir("chamado só pelo nome, abre o microfone", pessoa._proximo("microfone", 10))
    time.sleep(1)
    toque(pessoa.diario.ultima("PikoTeste", "painel")["botoes"]["Cancelar"])
    pessoa.esperar_fechar()
    time.sleep(1)

    def demorado():
        yield usar("abrir_app", nome="Mensageiro Fictício")
        yield usar("esperar", segundos=8)
        yield "Não era para eu chegar aqui."

    roteiro.comecar(demorado())
    dizer("Piko, abre o mensageiro")
    pessoa.painel("Parar", 15)
    time.sleep(3)
    dizer("Piko, para")
    dito = pessoa.terminar()
    conferir("e para quando mandam", dito is not None and "chegar" not in dito)
    pessoa.esperar_fechar()
    time.sleep(1)

    dizer("Piko, que horas são?|horas são")
    dito = pessoa.terminar()
    conferir("o nome sumiu do texto do fim, e o pedido ficou inteiro", dito and dito.startswith(("São ", "É ")))
    pessoa.esperar_fechar()
    time.sleep(1)

    # Na voz desta pessoa, “Piko” vira “Igor”. Ela diz três frases, e ele passa a atender assim também.
    dizer("Igor, que horas são?")
    conferir("por outro nome, não atende", pessoa._proximo("escutou", 10, lambda t: len(t["texto"].split()) > 2))
    time.sleep(3)
    toque(botao_da_pagina(pessoa, "Ensinar a minha voz"))
    time.sleep(1)
    fotografar("ensinar-voz")
    for resto in ("que horas são", "abre o WhatsApp", "liga a lanterna"):
        dizer(f"Igor {resto}")
        pessoa._proximo("escutou", 15, lambda t: t["acabou"])
        time.sleep(2)
    fotografar("aprendeu-voz")
    celular("input", "keyevent", "KEYCODE_BACK")
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)
    dizer("Igor, que horas são?")
    dito = pessoa.terminar()
    conferir("depois de aprender, atende", dito and dito.startswith(("São ", "É ")))
    toque(botao_da_pagina(pessoa, "Esquecer os nomes que aprendi"))
    time.sleep(1)
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)
    dizer("Igor, que horas são?")
    conferir("esqueceu, e por esse nome não atende mais", not pessoa._proximo("fala", 10))
    recado("--ez", "peloNome", "false")


def boneco(pessoa):
    """A pessoa esconde o mascote, e o Piko continua ligado: ele só aparece junto do painel. E desliga sem ele."""
    toque(botao_da_pagina(pessoa, "Esconder"))
    time.sleep(1)
    fotografar("boneco-opcao")
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)
    limite = time.monotonic() + 15
    while boneco_a_vista() and time.monotonic() < limite:  # a última fala, que ainda estava aberta, fecha sozinha
        time.sleep(1)
    fotografar("boneco-escondido")
    conferir("escondeu, e continua ligado", not boneco_a_vista() and ligado())
    pessoa.pedir("que horas são", iter(()))
    painel = pessoa._proximo("painel", 20)
    fotografar("boneco-trabalhando")
    conferir("enquanto trabalha, aparece", painel and painel["visivel"])
    fechou = pessoa._proximo("fechou", 40)
    conferir("acabou, e some de novo", fechou and not fechou["visivel"] and not boneco_a_vista())
    toque(botao_da_pagina(pessoa, "Mostrar"))
    time.sleep(1)
    conferir("a pessoa pediu, e ele voltou para a tela", boneco_a_vista())
    toque(botao_da_pagina(pessoa, "Desligar"))
    time.sleep(3)
    fotografar("desligado-na-tela")
    conferir("e desliga pela tela do Piko", not ligado())
    ligar(pessoa.diario)


def ligado():
    return "PikoServico" in celular("settings", "get", "secure", "enabled_accessibility_services")


def sair_de_cena(pessoa):
    """O banco recusa um assistente ligado. O Piko copia o Pix pronto, se desliga e só então abre o banco."""
    banco_que_recusa(pessoa)
    respostas = []

    def passos():
        respostas.append((yield usar("abrir_app", nome="Banco Fictício")))
        yield usar("sair_de_cena", app="Banco Fictício", copiar="maria@ficticio.example", valor="50,00")
        yield "Pronto."

    pessoa.pedir("Manda um Pix de 50 reais para maria@ficticio.example pelo Banco Fictício", passos())
    cartao = pessoa.cartao()
    fotografar("sair-cartao")
    conferir("sabe que o banco só abre sem ele", "só abre com você desligado" in respostas[0])
    conferir("o cartão mostra o valor do Pix", cartao["detalhes"].get("Valor") == "R$ 50,00")
    inicio = len(pessoa.diario.linhas)
    pessoa.aprovar(cartao)
    aberto = pessoa.diario.esperar("BancoTeste", lambda t: t in ("abriu sozinho", "recusou"), inicio, 20)
    conferir("o banco abriu com o Piko já desligado", aberto == "abriu sozinho")
    conferir("se desligou", not ligado())
    fotografar("saiu-de-cena")
    toque(na_tela("Pix copia e cola"))
    colado = pessoa.diario.esperar("BancoTeste", lambda t: t.startswith("colou"), inicio, 10) or ""
    conferir("o Pix pronto foi copiado", "maria@ficticio.example" in colado and "540550.00" in colado)


def pix_direto(pessoa):
    """O banco recusa o Piko, mas recebe um Pix de outro aplicativo: ele abre já com o nome, a chave e o valor."""
    for porta, contou in (("endereco", "pix"), ("texto", "texto")):
        banco_que_recusa(pessoa, f"recusa {porta}")

        def passos():
            yield usar("sair_de_cena", app="Banco Fictício", copiar="maria@ficticio.example", valor="50,00")
            yield "Pronto."

        pessoa.pedir("Manda um Pix de 50 reais para maria@ficticio.example pelo Banco Fictício", passos())
        cartao = pessoa.cartao()
        conferir(
            f"{porta}: o cartão diz que já abre preenchido",
            "já abre preenchido" in cartao["detalhes"].get("No banco", ""),
        )
        conferir(f"{porta}: e como ligar o Piko depois", "Para eu voltar" in cartao["detalhes"].get("Depois", ""))
        fotografar(f"direto-{porta}-cartao")
        inicio = len(pessoa.diario.linhas)
        pessoa.aprovar(cartao)
        chegou = pessoa.diario.esperar("BancoTeste", lambda t: t.startswith("recebeu"), inicio, 20) or ""
        conferir(
            f"{porta}: o banco recebeu o Pix pronto",
            chegou.startswith(f"recebeu {contou} 000201") and "maria@ficticio.example" in chegou,
        )
        conferir(
            f"{porta}: e abriu com o Piko desligado",
            pessoa.diario.esperar("BancoTeste", lambda t: t == "abriu sozinho", inicio, 10),
        )
        conferir(
            f"{porta}: sem recusar nenhuma vez",
            not pessoa.diario.procurar("BancoTeste", lambda t: t == "recusou", inicio),
        )
        fotografar(f"direto-{porta}")
        conferir(
            f"{porta}: já está na hora de confirmar",
            all(map(na_tela, ("Revise a transferência", "Maria Teste da Silva", "R$ 50,00"))),
        )
    celular("input", "keyevent", "KEYCODE_HOME")  # ligado com o banco na frente, ele se desligaria de novo
    religar(pessoa.diario)


def abriu_sem_o_piko(pessoa, inicio, como):
    """O banco que recusa o Piko acabou abrindo, com ele desligado?"""
    aberto = pessoa.diario.esperar("BancoTeste", lambda t: t == "abriu sozinho", inicio, 30)
    print("   BANCO:", do_banco(pessoa, inicio), flush=True)
    conferir(f"{como}, o banco abre com o Piko desligado", aberto and not ligado())


def voltou(pessoa, inicio, segundos=30):
    return pessoa.diario.esperar("PikoTeste", lambda t: t["tipo"] == "ligado", inicio, segundos) and ligado()


def tocar_no_icone(pessoa, icone, inicio):
    for _ in range(3):  # num emulador lento, a gaveta pode não subir, e o toque cai no papel de parede
        abrir_gaveta()
        fotografar("gaveta")
        toque(icone)
        if pessoa.diario.esperar("BancoTeste", bool, inicio, 8) or not ligado():
            return


def banco_pelo_icone(pessoa):
    """A pessoa abre o banco com a mão. O Piko sai da frente antes, e volta pelos botões de volume."""
    celular("settings", "put", "secure", "accessibility_shortcut_target_service", SERVICO)
    celular("settings", "put", "secure", "accessibility_shortcut_dialog_shown", "1")
    icone = banco_que_recusa(pessoa)
    print("   ICONE:", icone)
    for como in ("pelo ícone", "por um link"):
        inicio = len(pessoa.diario.linhas)
        if como == "pelo ícone":
            tocar_no_icone(pessoa, icone, inicio)
        else:
            celular("am", "start", "-n", f"{BANCO}/ficticio.BancoActivity")
        abriu_sem_o_piko(pessoa, inicio, como)
        fotografar("banco-" + como.split()[-1])
        celular("input", "keyevent", "KEYCODE_HOME")
        if int(celular("getprop", "ro.build.version.sdk")) < 34:
            ligar(pessoa.diario, fico_ligado_em="")
            continue
        inicio = len(pessoa.diario.linhas)
        celular("input", "keycombination", "-t", "4000", "KEYCODE_VOLUME_UP", "KEYCODE_VOLUME_DOWN")
        conferir("os botões de volume ligam o Piko de novo", voltou(pessoa, inicio, 15))


def volta_sozinho(pessoa):
    """Com a liberação pelo cabo, o Piko se desliga quando o banco abre e se liga quando a pessoa sai dele."""
    comandos = re.findall(
        r"-d shell ((?:pm grant|appops set) .*?) >",
        (Path(__file__).parent.parent / "voltar-sozinho.cmd").read_text(encoding="utf-8"),
    )
    conferir("o arquivo do Windows tem os dois comandos", len(comandos) == 2)
    for comando in comandos:
        print("   LIBERA:", comando, celular(*comando.replace("%PIKO%", PIKO).split()))
    icone = banco_que_recusa(pessoa)

    def abrir(como):
        inicio = len(pessoa.diario.linhas)
        if como == "pelo ícone":
            tocar_no_icone(pessoa, icone, inicio)
        else:
            celular("am", "start", "-n", f"{BANCO}/ficticio.BancoActivity")
        abriu_sem_o_piko(pessoa, inicio, como)

    def sair():
        inicio, comeco = len(pessoa.diario.linhas), time.monotonic()
        celular("input", "keyevent", "KEYCODE_HOME")
        conferir("saiu do banco, e o Piko voltou sozinho", voltou(pessoa, inicio))
        print(f"   VOLTOU em {time.monotonic() - comeco:.0f} s", flush=True)

    abrir("pelo ícone")
    celular("cmd", "statusbar", "expand-notifications")
    time.sleep(2)
    fotografar("volta-aviso")
    celular("cmd", "statusbar", "collapse")
    sair()
    fotografar("voltou")

    # Do banco direto para o Claude, a volta também é rápida: é lá que a pessoa pede a próxima coisa.
    print(adb("install", "-r", str(next(Path(sys.argv[1]).rglob("mentira-claude-debug.apk"))), segundos=180))
    abrir("por um link")
    inicio, comeco = len(pessoa.diario.linhas), time.monotonic()
    celular("am", "start", "-n", f"{CLAUDE}/ficticio.ClaudeActivity")
    conferir("foi do banco para o Claude, e o Piko voltou em segundos", voltou(pessoa, inicio, 20))
    print(f"   VOLTOU em {time.monotonic() - comeco:.0f} s", flush=True)
    adb("uninstall", CLAUDE)

    abrir("por um link")
    celular("am", "start", "-n", f"{MENSAGEIRO}/ficticio.MensageiroActivity")
    time.sleep(15)
    conferir("foi copiar a chave na conversa, e ele não voltou no meio", not ligado())
    celular("am", "start", "-n", f"{BANCO}/ficticio.BancoActivity")
    time.sleep(2)
    celular("input", "keyevent", "KEYCODE_SLEEP")
    time.sleep(12)
    conferir("com a tela apagada, também não", not ligado())
    celular("input", "keyevent", "KEYCODE_WAKEUP")
    celular("wm", "dismiss-keyguard")
    time.sleep(12)
    conferir("de volta ao banco, continua desligado", not ligado())
    sair()

    # Ligado com o banco já na frente, ele sai de novo, e a tela do banco fica como estava.
    abrir("por um link")
    inicio = len(pessoa.diario.linhas)
    celular("settings", "put", "secure", "enabled_accessibility_services", SERVICO)
    pessoa.diario.esperar("PikoTeste", lambda t: t["tipo"] == "ligado", inicio, 20)
    time.sleep(3)
    conferir("com o banco na frente, ele não fica ligado", not ligado())
    print("   BANCO:", do_banco(pessoa, inicio), flush=True)
    conferir("e o banco não recomeça", not do_banco(pessoa, inicio))
    sair()

    # Alguns celulares desligam o Piko ao limpar os aplicativos. Abrir o Piko basta para ligar.
    desligar()
    inicio = len(pessoa.diario.linhas)
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    conferir("abrir o Piko já liga o Piko", voltou(pessoa, inicio, 15))
    time.sleep(1)
    fotografar("inicio-liberado")
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(1)
    pessoa.abrir_menu(pessoa.diario.ultima("PikoTeste", "ligado")["mascote"])
    toque(pessoa.painel("Desligar o Piko", 10)["botoes"]["Desligar o Piko"])
    time.sleep(2)
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(4)
    conferir("mas desligado pelo menu ele continua desligado", not ligado())
    celular("input", "keyevent", "KEYCODE_HOME")
    celular("pm", "revoke", PIKO, "android.permission.WRITE_SECURE_SETTINGS")
    ligar(pessoa.diario)


def fechar(pessoa):
    """Sair da tela do Piko não desliga nada, e ela some da lista de onde a pessoa fecha os aplicativos."""
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(2)
    for _ in range(3):  # num emulador que acabou de ligar, a tecla pode se perder
        celular("input", "keyevent", "KEYCODE_APP_SWITCH")
        time.sleep(3)
        if not re.search(rf"ResumedActivity.*? {PIKO}/", celular("dumpsys", "activity", "activities")):
            break
    fotografar("recentes")
    # Vale o que a pessoa vê: a lista inteira do Android guarda também o que ela já fechou.
    lista = celular("dumpsys", "activity", "recents").split("Visible recent tasks")[-1]
    print("\n".join(t.strip()[:200] for t in lista.splitlines() if PIKO in t))
    conferir("a tela do Piko não fica na lista", PIKO not in lista)
    celular("input", "keyevent", "KEYCODE_HOME")
    pessoa.pedir("que horas são", iter(()))
    conferir("e ele continua ligado", pessoa.terminar())


def atalho(pessoa):
    """O atalho do Android, de segurar os dois botões de volume, desliga e liga o Piko."""
    celular("settings", "put", "secure", "accessibility_shortcut_target_service", SERVICO)
    celular("settings", "put", "secure", "accessibility_shortcut_dialog_shown", "1")

    def segurar():
        print(celular("input", "keycombination", "-t", "4000", "KEYCODE_VOLUME_UP", "KEYCODE_VOLUME_DOWN"))
        time.sleep(3)
        return ligado()

    antes = ligado()
    depois = segurar()
    volta = segurar()
    fotografar("atalho")
    conferir(f"o atalho desliga e liga ({antes}, {depois}, {volta})", antes and not depois and volta)


def janelas(quantas):
    """Onde estão o mascote e o painel, sem perguntar ao Piko. Espera até serem tantas quantas se quer."""
    limite = time.monotonic() + 20
    while True:
        blocos = celular("dumpsys", "window", "windows").split("  Window #")
        nossos = [b for b in blocos if " Piko}" in b.split("\n")[0]]
        lugar = r"rame=\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\] last"
        onde = [tuple(map(int, re.search(lugar, b).groups())) for b in nossos]
        # Quem acabou de aparecer ainda não tem tamanho, e um toque ali cairia no canto da tela.
        if len(onde) == quantas and all(d > e and b > c for e, c, d, b in onde) or time.monotonic() > limite:
            return onde
        time.sleep(0.3)


def boneco_a_vista():
    """O Android está desenhando o mascote?"""
    blocos = celular("dumpsys", "window", "windows").split("  Window #")
    return any(" Piko}" in b.split("\n")[0] and "mViewVisibility=0x0" in b for b in blocos)


def na_tela(texto, menos="nenhum"):
    """Onde está quem começa com esse texto. Só com o Piko desligado: este comando do Android derruba os serviços.

    Serve para as telas que o Piko de teste não conta. `menos` é um aplicativo que não vale.
    """
    leu = celular("uiautomator", "dump", "/sdcard/tela.xml")
    lugar = rf'text="{re.escape(texto)}(?![^>]* package="{menos}")[^>]* bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"'
    achado = re.search(lugar, celular("cat", "/sdcard/tela.xml"))
    if not achado:
        print("   NÃO ESTÁ NA TELA:", texto, leu.strip(), flush=True)
        return None
    esquerda, cima, direita, baixo = map(int, achado.groups())
    return (esquerda + direita) // 2, (cima + baixo) // 2


def achar_na_tela(padrao, vezes=5, menos=""):
    """Como na_tela, com um padrão: o texto do Android muda de uma versão para a outra. Devolve o lugar e o texto."""
    for _ in range(vezes):
        celular("uiautomator", "dump", "/sdcard/tela.xml")
        lido = celular("cat", "/sdcard/tela.xml")
        for texto, pacote, *lados in re.findall(
            r'text="([^"]+)"[^>]* package="([^"]*)"[^>]* bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', lido
        ):
            if pacote != menos and re.search(padrao, texto, re.IGNORECASE):
                esquerda, cima, direita, baixo = map(int, lados)
                return ((esquerda + direita) // 2, (cima + baixo) // 2), texto
        time.sleep(2)
    print("   NÃO ACHEI:", padrao, "em", re.findall(r'text="([^"]+)"', lido), flush=True)
    return None, ""


def tocar_na_tela(padrao, vezes=5, menos=""):
    onde, texto = achar_na_tela(padrao, vezes, menos)
    print("   TOCOU:", texto or f"nada como {padrao}", flush=True)
    if onde:
        toque(onde)
        time.sleep(1.5)
        na_frente = re.search(r"ResumedActivity.*? (\S+/\S+)", celular("dumpsys", "activity", "activities"))
        print("   NA FRENTE:", na_frente and na_frente[1], flush=True)
    return bool(onde)


def preparar_celular(pessoa):
    """A instalação guiada, sem cabo: a pessoa pareia com o próprio celular e liga o Piko com um toque."""
    desligar()
    recado("--ez", "ligar", "false")  # como quem acabou de instalar: ainda não o ligou nenhuma vez
    celular("pm", "revoke", PIKO, "android.permission.WRITE_SECURE_SETTINGS")
    celular("appops", "set", PIKO, "GET_USAGE_STATS", "default")
    celular("settings", "put", "global", "development_settings_enabled", "0")
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(4)
    fotografar("preparar-inicio")
    conferir("a primeira tela oferece a preparação", tocar_na_tela("^Começar$"))
    fotografar("preparar-opcoes")
    conferir("sem as opções do desenvolvedor, é por elas que começa", tocar_na_tela("^Abrir “Sobre o telefone”"))
    ligou = False
    for _ in range(3):  # num emulador lento, o dedo que rola pode virar um toque e abrir outra página
        time.sleep(4)
        for _ in range(8):  # o número da versão é o último da página, que tem um relógio e por isso não se deixa ler
            celular("input", "swipe", "900", "1900", "900", "500", "400")
        time.sleep(1)
        fotografar("preparar-sete")
        for _ in range(7):
            toque((400, 2185))
        time.sleep(1)
        ligou = celular("settings", "get", "global", "development_settings_enabled") == "1"
        if ligou:
            break
        celular("input", "keyevent", "KEYCODE_HOME")
        time.sleep(2)
        celular("am", "start", "-W", "-a", "android.settings.DEVICE_INFO_SETTINGS")
    conferir("sete toques mostram as opções do desenvolvedor", ligou)
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(3)
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(3)
    tocar_na_tela("^Começar$")
    fotografar("preparar-parear")
    conferir("com elas, vai direto para o pareamento", tocar_na_tela("^Abrir$"))
    time.sleep(2)
    fotografar("preparar-ajustes")

    # Daqui em diante, o que a pessoa faz nos ajustes do Android.
    celular("settings", "put", "global", "adb_wifi_enabled", "1")
    time.sleep(3)
    fotografar("preparar-rede")
    tocar_na_tela("^(sempre )?permitir$|^allow$", 3)
    if celular("settings", "get", "global", "adb_wifi_enabled") != "1":
        celular("settings", "put", "global", "adb_wifi_enabled", "1")
    wifi = r"^depuração (por|sem) (wi-?fi|fio)$"
    # O Android às vezes abre a lista longe do item: sobe até o topo, e só então desce.
    for de, ate in ((900, 1500),) * 2 + ((700, 1900),) * 6 + ((1500, 600),) * 12:
        if achar_na_tela(wifi, 2, menos=PIKO)[0]:
            break
        celular("input", "swipe", "900", str(de), "900", str(ate), "800")
    tocar_na_tela(wifi, menos=PIKO)
    time.sleep(2)
    fotografar("preparar-wifi")
    conferir("chegou ao pareamento do Android", tocar_na_tela("parear.*código de pareamento", menos=PIKO))
    _, codigo = achar_na_tela(r"^\d{6}$")
    conferir("o Android mostra o código", codigo)
    time.sleep(6)
    celular("cmd", "statusbar", "expand-notifications")
    time.sleep(2)
    fotografar("preparar-aviso")
    if not achar_na_tela("^digitar o código$", 2)[0]:  # com outros avisos, o do Piko vem recolhido: a pessoa o abre
        recolhido, _ = achar_na_tela("^achei. digite aqui")
        if recolhido:
            toque((965, recolhido[1]))  # a setinha
            time.sleep(2)
        fotografar("preparar-aberto")
    conferir("a notificação do Piko pede o código", tocar_na_tela("^digitar o código$"))
    celular("input", "text", codigo)
    fotografar("preparar-codigo")
    celular("input", "keyevent", "KEYCODE_ENTER")

    def liberado():
        return "WRITE_SECURE_SETTINGS: granted=true" in celular("dumpsys", "package", PIKO)

    limite = time.monotonic() + 60
    while (
        not (liberado() and "allow" in celular("appops", "get", PIKO, "GET_USAGE_STATS")) and time.monotonic() < limite
    ):
        time.sleep(2)
    fotografar("preparar-fim")
    print(adb("logcat", "-d", "-s", "Piko:W")[-600:], flush=True)
    conferir("pareou e fez a liberação, sem cabo", liberado())
    limite = time.monotonic() + 30
    while celular("settings", "get", "global", "adb_wifi_enabled") != "0" and time.monotonic() < limite:
        time.sleep(2)
    conferir("e desligou a depuração por Wi-Fi", celular("settings", "get", "global", "adb_wifi_enabled") == "0")
    conferir("a bateria não o desliga mais", PIKO in celular("cmd", "deviceidle", "whitelist"))
    celular("cmd", "statusbar", "collapse")
    celular("input", "keyevent", "KEYCODE_HOME")
    time.sleep(3)  # senão a tela inicial pode chegar depois, por cima do Piko
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(3)
    tocar_na_tela("^Começar$")
    fotografar("preparar-ligar")
    inicio = len(pessoa.diario.linhas)
    conferir("o segundo passo é um toque", tocar_na_tela("^Concordo, ligar$"))
    conferir("e o Piko ligou, sem passar pelos ajustes", voltou(pessoa, inicio, 20))
    time.sleep(2)
    fotografar("preparar-pronto")
    celular("pm", "revoke", PIKO, "android.permission.WRITE_SECURE_SETTINGS")


def ensinar(pessoa):
    """Ela fala um passo por vez, ele faz, anota e mostra a lista. Depois repete, e a licença da aula não sobra."""

    def aula(botao="Terminar"):
        painel = pessoa.painel(botao, 60)
        print("   LISTA:", painel and painel["textos"], flush=True)
        return painel or {"textos": [], "botoes": {}}

    def tem(painel, *linhas):
        return all(any(linha in texto for texto in painel["textos"]) for linha in linhas)

    pessoa.pedir("vou te ensinar a fazer o oi", iter(()))
    conferir("começa sem gastar IA", "primeiro passo" in (pessoa.terminar() or "") and not roteiro.recebido)
    conferir("e mostra que está aprendendo", tem(aula(), "Aprendendo: fazer o oi"))

    pessoa.pedir("abre o Mensageiro Fictício", iter(()))
    conferir("faz na hora e pede o próximo", "E agora?" in (pessoa.terminar() or ""))
    conferir("o passo aparece na lista", tem(aula(), "1. abre o Mensageiro Fictício"))

    def abrir_conversa():
        tela = yield usar("ver_tela")
        if "Toque para conversar" not in tela:
            yield tocar("Voltar")
        yield tocar("João Teste")
        yield "Abri a conversa."

    pessoa.pedir("clica no João Teste", abrir_conversa())
    cartao = pessoa.cartao()
    fotografar("ensinar-licenca")
    conferir(
        "a licença diz até quando vale", cartao and cartao["detalhes"].get("Vale até") == "você terminar de ensinar"
    )
    pessoa.aprovar(cartao)
    pessoa.terminar()
    conferir("a IA sabe que é uma aula", "<ensinando>" in roteiro.recebido[0])
    aula("Apagar o último")

    def mais_opcoes():
        yield tocar("Mais opções")
        yield "Toquei."

    pessoa.pedir("clica nos três pontinhos", mais_opcoes())
    pessoa.terminar()
    lista = aula("Apagar o último")
    fotografar("ensinar-lista")
    conferir(
        "na mesma aula, não pergunta de novo, e a lista cresce", tem(lista, "2. clica no João", "3. clica nos três")
    )
    pessoa.desde = len(pessoa.diario.linhas)
    toque(lista["botoes"]["Apagar o último"])
    conferir("apaga o último com um toque", "Apaguei" in (pessoa.terminar() or ""))
    lista = aula("Apagar o último")
    conferir("e a lista encolhe", tem(lista, "2. clica no João") and not tem(lista, "3. "))
    pessoa.desde = len(pessoa.diario.linhas)
    toque(lista["botoes"]["Terminar"])
    conferir("guarda a rotina", "com 2 passos" in (pessoa.terminar() or ""))

    lidas = []

    def repetir():
        lidas.append((yield usar("ver_rotina", nome="fazer o oi")))
        yield tocar("Mais opções")
        yield "Pronto."

    pessoa.pedir("faz o oi", repetir())
    cartao = pessoa.cartao()
    conferir(
        "depois da aula, a licença não vale mais", cartao and cartao["detalhes"].get("Vale até") == "o fim deste pedido"
    )
    pessoa.recusar(cartao)
    pessoa.terminar()
    conferir("repete pelo nome, com os passos dela", lidas and "clica no João Teste" in lidas[0])
    onde = botao_da_pagina(pessoa, "Esquecer")
    fotografar("ensinar-guardada")
    toque(onde)
    time.sleep(1)

    def esquecida():
        lidas.append((yield usar("ver_rotina", nome="fazer o oi")))
        yield "Isso eu não sei."

    pessoa.pedir("faz o oi", esquecida())
    pessoa.terminar()
    conferir("esqueceu pelo aplicativo", "não ensinou" in lidas[-1])


def descer_ate_o_aviso(padrao):
    """Abre as notificações. Com muitas, a que se procura fica abaixo, e a pessoa rola."""
    celular("cmd", "statusbar", "expand-notifications")
    time.sleep(2)
    if not achar_na_tela(padrao, 2)[0]:
        celular("input", "swipe", "500", "1700", "500", "700", "400")
        time.sleep(1)


def atualiza(pessoa):
    """Versão nova pelo Wi-Fi: a de outra chave é recusada, e a certa entra com a tela apagada, sem perder nada."""
    onde, apks = f"http://10.0.2.2:{PORTA}/versoes", Path(sys.argv[1])

    def codigo():
        return re.search(r"versionCode=(\d+)", celular("dumpsys", "package", PIKO))[1]

    def procurar(arquivo, etiqueta="celular-v99.0.0"):
        PAGINAS["/versoes/Piko.apk"] = next(apks.rglob(arquivo)).read_bytes()
        PAGINAS["/versoes"] = json.dumps(
            [{"tag_name": etiqueta, "assets": [{"browser_download_url": f"{onde}/Piko.apk"}]}]
        )
        inicio = len(pessoa.diario.linhas)
        recado("--es", "versoes", onde)
        disse = pessoa.diario.esperar("PikoTeste", lambda t: t["tipo"] == "fala", inicio, 60)
        print("   PIKO:", disse, flush=True)
        return (disse or {}).get("texto", "")

    celular("pm", "grant", PIKO, "android.permission.WRITE_SECURE_SETTINGS")
    celular("appops", "set", PIKO, "REQUEST_INSTALL_PACKAGES", "allow")  # também vem com a liberação
    antes = codigo()
    conferir("a versão do Windows não interessa", "mais nova" in procurar("versao-nova.apk", "v99.0.0"))
    conferir("a assinada por outra chave é recusada", "assinatura" in procurar("versao-de-outro.apk"))
    conferir("a certa é baixada", "Baixei a versão 99.0.0" in procurar("versao-nova.apk"))
    time.sleep(6)
    conferir("com a tela acesa, não instala", codigo() == antes)
    inicio = len(pessoa.diario.linhas)
    celular("input", "keyevent", "KEYCODE_SLEEP")
    if int(celular("getprop", "ro.build.version.sdk")) < 31:  # neste Android, a última palavra é da pessoa
        time.sleep(15)
        celular("input", "keyevent", "KEYCODE_WAKEUP")
        celular("wm", "dismiss-keyguard")
        descer_ate_o_aviso("toque para instalar|há uma versão nova")
        fotografar("atualiza-aviso")
        conferir("o aviso pede um toque", tocar_na_tela("toque para instalar|há uma versão nova"))
        if achar_na_tela("^configura|^settings$", 2)[0]:  # a primeira vez pede para confiar no Piko
            celular("appops", "set", PIKO, "REQUEST_INSTALL_PACKAGES", "allow")
            celular("input", "keyevent", "KEYCODE_BACK")
        fotografar("atualiza-pergunta")
        tocar_na_tela("^(instalar|atualizar|install|update)$")
    limite = time.monotonic() + 90
    while codigo() == antes and time.monotonic() < limite:
        time.sleep(2)
    print(adb("logcat", "-d", "-s", "Piko:W")[-900:], flush=True)
    conferir("a versão nova entrou", codigo() == "99")
    celular("input", "keyevent", "KEYCODE_WAKEUP")
    celular("wm", "dismiss-keyguard")
    conferir("e o Piko voltou a ficar ligado", voltou(pessoa, inicio, 40))
    conferir("com a liberação", "WRITE_SECURE_SETTINGS: granted=true" in celular("dumpsys", "package", PIKO))
    descer_ate_o_aviso("o piko foi atualizado")
    conferir("e avisou", achar_na_tela("o piko foi atualizado")[0])
    fotografar("atualiza-pronto")
    celular("cmd", "statusbar", "collapse")


def agendar(pessoa):
    """Ela aprova ao agendar. Na hora a mensagem vai sozinha; com o celular bloqueado, avisa e espera por ela."""
    inicio = len(pessoa.diario.linhas)

    def enviadas():
        return [t for de, t in pessoa.diario.linhas[inicio:] if de == "MensagemTeste" and "|" in t]

    def daqui_a(segundos):
        agora = datetime.fromisoformat(celular("date", "+%Y-%m-%dT%H:%M:%S"))
        return (agora + timedelta(seconds=segundos)).isoformat()

    def marcar(texto, segundos):
        def passos():
            achados = yield usar("procurar_contato", nome="Maria")
            codigo = re.search(r'"codigo":"(c\d+)"', achados)[1]
            dados = {"contato": codigo, "mensagem": texto, "rotina": "", "aviso": ""}
            yield usar("agendar", quando=daqui_a(segundos), **dados)
            yield "Agendei."

        pessoa.pedir(f"daqui a pouco manda para a Maria: {texto}", passos())
        cartao = pessoa.cartao()
        pessoa.aprovar(cartao)
        pessoa.terminar()
        return cartao

    cartao = marcar("Bom dia! Chego às 9.", 50)
    conferir("o cartão vem ao agendar, com o texto", cartao["detalhes"].get("Mensagem") == "Bom dia! Chego às 9.")
    conferir("e não manda antes da hora", not enviadas())
    aviso = pessoa.painel("Cancelar", 90)
    fotografar("agendar-aviso")
    conferir("na hora, mostra o que vai sair", aviso and "Bom dia! Chego às 9." in aviso["textos"])
    disse = pessoa.terminar() or ""
    conferir("mandou, sem outro cartão", "Mandei a mensagem agendada" in disse)
    conferir("uma vez só, e igual", [e.split("|", 1)[1] for e in enviadas()] == ["Bom dia! Chego às 9."])

    marcar("Já acordei", 30)
    celular("input", "keyevent", "KEYCODE_SLEEP")
    pessoa._proximo("tela", 20, lambda t: not t["acesa"])
    time.sleep(45)
    conferir("bloqueado, não manda", len(enviadas()) == 1)
    conferir("e avisa que está na hora", "Hora da mensagem" in celular("dumpsys", "notification", "--noredact"))
    celular("input", "keyevent", "KEYCODE_WAKEUP")
    celular("wm", "dismiss-keyguard")
    pessoa.terminar()
    conferir("desbloqueou, e foi", [e.split("|", 1)[1] for e in enviadas()][1:] == ["Já acordei"])

    marcar("Não era para ir", 3600)
    onde = botao_da_pagina(pessoa, "Cancelar")
    fotografar("agendar-lista")
    toque(onde)
    time.sleep(1)

    lidas = []

    def ver():
        lidas.append((yield usar("agendados", cancelar="")))
        yield "Não há nada."

    pessoa.pedir("o que está agendado?", ver())
    pessoa.terminar()
    conferir("cancelou pela lista", lidas and '"agendados":[]' in lidas[0])


def lista_longa(pessoa):
    """Sessenta linhas que não cabem na tela, lidas de uma vez, na ordem."""
    lidas = []

    def passos():
        tela = yield usar("abrir_app", nome="Mensageiro Fictício")
        if "Lista da festa" not in tela:
            yield tocar("Voltar")
        yield tocar("Lista da festa")
        lidas.append((yield usar("ler_lista", direcao="baixo", ate="")))
        yield usar("tecla", qual="inicio")
        yield "São 60 convidados."

    pessoa.pedir("No Mensageiro Fictício, quem está na lista da festa?", passos())
    pessoa.terminar()
    achados = [int(n) for n in re.findall(r"convidado (\d+)", lidas[0])] if lidas else []
    conferir("leu a lista inteira, sem repetir nem pular", achados == list(range(1, 61)))
    print("   LEU:", achados, flush=True)
    celular("am", "force-stop", MENSAGEIRO)


def chega(quem, texto):
    destino = f"{MENSAGEIRO}/ficticio.RespostaReceiver"
    celular("am", "broadcast", "--include-stopped-packages", "-n", destino, "--es", "chega", f"{quem}|{texto}")
    time.sleep(2)


def notificacoes(pessoa):
    """Responde sem abrir o aplicativo, com o mesmo cartão de um envio. E uma notificação começa o que foi combinado."""
    inicio = len(pessoa.diario.linhas)
    celular("cmd", "notification", "allow_listener", f"{PIKO}/piko.celular.OuvinteServico")
    time.sleep(3)

    def enviadas():
        return [t for de, t in pessoa.diario.linhas[inicio:] if de == "MensagemTeste" and "|" in t]

    def responder(texto):
        def passos():
            lido = yield usar("ver_notificacoes")
            lidas.append(lido)
            codigo = re.search(r"(n\d+) Mensageiro Fictício, Maria", lido)[1]
            yield usar("responder_notificacao", notificacao=codigo, mensagem=texto)
            yield "Pronto."

        pessoa.pedir("responde a Maria pela notificação", passos())
        return pessoa.cartao()

    lidas = []
    chega("Maria Teste", "Vem jantar?")
    cartao = responder("Hoje não dá")
    conferir("a notificação chega como dado", lidas and "Vem jantar?" in lidas[0] and "conteudo_da_tela" in lidas[0])
    pessoa.recusar(cartao)
    pessoa.terminar()
    conferir("sem o sim, não responde", not enviadas())
    cartao = responder("Já vou!")
    fotografar("notificacao-cartao")
    conferir("o cartão diz para quem e o quê", cartao["detalhes"].get("Para") == "Maria Teste")
    conferir("sem abrir o aplicativo", MENSAGEIRO not in celular("dumpsys", "activity", "activities"))
    pessoa.aprovar(cartao)
    pessoa.terminar()
    time.sleep(1)
    conferir("e foi pela notificação", enviadas() == ["Maria Teste|Já vou!"])

    def combinar(evento, aviso, **resto):
        def passos():
            dados = {"app": "", "de": "", "lugar": "", "rotina": ""} | resto
            respostas.append((yield usar("quando_acontecer", evento=evento, aviso=aviso, **dados)))
            yield "Combinado."

        respostas = []
        pessoa.pedir("me avisa quando isso acontecer", passos())
        cartao = pessoa.cartao()
        pessoa.aprovar(cartao)
        pessoa.terminar()
        return respostas

    def avisou(o_que, segundos=20):
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            if o_que in celular("dumpsys", "notification", "--noredact"):
                return True
            time.sleep(2)
        return False

    combinar("notificacao", "Separar o presente", app="Mensageiro Fictício", de="João")
    chega("Maria Teste", "Oi")
    conferir("a de outra pessoa não começa nada", not avisou("Separar o presente", 6))
    chega("João Teste", "Cheguei")
    conferir("a certa começa", avisou("Separar o presente"))
    fotografar("notificacao-gatilho")

    if int(celular("getprop", "ro.build.version.sdk")) >= 31:
        lugar(combinar, avisou)
    celular("cmd", "notification", "disallow_listener", f"{PIKO}/piko.celular.OuvinteServico")


def atendente(pessoa):
    """Chega mensagem, e o Piko sugere a resposta num aviso. Para quem ela escolheu, vai sozinho após a contagem."""
    celular("cmd", "notification", "allow_listener", f"{PIKO}/piko.celular.OuvinteServico")
    celular("pm", "grant", PIKO, "android.permission.POST_NOTIFICATIONS")
    time.sleep(3)
    inicio = len(pessoa.diario.linhas)

    def deixar(**resto):
        dados = {"ligado": True, "texto": "Entregamos até sábado.", "apps": [MENSAGEIRO], "de": 0, "ate": 0} | resto
        recado("--es", "escopo", em_base64(dados))

    def enviadas():
        return [t for de, t in pessoa.diario.linhas[inicio:] if de == "MensagemTeste" and "|" in t]

    def no_aviso(texto):
        return ate(lambda: texto in celular("dumpsys", "notification", "--noredact"))

    recado("--ez", "limpar", "true")  # os avisos dos outros cenários: juntos, o Android esconde os botões
    deixar()
    parecer.update(responde=True, resposta="Entregamos sim, até sábado.", motivo="")
    chega("Maria Teste", "Entregam no sábado?")
    conferir("a mensagem que chega é que aciona", no_aviso("Responder Maria Teste?"))
    conferir("a IA recebeu a pergunta e o escopo", atendidos and "Entregam no sábado?" in atendidos[-1])
    conferir("sem o toque dela, nada vai", not enviadas())
    celular("cmd", "statusbar", "expand-notifications")
    time.sleep(2)
    fotografar("atendente-sugere")
    conferir("o aviso tem o botão de enviar", tocar_na_tela("^enviar$"))
    conferir("com o toque, a resposta foi", ate(lambda: enviadas() == ["Maria Teste|Entregamos sim, até sábado."], 10))
    celular("cmd", "statusbar", "collapse")

    parecer.update(responde=False, resposta="", motivo="é reclamação")
    chega("Maria Teste", "Veio tudo quebrado")
    conferir("fora do escopo, avisa e deixa com ela", no_aviso("Maria Teste precisa de você") and len(enviadas()) == 1)

    deixar(sozinho=True, contatos=["João Teste"])
    parecer.update(responde=True, resposta="Até sábado.", motivo="")
    chega("João Teste", "Entregam quando?")
    conferir("para quem está na lista, conta antes", no_aviso("Respondo João Teste em"))
    conferir("e vai sozinho", ate(lambda: enviadas()[1:] == ["João Teste|Até sábado."]))
    conferir("e conta o que respondeu", no_aviso("Respondi João Teste"))

    # Com o recado ligado, quem não está na lista também recebe, sem IA e uma vez só. O atendente espera.
    # Fora do WhatsApp, vai sem o nome.
    antes, pensou = len(enviadas()), len(atendidos)
    ate_quando = (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
    dados = {"texto": "Oi, {nome}! Já te respondo.", "apps": [MENSAGEIRO], "ate": ate_quando, "desde": 0}
    recado("--es", "recado", em_base64(dados))
    chega("Bia Teste", "Está aí?")
    conferir("o recado vai para qualquer um", ate(lambda: len(enviadas()) == antes + 1))
    conferir("com o texto que ela aprovou", enviadas()[-1] == "Bia Teste|Oi! Já te respondo.")
    chega("Bia Teste", "Alô?")
    chega("João Teste", "E hoje?")
    conferir("quem está na lista recebe o recado também", ate(lambda: enviadas()[-1].startswith("João Teste|Oi")))
    time.sleep(8)
    conferir("uma vez para cada um, e sem IA", len(enviadas()) == antes + 2 and len(atendidos) == pensou)

    toque(botao_da_pagina(pessoa, "Ver"))
    time.sleep(3)
    fotografar("atendente-tela")
    recado("--es", "recado", em_base64({}))
    deixar(ligado=False)
    pessoa.desde = len(pessoa.diario.linhas)
    celular("cmd", "notification", "disallow_listener", f"{PIKO}/piko.celular.OuvinteServico")


def em_base64(dados):
    return base64.b64encode(json.dumps(dados).encode()).decode()


def ate(pronto, segundos=30):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if pronto():
            return True
        time.sleep(1)
    return False


def atendente_pedido(pessoa):
    """O cliente pede por áudio. O Piko transcreve, responde e começa a rotina. E o Claude do plano atende bloqueado."""
    celular("cmd", "notification", "allow_listener", f"{PIKO}/piko.celular.OuvinteServico")
    celular("pm", "grant", PIKO, "android.permission.POST_NOTIFICATIONS")
    time.sleep(3)
    inicio = len(pessoa.diario.linhas)
    atendidos.clear()
    escopo = {"ligado": True, "texto": "Entregamos até sábado.", "apps": [MENSAGEIRO], "de": 0, "ate": 0}
    escopo |= {"sozinho": True, "contatos": ["João Teste"], "assunto": "caixa", "rotina": "pedir caixa", "maximo": 10}
    escopo["confirmacao"] = "Suas {quantidade} caixas foram liberadas."
    rotina = [{"nome": "pedir caixa", "passos": [{"dito": "abre o sistema", "feito": []}]}]
    recado("--es", "escopo", em_base64(escopo), "--es", "rotinas", em_base64(rotina))

    def enviadas():
        return [t for de, t in pessoa.diario.linhas[inicio:] if de == "MensagemTeste" and "|" in t]

    chega("Maria Teste", "Preciso de cinco caixas")
    time.sleep(8)
    conferir("a mensagem de quem não foi escolhido nem vai para a IA", not atendidos)

    parecer.update(responde=True, resposta="Certo, vou encaminhar 5.", motivo="", quantidade=5)

    def passos():
        yield usar("abrir_app", nome="Mensageiro Fictício")
        yield "Concluído: pedi as caixas."

    roteiro.comecar(passos())
    chega("João Teste", "🎤 Mensagem de voz (0:05)")
    conferir("o áudio chega à IA transcrito", ate(lambda: any("Preciso de cinco caixas" in t for t in atendidos), 45))
    fotografar("atendente-audio")
    conferir("e a resposta vai", ate(lambda: enviadas() == ["João Teste|Certo, vou encaminhar 5."]))
    conferir("com o número, a rotina começa", ate(lambda: roteiro.recebido))
    pedido = " ".join(roteiro.recebido)
    conferir("com o cliente e a quantidade", "“João Teste”" in pedido and "a quantidade é 5" in pedido)
    liberado = "João Teste|Suas 5 caixas foram liberadas."
    conferir("e no fim o cliente fica sabendo", ate(lambda: enviadas()[1:] == [liberado], 40))

    with ClaudeDoPlano() as claude:
        chamados.clear()
        recado("--es", "tarefa", f"http://10.0.2.2:{PORTA}/tarefa sk-ant-oat01-ficha-de-mentira-com-bastante-letra")
        celular("input", "keyevent", "KEYCODE_SLEEP")
        time.sleep(3)
        chega("João Teste", "Entregam no sábado?")
        conferir("com a tela apagada, chama o Claude da conta", ate(lambda: chamados))
        lido = claude.usar("ver_tela")
        conferir("ele recebe a mensagem e o escopo", "Entregam no sábado?" in lido and "Entregamos até sábado." in lido)
        conferir("e não alcança o celular", "só dá para responder" in claude.usar("abrir_app", nome="Banco Fictício"))
        fala = {"responde": True, "resposta": "Até sábado.", "motivo": "", "quantidade": 0}
        claude.usar("terminar", fala=json.dumps(fala, ensure_ascii=False))
        conferir("e a resposta dele vai", ate(lambda: enviadas()[2:] == ["João Teste|Até sábado."]))
        celular("input", "keyevent", "KEYCODE_WAKEUP")
        celular("wm", "dismiss-keyguard")
        time.sleep(3)
        recado("--es", "tarefa", "", "--es", "escopo", em_base64({}), "--es", "rotinas", em_base64([]))
    parecer.pop("quantidade")
    pessoa.desde = len(pessoa.diario.linhas)
    celular("cmd", "notification", "disallow_listener", f"{PIKO}/piko.celular.OuvinteServico")


def lugar(combinar, avisou):
    """Um lugar de mentira, pelo provedor de teste do Android. Longe e de volta."""

    def estar(onde):
        celular("cmd", "location", "providers", "set-test-provider-location", "fused", "--location", onde)

    for permissao in ("ACCESS_COARSE_LOCATION", "ACCESS_FINE_LOCATION", "ACCESS_BACKGROUND_LOCATION"):
        celular("pm", "grant", PIKO, f"android.permission.{permissao}")
    celular("settings", "put", "global", "location_background_throttle_proximity_alert_interval_ms", "1000")
    celular("settings", "put", "global", "location_background_throttle_interval_ms", "1000")
    celular("cmd", "location", "set-location-enabled", "true")
    celular("appops", "set", "com.android.shell", "android:mock_location", "allow")
    print("   LUGAR:", celular("cmd", "location", "providers", "add-test-provider", "fused"), flush=True)
    celular("cmd", "location", "providers", "set-test-provider-enabled", "fused", "true")
    andando = True

    def andar():
        while andando:
            estar(onde[0])
            time.sleep(2)

    onde = ["-23.5500,-46.6300"]
    passeio = threading.Thread(target=andar, daemon=True)
    passeio.start()
    respostas = combinar("sair", "Levar a chave", lugar="casa")
    conferir("o lugar não vai para a IA", respostas and "23.55" not in respostas[0] and "combinado" in respostas[0])
    time.sleep(15)
    conferir("parada em casa, nada começa", not avisou("Levar a chave", 4))
    onde[0] = "-23.6500,-46.7300"
    conferir("saiu de casa, e ele avisou", avisou("Levar a chave", 90))
    andando = False
    passeio.join()
    celular("cmd", "location", "providers", "remove-test-provider", "fused")


def botao_da_pagina(pessoa, nome):
    """Abre a tela do Piko, rola até este botão e diz onde ele está."""
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(4)  # a lista dos aplicativos chega depois, e empurra o que vem abaixo dela
    desde = len(pessoa.diario.linhas)
    recado("--es", "achar", nome)
    achou = pessoa.diario.esperar("PikoTeste", lambda t: t["tipo"] == "achou", desde, 20)
    print("   ACHOU:", nome, achou, flush=True)
    return achou["onde"]


def entregue(_):
    """O aplicativo que a pessoa instala, e não o de teste: escolhe a IA, liga, mostra o mascote e abre o microfone."""
    adb("uninstall", PIKO)
    final = next(Path(sys.argv[1]).rglob("app-release.apk"))
    print(final.name, adb("install", str(final), segundos=180), flush=True)
    sobre = celular("dumpsys", "package", PIKO)
    de_teste = "DEBUGGABLE" in sobre or "TesteReceiver" in sobre
    conferir("a parte de teste ficou de fora", "versionName" in sobre and not de_teste)
    celular("pm", "grant", PIKO, "android.permission.RECORD_AUDIO")
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(2)
    fotografar("entregue-inicio")
    toque(na_tela("Escolher"))
    time.sleep(1)
    fotografar("entregue-opcoes")
    conferir("a NVIDIA saiu das opções", not na_tela("NVIDIA"))
    toque(na_tela("Claude com o seu plano"))
    time.sleep(2)
    fotografar("entregue-plano")
    conferir("o plano do Claude mostra os passos", na_tela("1. Abra os conectores do Claude"))
    celular("input", "keyevent", "KEYCODE_BACK")
    time.sleep(1)
    toque(na_tela("Trocar"))
    time.sleep(1)
    toque(na_tela("Gemini"))
    time.sleep(1)
    toque(na_tela("Cole a chave aqui"))
    celular("input", "text", "chave-de-mentira")
    fotografar("entregue-chave")
    toque(na_tela("Guardar"))
    time.sleep(1)
    conferir("escolheu o Gemini e guardou a chave", na_tela("Usando Gemini"))
    celular("settings", "put", "secure", "enabled_accessibility_services", SERVICO)
    celular("settings", "put", "secure", "accessibility_enabled", "1")
    mascote = janelas(1)
    print("   JANELAS:", mascote, flush=True)
    conferir("o mascote apareceu", len(mascote) == 1)
    esquerda, cima, direita, baixo = mascote[0]
    time.sleep(1)
    toque(((esquerda + direita) // 2, (cima + baixo) // 2))
    conferir("o toque no mascote abre o painel", len(janelas(2)) == 2)
    fotografar("entregue-ouvindo")


# Uma parte não depende da outra: no GitHub, cada uma roda num celular, ao mesmo tempo.
PARTES = {
    "banco": [pix, pix_deslizando, pix_negado, golpe, correcao, escondido],
    "apps": [
        mensagem,
        direto,
        conector,
        falado,
        deitado,
        imagem,
        pessoa_no_meio,
        fotos,
        pagina,
        botao_de_rotina,
        rotina_inteira,
        foto,
        arquivo,
    ],
    "novidades": [preparar_celular, ensinar, agendar, lista_longa, notificacoes, atendente, atendente_pedido, atualiza],
    # os últimos no fim: eles desligam o Piko, e um troca o aplicativo de teste pelo que a pessoa instala
    "resto": [
        fechar,
        voz,
        boneco,
        pelo_nome,
        atalho,
        sair_de_cena,
        banco_pelo_icone,
        volta_sozinho,
        pix_direto,
        contagem,  # contando, a tela inicial muda a cada segundo, e o Android não diz mais onde ficam os ícones
        entregue,
    ],
}


# --- a preparação ---


def inserir(onde, *campos):
    celular("content", "insert", "--uri", onde, *[p for campo in campos for p in ("--bind", campo)])


def preparar(pasta):
    for nome in ("app-debug", "mentira-banco-debug", "mentira-mensageiro-debug"):
        print(nome, adb("install", "-r", "-g", str(next(Path(pasta).rglob(f"{nome}.apk"))), segundos=180), flush=True)
    # O “-g” libera também o que uma pessoa só libera pelo cabo.
    celular("pm", "revoke", PIKO, "android.permission.WRITE_SECURE_SETTINGS")
    celular("appops", "set", PIKO, "MANAGE_EXTERNAL_STORAGE", "allow")
    for permissao in ("CAMERA", "ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "RECORD_AUDIO"):
        celular("pm", "grant", "com.android.camera2", f"android.permission.{permissao}")
    agenda = "content://com.android.contacts/"
    for numero, (nome, telefone) in enumerate((("Maria Teste", "+5511900000001"), ("João Teste", "+5511900000002")), 1):
        inserir(f"{agenda}raw_contacts", "account_type:n:", "account_name:n:")
        for tipo, valor in (("name", nome), ("phone_v2", telefone)):
            mime = f"mimetype:s:vnd.android.cursor.item/{tipo}"
            inserir(f"{agenda}data", f"raw_contact_id:i:{numero}", mime, f"data1:s:{valor}")
    celular("settings", "put", "secure", "show_ime_with_hard_keyboard", "1")


def desligar():
    celular("settings", "delete", "secure", "enabled_accessibility_services")
    time.sleep(2)


def ligar(diario, ia="claude", fico_ligado_em=BANCO):
    """Nos cenários em que o Piko trabalha dentro do banco, a pessoa já disse que esse banco abre com ele ligado."""
    desde = len(diario.linhas)
    celular("settings", "put", "secure", "enabled_accessibility_services", SERVICO)
    celular("settings", "put", "secure", "accessibility_enabled", "1")
    ligado = diario.esperar("PikoTeste", lambda t: t["tipo"] == "ligado", desde, 40)
    if not ligado:
        print(adb("logcat", "-b", "crash", "-d")[-4000:], flush=True)
    conferir("o serviço ligou", ligado)
    recado("--es", "ia", ia, "--es", "chave", "chave-de-mentira", "--ez", "fala", "false")
    recado("--es", "endereco", f"http://10.0.2.2:{PORTA}/", "--es", "ficoLigadoEm", fico_ligado_em)
    time.sleep(1)


def religar(diario):
    """Um cenário que falhou pode deixar o Piko esperando alguém. O próximo começa do zero."""
    desligar()
    ligar(diario)


def main():
    preparar(sys.argv[1])
    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", PORTA), Servidor).serve_forever, daemon=True).start()
    diario = Diario()
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(2)
    fotografar("inicio-desligado")
    ligar(diario)
    celular("am", "start", "-W", "-n", f"{PIKO}/piko.celular.InicioActivity")
    time.sleep(2)
    fotografar("inicio-ligado")
    celular("input", "keyevent", "KEYCODE_HOME")
    pessoa = Pessoa(diario)
    versao = int(celular("getprop", "ro.build.version.sdk"))
    escolhidos = sys.argv[2:] or list(PARTES)
    for cenario in [c for parte, lista in PARTES.items() for c in lista if {parte, c.__name__} & set(escolhidos)]:
        if (cenario in (escondido, atalho, fotos) and versao < 34) or (cenario is pelo_nome and versao < 33):
            continue
        print(f"\n=== {cenario.__name__}: {cenario.__doc__.splitlines()[0]}", flush=True)
        comeco, antes = time.monotonic(), len(problemas)
        tiradas.clear()
        try:
            cenario(pessoa)
        except Exception:
            traceback.print_exc()
            conferir(f"{cenario.__name__} foi até o fim", False)
            fotografar(f"erro-{cenario.__name__}")
        print(f"  ({time.monotonic() - comeco:.0f} s)", flush=True)
        celular("input", "keyevent", "KEYCODE_HOME")
        time.sleep(1)
        if len(problemas) > antes:
            mostrar_fotos()
            religar(diario)
    quedas = adb("logcat", "-b", "crash", "-d")
    conferir("nada caiu", PIKO not in quedas)
    if PIKO in quedas:
        print(quedas[-4000:])
    if problemas:
        sys.exit("Falhou: " + "; ".join(problemas))
    print("Tudo certo")


if __name__ == "__main__":
    main()
