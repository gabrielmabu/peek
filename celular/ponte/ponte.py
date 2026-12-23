"""A ponte entre o Claude e o celular.

O Claude só fala com endereços da internet, e um celular não tem um. A ponte fica no meio: o celular pergunta se há algo
para ele, ela entrega o que o Claude pediu e leva a resposta de volta. Não entende, não guarda e não registra o que
passa.

    python3 ponte.py        atende na porta da variável PORT, ou na 8080

O celular prova quem é com um segredo que nunca sai dele para mais ninguém. O Claude usa uma chave calculada a partir
desse segredo: serve para pedir, e não para se passar pelo celular.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BUSCA = 25  # segundos para o celular vir buscar um pedido
RESPOSTA = 230  # e para responder. O Claude desiste em 240
SINAL = 10  # de quanto em quanto tempo o Claude recebe um sinal de que a espera continua
PERGUNTA = 55  # quanto uma pergunta do celular pode ficar aberta
MAIOR = 4 * 1024 * 1024
MAX_CANAIS = 500
MAX_PEDIDOS = 16
MAX_LINHAS = 400
FORA = "O celular não respondeu. Ele pode estar com a tela apagada, sem internet ou com o Piko desligado."


def chave_do_claude(segredo: str) -> str:
    return hashlib.sha256(f"claude:{segredo}".encode()).hexdigest()


class Canal:
    """Os pedidos para um celular. Só existem na memória, e somem quando são respondidos."""

    def __init__(self) -> None:
        self.mudou = threading.Condition()
        self.pedidos: dict[str, dict] = {}
        self.visto = time.monotonic()

    def entrar(self, corpo: dict) -> str:
        with self.mudou:
            if len(self.pedidos) >= MAX_PEDIDOS:
                return ""
            numero = secrets.token_hex(8)
            self.pedidos[numero] = {"corpo": corpo, "resposta": None, "recebido": False, "chegou": time.monotonic()}
            self.mudou.notify_all()
            return numero

    def esperar(self, numero: str, segundos: float) -> dict | None:
        with self.mudou:
            pedido = self.pedidos[numero]
            self.mudou.wait_for(lambda: pedido["resposta"], segundos)
            return pedido["resposta"]

    def perdido(self, numero: str) -> bool:
        pedido = self.pedidos[numero]
        return time.monotonic() - pedido["chegou"] > (RESPOSTA if pedido["recebido"] else BUSCA)

    def sair(self, numero: str) -> None:
        """Quem pediu foi embora ou já tem a resposta. O celular não pode fazer isto depois, fora de hora."""
        with self.mudou:
            self.pedidos.pop(numero, None)

    def perguntar(self, respostas: list[dict], tenho: list[str], segundos: float) -> list[dict]:
        """O celular traz o que ficou pronto e diz o que já tem. Leva o que falta: o que se perder no ar vai de novo."""

        def novos() -> list[dict]:
            return [
                {"numero": n, "corpo": p["corpo"]}
                for n, p in self.pedidos.items()
                if n not in tenho and not p["resposta"]
            ]

        with self.mudou:
            self.visto = time.monotonic()
            for pronta in respostas:
                if pedido := self.pedidos.get(pronta["numero"]):
                    pedido["resposta"] = pronta["corpo"]
            for numero in tenho:
                if pedido := self.pedidos.get(numero):
                    pedido["recebido"] = True
            self.mudou.notify_all()
            if segundos > 0:
                self.mudou.wait_for(novos, segundos)
            self.visto = time.monotonic()
            return novos()


class Ponte(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ponte"
    sys_version = ""
    timeout = 75  # linha parada

    canais: dict[str, Canal] = {}
    trava = threading.Lock()

    def log_message(self, *_) -> None:
        pass

    # --- quem chega ---

    def do_GET(self) -> None:
        if self.path == "/":
            self.devolver(200, {"ponte": "Piko"})
        else:
            self.devolver(405 if self.path == "/mcp" else 404)

    do_DELETE = do_GET

    def do_POST(self) -> None:
        try:
            dados = json.loads(self.corpo())
        except (ValueError, UnicodeDecodeError):
            self.close_connection = True
            return self.devolver(400)
        senha = self.senha()
        if len(senha) < 32 or not isinstance(dados, dict):
            return self.devolver(400 if len(senha) >= 32 else 401)
        if self.path == "/mcp":
            self.do_claude(senha, dados)
        elif self.path == "/celular":
            self.do_celular(senha, dados)
        else:
            self.devolver(404)

    def corpo(self) -> bytes:
        if "chunked" not in self.headers.get("transfer-encoding", ""):
            tamanho = int(self.headers.get("content-length", 0))
            if tamanho > MAIOR:
                raise ValueError("grande demais")
            return self.rfile.read(tamanho)
        partes = b""
        while tamanho := int(self.rfile.readline().split(b";")[0], 16):
            if len(partes) + tamanho > MAIOR:
                raise ValueError("grande demais")
            partes += self.rfile.read(tamanho)
            self.rfile.readline()
        self.rfile.readline()
        return partes

    def senha(self) -> str:
        for cabecalho in ("authorization", "x-api-key", "x-auth-token"):
            if valor := self.headers.get(cabecalho, "").strip():
                return valor.removeprefix("Bearer ").strip()
        return ""

    # --- o Claude pede ---

    def do_claude(self, chave: str, mensagem: dict) -> None:
        if "id" not in mensagem or "method" not in mensagem:
            return self.devolver(202)  # aviso: não espera resposta
        fluxo = "text/event-stream" in self.headers.get("accept", "")
        if fluxo:  # o Claude desiste de quem não começa a responder logo, então a resposta começa já
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.send_header("cache-control", "no-cache, no-transform")
            self.send_header("x-accel-buffering", "no")
            self.send_header("connection", "close")
            self.end_headers()
            self.sinal()
        resposta = self.buscar(chave, mensagem, self.sinal if fluxo else lambda: None)
        if resposta is None:
            resposta = {"jsonrpc": "2.0", "id": mensagem["id"], "error": {"code": -32000, "message": FORA}}
        if not fluxo:
            return self.devolver(200, resposta)
        self.wfile.write(f"event: message\ndata: {json.dumps(resposta)}\n\n".encode())
        self.wfile.flush()

    def sinal(self) -> None:
        self.wfile.write(b": espera\n\n")
        self.wfile.flush()

    def buscar(self, chave: str, mensagem: dict, sinal) -> dict | None:
        qual, ate = hashlib.sha256(chave.encode()).hexdigest(), time.monotonic() + BUSCA
        while not (canal := self.canais.get(qual)):  # a ponte acabou de acordar, e o celular ainda não voltou
            if time.monotonic() > ate:
                return None
            time.sleep(0.3)
        numero = canal.entrar(mensagem)
        if not numero:
            return None
        try:
            while not (resposta := canal.esperar(numero, SINAL)):
                if canal.perdido(numero):
                    return None
                sinal()
            return resposta
        finally:
            canal.sair(numero)

    # --- o celular pergunta ---

    def do_celular(self, segredo: str, dados: dict) -> None:
        try:
            respostas = [{"numero": str(r["numero"]), "corpo": dict(r["corpo"])} for r in dados.get("respostas", [])]
            tenho = [str(n) for n in dados.get("tenho", [])]
            segundos = min(float(dados.get("espera", 0)), PERGUNTA)
        except (KeyError, TypeError, ValueError):
            return self.devolver(400)
        qual = hashlib.sha256(chave_do_claude(segredo).encode()).hexdigest()
        with self.trava:
            canal = self.canais.setdefault(qual, Canal())
            if len(self.canais) > MAX_CANAIS:
                del self.canais[min(self.canais, key=lambda c: self.canais[c].visto)]
        self.devolver(200, {"pedidos": canal.perguntar(respostas, tenho, segundos)})

    # --- a resposta ---

    def devolver(self, codigo: int, dados: dict | None = None) -> None:
        corpo = b"" if dados is None else json.dumps(dados).encode()
        self.send_response(codigo)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def verify_request(self, *_) -> bool:
        return threading.active_count() < MAX_LINHAS

    def handle_error(self, *_) -> None:
        pass  # alguém desligou no meio


if __name__ == "__main__":
    Servidor(("", int(os.environ.get("PORT", 8080))), Ponte).serve_forever()
