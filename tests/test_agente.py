"""A conversa com os modelos: o que vai no pedido, o que fazer quando dá erro e o que lembrar ao recomeçar."""

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from claude_falso import servir
from test_assistente import preparar

from piko.assistente import agente, compativel
from piko.assistente.agente import Agente
from piko.assistente.compativel import AgenteCompativel

GEMINI = "https://generativelanguage.googleapis.com/v1beta/openai"


def nada(*_):
    return None


def servir_compativel(respostas):
    """Cada resposta é (código, corpo). Devolve o endereço e os pedidos recebidos."""
    recebidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            recebidos.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            codigo, corpo = respostas[len(recebidos) - 1]
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(json.dumps(corpo).encode())

    servidor = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_port}/v1", recebidos


def mensagem(conteudo=None, *chamadas):
    corpo = {"role": "assistant", "content": conteudo}
    if chamadas:
        corpo["tool_calls"] = [
            {"id": i, "type": "function", "function": {"name": n, "arguments": json.dumps(d)}} for i, n, d in chamadas
        ]
    return 200, {"choices": [{"message": corpo}]}


def test_gemini_recebe_funcao_sem_parametros_do_jeito_que_aceita():
    _, f, _ = preparar()
    a = AgenteCompativel(GEMINI, "k", f, nada, nada, nada, "gemini")
    por_nome = {x["function"]["name"]: x["function"] for x in a.funcoes}
    assert "parameters" not in por_nome["listar_janelas"]
    assert por_nome["clicar"]["parameters"]["properties"]
    assert all(x["function"]["parameters"] for x in compativel.FERRAMENTAS)  # os outros recebem o formato completo


def test_chamada_sem_id_ganha_um():
    url, recebidos = servir_compativel([mensagem(None, ("", "listar_janelas", {})), mensagem("Pronto.")])
    _, f, _ = preparar()
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m")
    assert a.conversar("o que está aberto?") == "Pronto."
    ida, volta = recebidos[1]["messages"][-2:]
    assert ida["tool_calls"][0]["id"] and volta["tool_call_id"] == ida["tool_calls"][0]["id"]
    assert volta["name"] == "listar_janelas"


def test_quem_promete_e_para_e_cobrado_uma_vez():
    """Aconteceu com a IA de verdade: ela gravou o pedido e terminou com “vou lançar”."""
    _, f, _ = preparar()
    url, recebidos = servir_compativel(
        [
            mensagem("Vou ver as janelas abertas."),
            mensagem(None, ("1", "listar_janelas", {})),
            mensagem("Você tem uma janela aberta."),
            mensagem("Certo, vou lançar o pedido."),
            mensagem("Vou lançar o pedido."),
            mensagem("Vou te avisar quando aparecer."),
        ]
    )
    a = AgenteCompativel(url, "k", f, nada, nada, nada, "x")
    assert a.conversar("o que está aberto?") == "Você tem uma janela aberta."
    assert "já acabou" in recebidos[1]["messages"][-1]["content"]
    assert a.conversar("lança") == "Vou lançar o pedido." and len(recebidos) == 5  # uma cobrança só
    assert a.conversar("me avisa quando sair a nota") == "Vou te avisar quando aparecer." and len(recebidos) == 6


def test_limite_por_minuto_espera_e_segue():
    cheio = (429, [{"error": {"code": 429, "message": "Quota exceeded. Please retry in 0.05s."}}])
    url, recebidos = servir_compativel([cheio, (503, {"error": {"message": "x"}}), mensagem("Pronto.")])
    _, f, _ = preparar()
    avisos = []
    f.avisar = avisos.append
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m")
    a.cancelado.wait = lambda s: False
    assert a.conversar("oi") == "Pronto." and len(recebidos) == 3 and len(avisos) == 2


def test_limite_do_dia_nao_fica_esperando():
    url, recebidos = servir_compativel([(429, {"error": {"message": "Please retry in 7200s."}}), mensagem("Oi.")])
    _, f, _ = preparar()
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m")
    with pytest.raises(RuntimeError, match="limite de uso"):
        a.conversar("lança o pedido")
    assert len(recebidos) == 1
    # O pedido que falhou não estraga o próximo, e a IA sabe o que era quando ouvir “tenta de novo”.
    assert a.conversar("tenta de novo") == "Oi."
    assert len(recebidos[1]["messages"]) == 2 and "lança o pedido" in recebidos[1]["messages"][1]["content"]


def test_ajuste_recusado_nao_impede_a_conversa():
    """O primeiro pedido de verdade não pode morrer por causa de um detalhe que a API mudou."""
    import anthropic

    recusas = [
        "tools.3.custom: Schema is too complex for strict compilation",
        "thinking: adaptive thinking is not supported on this model",
        "output_config.effort: Extra inputs are not permitted",
    ]

    url, pedidos = servir(lambda n, corpo: recusas.pop(0) if recusas else [{"type": "text", "text": "Pronto."}])
    _, f, _ = preparar()
    cliente = anthropic.Anthropic(api_key="teste", base_url=url, max_retries=0)
    a = Agente(cliente, f, nada, nada, nada, "claude-sonnet-5-6")
    assert a.conversar("oi") == "Pronto." and len(pedidos) == 4
    assert any(t.get("strict") for t in pedidos[0]["tools"]) and "thinking" in pedidos[0]
    ultimo = pedidos[-1]
    assert not any(t.get("strict") for t in ultimo["tools"]) and len(ultimo["tools"]) == len(pedidos[0]["tools"])
    assert "thinking" not in ultimo and "output_config" not in ultimo and "cache_control" in ultimo
    recusas.append("messages: roles must alternate")  # isso é defeito nosso: precisa aparecer
    with pytest.raises(anthropic.BadRequestError):
        a.conversar("de novo")
    assert len(pedidos) == 5


def test_conversa_que_recomeca_sabe_o_que_foi_dito(monkeypatch):
    import anthropic

    url, pedidos = servir(lambda n, corpo: [{"type": "text", "text": f"Resposta {n}."}])
    _, f, _ = preparar()
    cliente = anthropic.Anthropic(api_key="teste", base_url=url)
    a = Agente(cliente, f, nada, nada, nada, "claude-sonnet-5-6")
    a.conversar("monta o relatório de novembro")
    a.conversar("agora em pizza")
    segundo = pedidos[1]["messages"]
    assert len(segundo) == 3 and segundo[1]["content"] == [{"type": "text", "text": "Resposta 1."}]
    assert "conversa_anterior" not in json.dumps(segundo)
    assert pedidos[1]["cache_control"] == {"type": "ephemeral"}
    a.contexto = agente.MAX_CONTEXTO + 1
    a.conversar("continua")
    terceiro = pedidos[2]["messages"]
    assert len(terceiro) == 1
    assert "relatório de novembro" in terceiro[0]["content"] and "Resposta 2." in terceiro[0]["content"]
    a.ultima -= agente.ESQUECER_DEPOIS + 1
    a.conversar("oi")
    assert "relatório" not in json.dumps(pedidos[3]["messages"], ensure_ascii=False)
