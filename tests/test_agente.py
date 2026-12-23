"""A conversa com os modelos: o que vai no pedido, o que fazer quando dá erro e o que lembrar ao recomeçar."""

import json
import sys
import threading
import time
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


def google(aceita_copia=True, guarda=True):
    """Um Google de mentira: guarda as instruções e responde. Devolve o endereço e o que recebeu em cada caminho."""
    recebidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def responder(self):
            corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
            recebidos.append((self.command, self.path, corpo))
            codigo, saida = mensagem("Pronto.")
            if "cachedContents" in self.path:
                codigo = 200 if guarda else 400
                saida = {"name": "cachedContents/abc", "usageMetadata": {"totalTokenCount": 6000}}
            elif "extra_body" in corpo and not aceita_copia:
                codigo, saida = 403, {}
            self.send_response(codigo)
            self.end_headers()
            self.wfile.write(json.dumps(saida).encode())

        do_POST = do_PATCH = responder

    servidor = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_port}", recebidos


def gemini_de_mentira(casa, gastos):
    _, f, _ = preparar()
    a = AgenteCompativel(f"{casa}/v1beta/openai", "k", f, nada, nada, nada, "m", gasto=lambda m, u: gastos.append(u))
    a.guardado = compativel.Guardado(f"{casa}/v1beta/cachedContents", "k", a.funcoes, a.gasto)
    return a


def esperar_a_copia(a):
    limite = time.monotonic() + 5
    while a.guardado.ocupados and time.monotonic() < limite:
        time.sleep(0.01)


def test_instrucoes_guardadas_nao_vao_de_novo():
    casa, recebidos = google()
    gastos = []
    a = gemini_de_mentira(casa, gastos)
    a.conversar("oi")
    esperar_a_copia(a)
    a.conversar("oi de novo")
    conversas = [corpo for _, caminho, corpo in recebidos if caminho.endswith("/chat/completions")]
    (guardou,) = [corpo for _, caminho, corpo in recebidos if caminho.endswith("/cachedContents")]
    for corpo in conversas:  # até a primeira: ela espera a cópia ficar pronta, porque sem ela custa dez vezes mais
        assert "tools" not in corpo and corpo["messages"][0]["role"] == "user"
        assert corpo["extra_body"]["google"]["cached_content"] == "cachedContents/abc"
    assert guardou["systemInstruction"]["parts"][0]["text"] == agente.INSTRUCAO
    assert len(guardou["tools"][0]["functionDeclarations"]) == len(a.funcoes)
    assert {"entrada": 6000 + 2000} in gastos  # escrever a cópia, mais meia hora guardada
    nome, _, tokens = a.guardado.copias["m"]
    a.guardado.copias["m"] = (nome, time.monotonic() + 600, tokens)  # já passou da metade: renova
    a.conversar("e agora")
    esperar_a_copia(a)
    assert [(m, c) for m, c, _ in recebidos if m == "PATCH"] == [("PATCH", "/v1beta/cachedContents/abc")]
    assert a.guardado.copias["m"][1] > time.monotonic() + 1700


def tela(janela, textos, campos=(), **resto):
    conteudo = {"titulo": "Pedido", "campos": [{"id": "c1", "nome": n, "valor": v} for n, v in campos]}
    return {"janela": janela, "conteudo_da_tela": {**conteudo, "botoes": ["Salvar", "Sair"], "textos": textos}, **resto}


def resultado(**dados):
    return {"role": "tool", "tool_call_id": "1", "name": "x", "content": json.dumps(dados, ensure_ascii=False)}


def test_tela_antiga_nao_vai_de_novo_em_cada_volta():
    menu = [f"Item {i} do menu" for i in range(40)]
    historico = [
        {"role": "user", "content": "lança o pedido"},
        resultado(**tela("j1", menu, [("Cliente", "")])),
        resultado(**tela("j2", ["Mensagem do cliente: 50 galões"])),  # outra janela: fica
        resultado(feito=True, janelas_novas=[], tela=tela("j1", menu, [("Cliente", "Ana")])),
        resultado(feito=True, conteudo_da_tela={"textos_novos": ["Salvo"], "campos_alterados": []}),
        resultado(**tela("j1", [*menu, "Salvo"], [("Cliente", "Ana")])),
    ]
    antes = json.dumps(historico)
    enxuto = compativel.enxugar(historico)
    assert json.dumps(historico) == antes  # a conversa guardada não muda
    primeira, whats, clique, novos, ultima = (json.loads(m["content"]) for m in enxuto[1:])
    for velha in (primeira, clique["tela"]):
        assert velha["leitura_antiga"] and not {"textos", "botoes", "campos"} & set(velha["conteudo_da_tela"])
    assert clique["feito"] is True and enxuto[1]["tool_call_id"] == "1"
    assert (whats, novos, ultima) == tuple(json.loads(historico[i]["content"]) for i in (2, 4, 5))
    assert len(json.dumps(enxuto)) < len(antes) * 0.6


def test_pagina_rolada_e_arquivo_lido_ficam_inteiros():
    """Ela leu a primeira parte da conversa, rolou e leu a segunda. As duas fazem falta."""
    historico = [
        resultado(**tela("j1", [f"Pedido {i}" for i in range(30)])),
        resultado(**tela("j1", [f"Pedido {i}" for i in range(30, 60)])),
        resultado(arquivo="nota.pdf", texto="conteudo_da_tela não é daqui"),
        {"role": "tool", "content": "conteudo_da_tela que não é JSON"},
        {"role": "user", "content": [{"type": "text", "text": "Imagem pedida em olhar."}]},
    ]
    enxuto = compativel.enxugar(historico)
    lido = (
        json.loads(enxuto[0]["content"])["conteudo_da_tela"]["textos"]
        + json.loads(enxuto[1]["content"])["conteudo_da_tela"]["textos"]
    )
    assert lido == [f"Pedido {i}" for i in range(60)] and enxuto[1:] == historico[1:]


def test_copia_recusada_nao_atrapalha():
    casa, recebidos = google(aceita_copia=False)
    a = gemini_de_mentira(casa, [])
    a.conversar("oi")
    esperar_a_copia(a)
    assert a.conversar("oi de novo") == "Pronto." and "tools" in recebidos[-1][2]  # mandou tudo de novo, sozinho
    a.conversar("mais uma")
    assert sum("extra_body" in corpo for *_, corpo in recebidos) == 1  # e não insiste
    casa, recebidos = google(guarda=False)  # plano grátis: não deixa guardar
    a = gemini_de_mentira(casa, [])
    for _ in range(3):
        a.conversar("oi")
        esperar_a_copia(a)
    assert sum("cachedContents" in caminho for _, caminho, _ in recebidos) == 1


def test_pergunta_sem_ponto_de_interrogacao():
    assert agente.pergunta("Quantos galões?") and agente.pergunta(
        "Preenchi tudo. Qual é o cliente? Tenho dois parecidos."
    )
    assert agente.pergunta("Deixei em 1 unidade. Por favor, confirme a quantidade para eu poder salvar.")
    assert not agente.pergunta("Pronto, lancei 50 galões. Se precisar de mais alguma coisa, me diga.")
    assert not agente.pergunta("Lancei 50 galões, e o sistema confirmou o pedido 1001.")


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


def test_nao_diz_que_fez_o_que_nao_fez():
    """Aconteceu com um modelo de verdade: “preenchi o pedido e salvei no sistema”, sem ter usado ferramenta nenhuma."""
    mao, f, _ = preparar(resposta_da_pessoa=True)
    mentira = "Preenchi o pedido do Mercado São João e salvei no sistema."
    ler, clicar = ("1", "ler_tela", {"janela": "j1"}), ("2", "clicar", {"janela": "j1", "botao": "Salvar"})
    url, recebidos = servir_compativel(
        [
            mensagem(mentira),
            mensagem(None, ("0", "listar_janelas", {}), ler, clicar),
            mensagem("Salvei o pedido."),
            mensagem(mentira),
            mensagem(mentira),
            mensagem("O pedido 1001 foi salvo com sucesso."),
            mensagem("Não salvei: falta a quantidade. Quanto é?"),
        ]
    )
    ditas = []
    a = AgenteCompativel(url, "k", f, ditas.append, nada, nada, "x")
    assert a.conversar("Lança 50 pro Mercado São João e salva") == "Salvei o pedido." and mao.cliques == ["Salvar"]
    assert "nenhuma ação sua" in recebidos[1]["messages"][-1]["content"] and ditas == ["Salvei o pedido."]
    ditas.clear()
    assert a.conversar("Lança mais um e salva") == agente.NADA_FEITO  # insistiu: quem fala a verdade é o código
    assert ditas == [agente.NADA_FEITO] and mao.cliques == ["Salvar"]
    assert a.conversar("obrigado") == "O pedido 1001 foi salvo com sucesso."  # falou do que já passou
    assert a.conversar("salva então").startswith("Não salvei") and len(recebidos) == 7


def test_quem_promete_no_fim_da_resposta_tambem_e_cobrado():
    """Medido com um modelo de verdade: “O arquivo já existe. Clico em Yes para salvar.”, e parou ali."""
    _, f, _ = preparar()
    url, recebidos = servir_compativel(
        [
            mensagem(None, ("1", "listar_janelas", {})),
            mensagem("O arquivo já existe. Perguntou se quer substituir. Clico em Yes para salvar."),
            mensagem("Substituí o arquivo?"),
            mensagem("Está tudo aberto. Clico em Exportar se você quiser."),
        ]
    )
    a = AgenteCompativel(url, "k", f, nada, nada, nada, "x")
    assert a.conversar("Exporta o relatório") == "Substituí o arquivo?"
    assert "faça agora" in recebidos[2]["messages"][-1]["content"]
    assert a.conversar("e aí?").endswith("se você quiser.") and len(recebidos) == 4  # é uma oferta


@pytest.mark.parametrize(
    ("dito", "chutou"),
    [
        ("Não achei o relatório para exportar. Pode me mostrar a tela?", True),
        ("Ainda não estou vendo um programa de relatório aberto.", True),
        ("O que você quer exportar não está aberto. Me diga o programa.", True),
        ("Não há nenhum relatório aberto.", True),
        ("Para qual cliente é o pedido?", False),
        ("São dez e meia.", False),
    ],
)
def test_reconhece_quem_diz_que_nao_achou(dito, chutou):
    _, f, _ = preparar()
    a = AgenteCompativel("http://localhost:1", "k", f, nada, nada, nada, "x")
    assert a._nem_olhou(dito) is chutou
    a.olhou = True
    assert not a._nem_olhou(dito)


def test_nao_diz_que_nao_achou_sem_ter_olhado():
    """Medido com um modelo de verdade: “Não achei o relatório”, com ele aberto na frente e nenhuma tela lida."""
    mao, f, _ = preparar()
    chute, visto = "Não achei o relatório. Pode me mostrar onde ele está?", "Não achei Exportar nessa tela."
    url, recebidos = servir_compativel(
        [
            mensagem(chute),
            mensagem(None, ("1", "ler_tela", {"janela": "j1"})),
            mensagem(visto),
            mensagem(chute),
            mensagem(chute),
            mensagem("Não achei esse cliente na lista."),
        ]
    )
    ditas = []
    a = AgenteCompativel(url, "k", f, ditas.append, nada, nada, "x")
    assert a.conversar("Exporta o relatório") == visto and ditas == [visto]
    assert "ler_tela" in recebidos[1]["messages"][-1]["content"]
    ditas.clear()
    assert a.conversar("Exporta o relatório") == chute and ditas == chute.replace(". ", ".|").split("|")
    assert len(recebidos) == 5  # insistiu: pode ser verdade
    mao.valores["Produto"] = ""
    assert a.conversar("Lança 50 pro Ana").startswith("Não achei esse cliente")  # a tela já foi junto com o pedido
    assert len(recebidos) == 6


def test_quando_falta_um_dado_e_a_ia_nao_pergunta_quem_pergunta_e_o_codigo():
    """Aconteceu com um modelo de verdade: o clique foi recusado, e ele disse “Tudo certo… Salvo agora.”"""
    mao, f, cartoes = preparar(resposta_da_pessoa=True)
    campos = [{"campo": "c1", "valor": "Bar do Porto"}, {"campo": "c2", "valor": "1"}]
    preencher = ("1", "preencher", {"janela": "j1", "campos": campos})
    clicar = ("2", "clicar", {"janela": "j1", "botao": "Salvar"})
    mentira = "Tudo certo, vou lançar 1 unidade para o Bar do Porto. Salvo agora."
    url, recebidos = servir_compativel(
        [
            mensagem(None, ("0", "ler_tela", {"janela": "j1"})),
            mensagem(None, preencher, clicar),
            mensagem(mentira),
            mensagem(None, ("3", "preencher", {"janela": "j1", "campos": [{"campo": "c2", "valor": "5"}]}), clicar),
            mensagem("Salvei 5 para o Bar do Porto."),
        ]
    )
    ditas = []
    a = AgenteCompativel(url, "k", f, ditas.append, nada, nada, "x")
    dito = a.conversar("Lança água pro Bar do Porto e salva")
    assert dito == "Ainda não gravei. Qual é o valor de Quantidade?" and ditas == [dito]
    assert not mao.cliques and not cartoes and len(recebidos) == 3
    assert a.conversar("cinco") == "Salvei 5 para o Bar do Porto." and mao.cliques == ["Salvar"]
    pedido = recebidos[3]["messages"][-1]["content"]  # a IA fica sabendo o que foi perguntado no lugar dela
    assert "cinco" in pedido and "A pessoa ouviu isto: “Ainda não gravei." in pedido
    assert "não foi dita" not in json.dumps(recebidos[4]["messages"][-1], ensure_ascii=False)


@pytest.mark.parametrize(
    ("dito", "inventou"),
    [
        ("Pronto, o pedido de 1 água de 20 litros para o Bar do Porto está salvo.", True),
        ("Tudo certo, vou lançar 1 unidade. Salvo agora.", True),
        ("Título 9981 baixado.", True),
        ("Os pedidos foram gravados. Quer mais alguma coisa?", True),
        ("O pedido não foi salvo, porque falta a quantidade.", False),
        ("O pedido ainda não está salvo.", False),
        ("Quer que eu deixe o pedido salvo?", False),
        ("Falta a quantidade para o pedido ficar completo.", False),
    ],
)
def test_reconhece_quem_diz_que_gravou(dito, inventou):
    _, f, _ = preparar()
    a = AgenteCompativel("http://localhost:1", "k", f, nada, nada, nada, "x")
    f.novo_pedido("lança o pedido e salva")
    f.agiu = {"preencher"}
    assert a._inventou(dito) is inventou


def test_deixar_pronto_nao_e_enviar():
    _, f, _ = preparar()
    a = AgenteCompativel("http://localhost:1", "k", f, nada, nada, nada, "x")
    f.novo_pedido("manda um e-mail pra Ana dizendo oi")
    f.agiu = {"escrever_email"}
    assert a._inventou("Enviei o e-mail para a Ana.") and not a._inventou("Escrevi o e-mail. Quer que eu envie?")
    f.agiu = {"escrever_email", "clicar"}
    assert not a._inventou("Enviei o e-mail para a Ana.")
    f.novo_pedido("você enviou o e-mail da Ana?")
    f.agiu = set()
    assert not a._inventou("Enviei sim, agora há pouco.")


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


def test_clique_recusado_leva_a_imagem_nova_nos_dois_caminhos():
    """A tela mudou antes do clique: a IA recebe a imagem de agora, e não gasta outra volta pedindo para olhar."""
    import anthropic

    clique = {"janela": "j1", "x": 1, "y": 1, "descricao": "x", "tipo": "simples"}

    def ferramentas():
        _, f, _ = preparar()
        voltas = []
        f.nova_volta = lambda: voltas.append(1)

        def usar(nome, dados):
            f.imagem = "aW1hZ2Vt"
            return json.dumps({"erro": "não cliquei: a tela mudou"}), True

        f.usar = usar
        return f, voltas

    f, voltas = ferramentas()
    url, recebidos = servir_compativel([mensagem(None, ("a", "clicar_em", clique)), mensagem("A tela mudou.")])
    AgenteCompativel(url, "", f, nada, nada, nada, "m").conversar("oi")
    assert "aW1hZ2Vt" in json.dumps(recebidos[1]["messages"][-1]) and voltas == [1]

    f, voltas = ferramentas()
    respostas = [
        [{"type": "tool_use", "id": "a", "name": "clicar_em", "input": clique}],
        [{"type": "text", "text": "A tela mudou."}],
    ]
    url, pedidos = servir(lambda n, corpo: respostas[n - 1])
    cliente = anthropic.Anthropic(api_key="teste", base_url=url, max_retries=0)
    Agente(cliente, f, nada, nada, nada, "claude-sonnet-5-6").conversar("oi")
    (resultado,) = pedidos[1]["messages"][-1]["content"]
    # A API do Claude recusa imagem num resultado marcado como erro. O texto já conta que não clicou.
    assert [c["type"] for c in resultado["content"]] == ["text", "image"] and not resultado["is_error"]
    assert voltas == [1]


def test_limite_de_gasto_vale_antes_de_cada_resposta_da_ia():
    """Num pedido comprido, o limite pode chegar no meio."""
    ler = mensagem(None, ("x1", "ler_tela", {"janela": "j1", "procurar": ""}))
    url, recebidos = servir_compativel([ler, mensagem("oi")])
    _, f, _ = preparar()
    pode = [True, False, False]
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m", pode_gastar=lambda: pode.pop(0))
    assert a.conversar("abre o Excel") == agente.NO_LIMITE and len(recebidos) == 1
    assert a.conversar("abre o Excel") == agente.NO_LIMITE and len(recebidos) == 1


def test_gemini_mais_capaz_comeca_pelos_outros(monkeypatch):
    _, f, _ = preparar()
    a = AgenteCompativel(GEMINI, "k", f, nada, nada, nada, compativel.CAPAZ)
    assert a.automatico and a.modelo == "gemini-3.6-flash"
    a._escolher("compara as vendas dos dois meses")
    assert a.modelo == "gemini-3.8-flash" and a.fila[-1][0] == "gemini-3.5-flash-lite"


def test_resposta_a_uma_pergunta_continua_a_conversa():
    """“Quantos galões?” “Cinquenta.”: recomeçar perderia o que ele já tinha lido para poder perguntar."""
    grande = (
        200,
        {"choices": [{"message": {"role": "assistant", "content": None}}], "usage": {"total_tokens": 30_000}},
    )
    perguntou, pronto = json.loads(json.dumps(grande)), json.loads(json.dumps(grande))
    perguntou[1]["choices"][0]["message"]["content"] = "Quantos galões?"
    pronto[1]["choices"][0]["message"]["content"] = "Pronto."
    url, recebidos = servir_compativel([perguntou, pronto, pronto])
    _, f, _ = preparar()
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m")
    a.max_contexto = compativel.MAX_CONTEXTO
    for pedido in ("manda água pro Bar do Porto", "cinquenta", "e que dia é hoje"):
        a.conversar(pedido)
    assert [len(r["messages"]) for r in recebidos] == [2, 4, 2]
