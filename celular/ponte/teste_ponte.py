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

    def perguntar(self, segredo=SEGREDO, espera=0.0, **dados):
        return json.loads(self.post("/celular", {"espera": espera, **dados}, segredo)[1])

    def celular(self, segredo=SEGREDO, espera=0.0, **dados):
        return self.perguntar(segredo, espera, claude=True, **dados)["pedidos"]

    def claude(self, chave=CHAVE, cabecalho="authorization"):
        pedido = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "ver_tela", "arguments": {}}}
        texto = self.post("/mcp", pedido, chave, cabecalho, **ACEITA)[1]
        return json.loads(texto.split("data: ")[1]), texto

    def sozinha(self, metodo, **parametros):
        """O que a ponte responde sem o celular."""
        pedido = {"jsonrpc": "2.0", "id": "a", "method": metodo, "params": parametros}
        codigo, texto = self.post("/mcp", pedido, CHAVE, **ACEITA)
        volta = json.loads(texto)
        self.assertEqual((200, "a"), (codigo, volta["id"]))
        return volta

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

    def test_apresenta_o_piko_sem_o_celular(self):
        veio = self.sozinha("initialize", protocolVersion="2025-06-18")["result"]
        self.assertEqual("2025-06-18", veio["protocolVersion"])
        self.assertEqual({"tools": {}}, veio["capabilities"])
        self.assertIn("celular Android", veio["instructions"])
        self.assertEqual(
            "2025-11-25", self.sozinha("initialize", protocolVersion="1999-01-01")["result"]["protocolVersion"]
        )
        self.assertEqual({}, self.sozinha("ping")["result"])
        self.assertEqual(-32601, self.sozinha("server/discover")["error"]["code"])
        ferramentas = {f["name"]: f for f in self.sozinha("tools/list")["result"]["tools"]}
        self.assertLessEqual({"ver_tela", "tocar", "whatsapp", "perguntar", "terminar"}, set(ferramentas))
        self.assertEqual("object", ferramentas["tocar"]["inputSchema"]["type"])

    def test_o_celular_fica_sabendo_que_o_claude_veio(self):
        self.assertFalse(self.perguntar()["claude"])
        veio = []
        threading.Thread(target=lambda: veio.append(self.perguntar(espera=5)), daemon=True).start()
        time.sleep(0.2)
        self.sozinha("initialize")
        self.assertEqual({"pedidos": [], "sumiram": [], "claude": True}, self.esperar(veio))
        antes = time.monotonic()
        self.perguntar(espera=0.4, claude=True)
        self.assertGreater(time.monotonic() - antes, 0.3, "quem já sabe espera por um pedido")

    def test_leva_o_pedido_e_traz_a_resposta(self):
        for cabecalho in ("authorization", "x-api-key", "x-auth-token"):
            self.celular()
            veio = self.pedindo(cabecalho=cabecalho)
            pedido = self.celular(espera=5)[0]
            self.assertEqual("ver_tela", pedido["corpo"]["params"]["name"])
            self.assertTrue(0 < pedido["segundos"] <= ponte.RESPOSTA)
            pronta = {"numero": pedido["numero"], "corpo": {"id": 1, "result": {"content": []}}}
            volta = self.perguntar(respostas=[pronta], tenho=[pedido["numero"]])
            self.assertEqual(([], []), (volta["pedidos"], volta["sumiram"]))
            self.assertEqual({"id": 1, "result": {"content": []}}, self.esperar(veio)[0])
            volta = self.perguntar(tenho=[pedido["numero"]])
            self.assertEqual(([], []), (volta["pedidos"], volta["sumiram"]), "o que foi entregue não se perdeu")

    def test_o_celular_ja_estava_perguntando(self):
        veio = []
        threading.Thread(target=lambda: veio.extend(self.celular(espera=5)), daemon=True).start()
        time.sleep(0.2)
        self.pedindo()
        self.assertEqual("ver_tela", self.esperar(veio)["corpo"]["params"]["name"])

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
        resposta, texto = self.claude()
        self.assertTrue(resposta["result"]["isError"])
        self.assertEqual(ponte.FORA, resposta["result"]["content"][0]["text"])
        self.assertIn(": espera", texto)
        self.assertEqual(
            [], self.celular(espera=0.2), "a pessoa ligou o celular mais tarde, e o pedido velho não pode rodar"
        )

    def test_celular_que_nunca_veio(self):
        self.assertTrue(self.claude()[0]["result"]["isError"])

    def test_celular_que_nao_termina(self):
        self.celular()
        veio = self.pedindo()
        numero = self.celular(espera=5)[0]["numero"]
        self.celular(tenho=[numero])
        falha = self.esperar(veio)[0]["result"]
        self.assertTrue(falha["isError"])
        self.assertEqual(ponte.PERDIDA, falha["content"][0]["text"], "ele pegou o pedido, então pode ter feito")
        tarde = self.perguntar(respostas=[{"numero": numero, "corpo": {"id": 1}}], tenho=[numero])
        self.assertEqual([numero], tarde["sumiram"], "chegou tarde, e o celular fica sabendo que ninguém recebeu")

    def test_claude_que_desligou_leva_o_pedido_junto(self):
        self.celular()
        linha = self.linha()
        linha.request("POST", "/mcp", json.dumps({"id": 1, "method": "tools/call"}), {"x-api-key": CHAVE} | ACEITA)
        linha.getresponse().read(9)
        numero = self.celular(espera=1)[0]["numero"]
        veio = []
        threading.Thread(
            target=lambda: veio.append(self.perguntar(espera=5, tenho=[numero], claude=True)), daemon=True
        ).start()
        time.sleep(0.2)
        linha.close()
        antes = time.monotonic()
        self.assertEqual([numero], self.esperar(veio)["sumiram"])
        self.assertLess(time.monotonic() - antes, 2, "o celular sabe logo, e não quando a espera dele acaba")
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
        self.assertEqual([], self.celular(CHAVE + "0" * 32, espera=0.1))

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
                "POST",
                "/mcp",
                iter([b'{"id": 1, ', b'"method": "tools/call"}']),
                {"x-api-key": CHAVE},
                encode_chunked=True,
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
        self.assertTrue(self.claude()[0]["result"]["isError"])
        for n in range(ponte.MAX_CANAIS + 5):
            ponte.Ponte.canais[str(n)] = ponte.Canal()
        self.celular("y" * 40)
        self.assertLessEqual(len(ponte.Ponte.canais), ponte.MAX_CANAIS + 6)


if __name__ == "__main__":
    unittest.main()
