"""A ponte com um celular e um Claude de mentira. Roda com: python3 -m unittest celular/ponte/teste_ponte.py"""

import http.client
import json
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ponte

SEGREDO = "segredo-de-teste-que-so-o-celular-tem-0001"
CHAVE = ponte.chave_do_claude(SEGREDO)
ACEITA = {"accept": "application/json, text/event-stream"}


class TestePonte(unittest.TestCase):
    def setUp(self):
        self.tempos = ponte.BUSCA, ponte.RESPOSTA, ponte.SINAL
        ponte.BUSCA, ponte.RESPOSTA, ponte.SINAL = 1.0, 3.0, 0.3
        ponte.Ponte.canais.clear()
        self.servidor = ponte.Servidor(("127.0.0.1", 0), ponte.Ponte)
        threading.Thread(target=self.servidor.serve_forever, args=(0.05,), daemon=True).start()

    def tearDown(self):
        ponte.BUSCA, ponte.RESPOSTA, ponte.SINAL = self.tempos
        self.servidor.shutdown()
        self.servidor.server_close()

    def linha(self, **outros):
        linha = http.client.HTTPConnection("127.0.0.1", self.servidor.server_port, **outros)
        self.addCleanup(linha.close)
        return linha

    def post(self, caminho, dados, senha="", cabecalho="authorization", **outros):
        linha = self.linha(timeout=10)
        cabecalhos = {cabecalho: f"Bearer {senha}" if cabecalho == "authorization" else senha} if senha else {}
        linha.request("POST", caminho, dados if isinstance(dados, bytes) else json.dumps(dados), cabecalhos | outros)
        volta = linha.getresponse()
        return volta.status, volta.read().decode()

    def celular(self, segredo=SEGREDO, espera=0.0, **dados):
        return json.loads(self.post("/celular", {"espera": espera, **dados}, segredo)[1])["pedidos"]

    def claude(self, metodo="tools/list", chave=CHAVE, cabecalho="authorization"):
        texto = self.post("/mcp", {"jsonrpc": "2.0", "id": 1, "method": metodo}, chave, cabecalho, **ACEITA)[1]
        return json.loads(texto.split("data: ")[1]), texto

    def pedindo(self, *args, **outros):
        """O Claude pedindo em outra linha. Devolve a lista em que a resposta dele vai aparecer."""
        veio = []
        threading.Thread(target=lambda: veio.append(self.claude(*args, **outros)), daemon=True).start()
        return veio

    def esperar(self, lista):
        ate = time.monotonic() + 6
        while not lista and time.monotonic() < ate:
            time.sleep(0.02)
        return lista[0]

    def test_leva_o_pedido_e_traz_a_resposta(self):
        for cabecalho in ("authorization", "x-api-key", "x-auth-token"):
            self.celular()
            veio = self.pedindo(cabecalho=cabecalho)
            pedido = self.celular(espera=5)[0]
            self.assertEqual("tools/list", pedido["corpo"]["method"])
            self.celular(respostas=[{"numero": pedido["numero"], "corpo": {"id": 1, "result": {"tools": []}}}])
            self.assertEqual({"id": 1, "result": {"tools": []}}, self.esperar(veio)[0])
            self.assertEqual([], self.celular(), "o pedido respondido some")

    def test_o_celular_ja_estava_perguntando(self):
        veio = []
        threading.Thread(target=lambda: veio.extend(self.celular(espera=5)), daemon=True).start()
        time.sleep(0.2)
        self.pedindo("tools/call")
        self.assertEqual("tools/call", self.esperar(veio)["corpo"]["method"])

    def test_pedido_perdido_no_ar_vai_de_novo_e_o_que_ele_ja_tem_nao(self):
        self.celular()
        veio = self.pedindo()
        numero = self.celular(espera=5)[0]["numero"]
        self.assertEqual(numero, self.celular(espera=1)[0]["numero"])
        self.assertEqual([], self.celular(tenho=[numero]))
        self.celular(respostas=[{"numero": numero, "corpo": {"id": 1, "result": 7}}])
        self.assertEqual(7, self.esperar(veio)[0]["result"])

    def test_celular_ausente_nao_faz_nada_depois(self):
        self.celular()
        resposta, texto = self.claude("tools/call")
        self.assertEqual(ponte.FORA, resposta["error"]["message"])
        self.assertIn(": espera", texto)
        self.assertEqual(
            [], self.celular(espera=0.2), "a pessoa ligou o celular mais tarde, e o pedido velho não pode rodar"
        )

    def test_celular_que_nunca_veio(self):
        self.assertIn("error", self.claude()[0])

    def test_celular_que_nao_termina(self):
        self.celular()
        veio = self.pedindo()
        numero = self.celular(espera=5)[0]["numero"]
        self.celular(tenho=[numero])
        self.assertIn("error", self.esperar(veio)[0])
        self.celular(respostas=[{"numero": numero, "corpo": {"id": 1}}])  # chegou tarde: ninguém mais espera

    def test_claude_que_desligou_leva_o_pedido_junto(self):
        self.celular()
        linha = self.linha()
        linha.request("POST", "/mcp", json.dumps({"id": 1, "method": "tools/call"}), {"x-api-key": CHAVE} | ACEITA)
        linha.getresponse().read(9)
        linha.close()
        time.sleep(0.8)
        self.assertEqual([], self.celular())

    def test_cada_celular_so_ve_o_que_e_dele(self):
        outro = "x" * 40
        self.celular()
        self.celular(outro)
        self.pedindo()
        self.assertEqual([], self.celular(outro, espera=0.3))
        self.assertEqual(1, len(self.celular(espera=1)))

    def test_a_chave_do_claude_nao_serve_de_celular(self):
        self.celular()
        self.pedindo()
        self.assertEqual([], self.celular(CHAVE, espera=0.3))

    def test_recusas(self):
        self.assertEqual(401, self.post("/mcp", {"id": 1, "method": "ping"})[0])
        self.assertEqual(401, self.post("/celular", {}, "curta")[0])
        self.assertEqual(400, self.post("/mcp", b"isto nao e json", CHAVE)[0])
        self.assertEqual(400, self.post("/celular", {"respostas": [{"numero": 1}]}, SEGREDO)[0])
        self.assertEqual(404, self.post("/outra", {}, CHAVE)[0])
        self.assertEqual(202, self.post("/mcp", {"method": "notifications/initialized"}, CHAVE)[0])
        for metodo, caminho, codigo in (
            ("GET", "/", 200),
            ("GET", "/mcp", 405),
            ("DELETE", "/mcp", 405),
            ("GET", "/x", 404),
        ):
            linha = self.linha()
            linha.request(metodo, caminho)
            self.assertEqual(codigo, linha.getresponse().status, f"{metodo} {caminho}")

    def test_sem_fluxo_e_em_pedacos(self):
        self.celular()
        veio = []

        def pedir():
            linha = self.linha()
            linha.request(
                "POST", "/mcp", iter([b'{"id": 1, ', b'"method": "ping"}']), {"x-api-key": CHAVE}, encode_chunked=True
            )
            volta = linha.getresponse()
            veio.append((volta.getheader("content-type"), json.loads(volta.read())))

        threading.Thread(target=pedir, daemon=True).start()
        numero = self.celular(espera=5)[0]["numero"]
        self.celular(respostas=[{"numero": numero, "corpo": {"id": 1, "result": {}}}])
        self.assertEqual(("application/json", {"id": 1, "result": {}}), self.esperar(veio))

    def test_limites(self):
        self.celular()
        for _ in range(ponte.MAX_PEDIDOS):
            self.pedindo()
        time.sleep(0.4)
        self.assertEqual(ponte.MAX_PEDIDOS, len(self.celular()))
        self.assertIn("error", self.claude()[0])
        for n in range(ponte.MAX_CANAIS + 5):
            ponte.Ponte.canais[str(n)] = ponte.Canal()
        self.celular("y" * 40)
        self.assertLessEqual(len(ponte.Ponte.canais), ponte.MAX_CANAIS + 6)


if __name__ == "__main__":
    unittest.main()
