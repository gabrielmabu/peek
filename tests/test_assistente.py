import io
import json
import threading
import time
import urllib.error

import pytest
from arvores import arvore, campo, no, texto

from piko.assistente import compativel
from piko.assistente.agente import separar_frases
from piko.assistente.atencao import Atencao, resposta, tirar_nome
from piko.assistente.ferramentas import ESQUEMAS, Ferramentas
from piko.assistente.rapido import interpretar, programa_pedido

GOOGLE, NVIDIA = "https://generativelanguage.googleapis.com/v1beta/openai", compativel.NVIDIA[1]


class MaoFalsa:
    """Programa de mentira: guarda valores e registra cliques."""

    def __init__(self, titulo="Pedido"):
        self.valores = {"Cliente": "", "Quantidade": ""}
        self.titulo, self.cliques, self.escritas, self.avisos = titulo, [], [], []

    def janelas(self):
        return [{"id": "w-1", "title": self.titulo, "pid": 1, "app_name": "erp.exe", "is_focused": True}]

    def arvore(self, janela, prazo_ms=0):
        campos = [campo(n, 100, 10 + 40 * i, f"@s:{n}", v) for i, (n, v) in enumerate(self.valores.items())]
        botoes = [no("button", n, 10, 200, ref_id=f"@s:{n}") for n in ("Salvar", "Novo", "Faturar")]
        avisos = [texto(t, 10, 300) for t in self.avisos]
        return arvore(*campos, *botoes, *avisos, titulo=self.titulo)

    def escrever(self, ref, valor):
        self.escritas.append(ref)
        self.valores[ref[3:]] = valor

    def clicar(self, ref):
        self.cliques.append(ref[3:])


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))


def preparar(resposta_da_pessoa=False):
    pedidos = []

    def autorizar(titulo, detalhes, sempre=""):
        pedidos.append((titulo, detalhes))
        return resposta_da_pessoa

    mao = MaoFalsa()
    f = Ferramentas(mao, autorizar)
    f.usar("listar_janelas", {})
    f.usar("ler_tela", {"janela": "j1"})
    return mao, f, pedidos


def test_preenche_confere_e_nao_salva():
    mao, f, pedidos = preparar()
    saida, erro = f.usar("preencher", {"janela": "j1", "campos": [{"campo": "c2", "valor": "50"}]})
    assert not erro and json.loads(saida)["campos"][0]["conferido"]
    assert mao.valores["Quantidade"] == "50"
    assert mao.cliques == [] and pedidos == []


def test_aceita_o_nome_do_campo_se_so_houver_um(monkeypatch):
    """Um modelo mais simples disse “Quantidade” em vez de “c2”, e ele recusou tudo: “não existe ou está travado”."""
    mao, f, _ = preparar()
    saida, erro = f.usar("preencher", {"janela": "j1", "campos": [{"campo": "quantidade", "valor": "50"}]})
    assert not erro and mao.valores["Quantidade"] == "50", saida
    dois = arvore(campo("Quantidade", 100, 10, "@s:a"), campo("Quantidade", 100, 50, "@s:b"), titulo="Pedido")
    monkeypatch.setattr(mao, "arvore", lambda *a, **k: dois)
    f.usar("ler_tela", {"janela": "j1"})
    saida, erro = f.usar("preencher", {"janela": "j1", "campos": [{"campo": "Quantidade", "valor": "70"}]})
    assert erro and "não existe ou está travado" in saida and mao.valores["Quantidade"] == "50"  # qual dos dois?


def test_tecla_nao_e_botao(monkeypatch):
    """“No F10 grava”: a IA procurou um botão F10, não achou e clicou em Novo."""
    mao, f, _ = preparar(True)
    for tecla in ("F10", "Enter", "Ctrl+S"):
        saida, erro = f.usar("clicar", {"janela": "j1", "botao": tecla})
        assert erro and "é uma tecla" in saida and "apertar_teclas" in saida, tecla
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Imprimir"})
    assert erro and "tecla" not in saida
    com_f5 = arvore(campo("Cliente", 100, 10, "@s:c"), no("button", "F5", 10, 200, ref_id="@s:F5"), titulo="Pedido")
    monkeypatch.setattr(mao, "arvore", lambda *a, **k: com_f5)
    assert not f.usar("clicar", {"janela": "j1", "botao": "F5"})[1] and mao.cliques == ["F5"]  # há um botão assim


def test_espera_a_pagina_que_o_navegador_ainda_esta_montando(monkeypatch):
    """Na primeira leitura do Chrome a página veio vazia, e a IA respondeu que não conseguia ler o relatório."""
    from piko.assistente import ferramentas

    esperas, quando = [], [2]

    def pagina(*_, **__):
        dentro = [] if len(esperas) < quando[0] else [no("button", "Exportar", 10, 200, ref_id="@s:e")]
        corpo = no("document", "Relatório", 0, 90, 1000, 610, children=dentro, value="https://sistema.exemplo/rel")
        corpo["native_id"] = {"kind": "automation_id", "value": "RootWebArea"}
        return arvore(no("toolbar", "", 0, 30, 1000, 40, children=[]), corpo, titulo="Relatório - Google Chrome")

    mao, f, _ = preparar()
    monkeypatch.setattr(mao, "arvore", pagina)
    monkeypatch.setattr(ferramentas.time, "sleep", esperas.append)
    saida, erro = f.usar("ler_tela", {"janela": "j1"})
    assert not erro and "Exportar" in saida and len(esperas) == 2
    quando[0], agora = 1000, [0.0]  # uma página vazia de verdade não prende ninguém
    monkeypatch.setattr(ferramentas.time, "monotonic", lambda: agora[0])
    monkeypatch.setattr(ferramentas.time, "sleep", lambda s: agora.__setitem__(0, agora[0] + s))
    assert not f.usar("ler_tela", {"janela": "j1"})[1] and 0 < agora[0] <= 4
    antes = agora[0]
    assert not f.usar("ler_tela", {"janela": "j1"})[1] and agora[0] == antes  # como um PDF: já sabe que é assim


def test_um_valor_ruim_impede_todos():
    mao, f, _ = preparar()
    campos = [{"campo": "c1", "valor": "Mercado X"}, {"campo": "c2", "valor": "cinquenta"}]
    saida, erro = f.usar("preencher", {"janela": "j1", "campos": campos})
    assert erro and "não escrevi nada" in saida
    assert mao.escritas == []


@pytest.mark.parametrize("botao", ["Salvar", "Faturar"])
def test_botao_que_grava_so_com_autorizacao(botao):
    mao, f, pedidos = preparar(resposta_da_pessoa=False)
    mao.valores["Cliente"] = "Mercado X"
    _, erro = f.usar("clicar", {"janela": "j1", "botao": botao})
    assert erro and mao.cliques == []
    # O cartão mostra o que está na tela.
    assert pedidos[0][1] == [("Cliente", "Mercado X")]
    mao, f, _ = preparar(resposta_da_pessoa=True)
    f.usar("clicar", {"janela": "j1", "botao": botao})
    assert mao.cliques == [botao]


def test_campo_trocado_durante_a_autorizacao_cancela_o_clique():
    mao = MaoFalsa()

    def autorizar(*_):
        mao.valores["Quantidade"] = "5000"
        return True

    f = Ferramentas(mao, autorizar)
    f.usar("listar_janelas", {})
    _, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro and mao.cliques == []


def test_navegacao_nao_pergunta():
    mao, f, pedidos = preparar()
    f.usar("clicar", {"janela": "j1", "botao": "Novo"})
    assert mao.cliques == ["Novo"] and pedidos == []


def test_ferramenta_e_janela_inventadas():
    _, f, _ = preparar()
    assert f.usar("autorizar", {"titulo": "x", "detalhes": []})[1]
    assert f.usar("ler_tela", {"janela": "w-1"})[1]
    assert not any("autoriz" in e["name"] for e in ESQUEMAS)


def test_so_atende_pelo_nome_e_depois_fica_atento():
    agora = [100.0]
    a = Atencao(relogio=lambda: agora[0])
    assert a.filtrar("O cliente está a pique de desistir") is None
    assert a.filtrar("Pico, abre a tela de pedidos.") == "abre a tela de pedidos."
    assert a.filtrar("Entrega amanhã") == "Entrega amanhã"
    agora[0] += 13
    assert a.filtrar("Vamos almoçar") is None
    assert a.filtrar("Hey Piko!") == ""


def test_nome_percebido_so_na_segunda_escuta():
    a = Atencao()
    assert a.filtrar("Abre o Excel", False) is None
    assert a.filtrar("Abre o Excel", True) == "Abre o Excel"


def test_nome_mal_transcrito_ainda_vale():
    for ouvido in (
        "PicoAbra o Excel",
        "Pi Co, abra o Excel",
        "Pico abra o Excel",
        "Oi, Pico. abra o Excel",
        "Picco, abra o Excel",
    ):
        assert (tirar_nome(ouvido) or "").lower() == "abra o excel", ouvido
    for outro in (
        "Pico de vendas foi em março",
        "O pico foi ontem",
        "Picolé de limão",
        "WhatsApp caiu de novo",
        "O que você acha",
        "P de pato",
    ):
        assert tirar_nome(outro) is None, outro


def test_nome_no_fim_ou_depois_de_um_cumprimento():
    """“Que horas são, Piko?” ficava sem resposta, e a pessoa não sabia por quê."""
    fim = ("Que horas são, Piko?", "Que horas são, Pico?")
    for ouvido in (*fim, "E aí, Piko, que horas são?", "Bom dia, Pico. Que horas são?"):
        assert (tirar_nome(ouvido) or "").lower() == "que horas são?", ouvido
    for so_chamou in ("Ei, Piko!", "Bom dia, Piko.", "E aí, Pico?"):
        assert tirar_nome(so_chamou) == "", so_chamou
    for outro in ("O relatório do horário de pico", "Esse é o pico.", "Vendemos muito no pico", "Bom pico de vendas"):
        assert tirar_nome(outro) is None, outro


@pytest.mark.parametrize(
    "dito",
    [
        "Que horas são?", "que hora é", "Que horas são agora, por favor?", "quantas horas são", "que hora são agora",
        "que horas tem aí", "Qual a hora?", "qual é a hora", "Sabe que horas são?", "Você sabe que horas são?",
        "me fala que horas são", "me diz que horas são", "Pode me dizer as horas?", "me diz a hora", "fala as horas aí",
        "Consegue me dizer que horas são?",
    ],
)  # fmt: skip
def test_as_horas_nunca_dependem_da_ia(dito):
    assert interpretar(dito) == ("hora", "")


@pytest.mark.parametrize(
    "dito",
    [
        "que horas é a reunião", "que horas são os jogos", "que horas ele chega", "que horas fecha o banco",
        "me diz a hora do almoço", "qual a hora da entrega",
    ],
)  # fmt: skip
def test_hora_de_outra_coisa_e_com_a_ia(dito):
    assert interpretar(dito) is None


@pytest.mark.parametrize(
    ("dito", "programa"),
    [
        ("abre o navegador Google Chrome para mim.", "google chrome"),  # levou minutos, esperando a IA
        ("Abre o navegador Chrome", "chrome"),
        ("abre o programa Excel", "excel"),
        ("Pode abrir o Chrome?", "chrome"),
        ("Você pode abrir o Excel pra mim, por favor?", "excel"),
        ("abre aí o Chrome", "chrome"),
        ("Consegue abrir a calculadora?", "calculadora"),
        ("quero que você abra o Word", "word"),
        ("abre o aplicativo WhatsApp", "whatsapp"),
        ("abre o site do Google", "google"),
        ("abre para mim o Chrome", "chrome"),
        ("abre um navegador", "navegador"),
        ("Será que você pode abrir o Chrome?", "chrome"),
    ],
)
def test_abrir_programa_conhecido_nunca_depende_da_ia(dito, programa):
    assert interpretar(dito) == ("abrir", programa)


@pytest.mark.parametrize(
    "dito",
    [
        "abre o Chrome e entra no sistema", "abre o Excel e soma a coluna B", "abre uma aba nova no Chrome",
        "abre o site do banco", "abre a planilha de vendas", "pode abrir o pedido 4512",
    ],
)  # fmt: skip
def test_abrir_com_mais_alguma_coisa_e_com_a_ia(dito):
    assert interpretar(dito) is None


def test_o_atalho_vale_com_ou_sem_o_tipo_do_programa():
    assert programa_pedido("abre o sistema de pedidos") == ("sistema de pedidos",)
    assert programa_pedido("Pode abrir o programa Gestor?") == ("programa gestor", "gestor")
    assert programa_pedido("abre o Excel e soma") == ()


def test_enviar_por_voz_pede_a_frase_certa():
    assert resposta("Sim.", para_enviar=True) is None
    assert resposta("Pode.", para_enviar=True) is None
    assert resposta("Pode enviar!", para_enviar=True) is True
    assert resposta("Não", para_enviar=True) is False


def test_so_sim_exato_autoriza():
    assert resposta("Pode salvar.") is True
    assert resposta("Não.") is False
    for frase in ("Pode ser que sim, deixa eu ver", "Sim, mas troca a quantidade", "Code salvar"):
        assert resposta(frase) is None


def test_frases():
    assert separar_frases("Pronto. Posso salvar? E ma") == (["Pronto.", "Posso salvar?"], "E ma")
    assert separar_frases("São 12.50 reais") == ([], "São 12.50 reais")


def test_conversa_com_outro_modelo_usa_as_mesmas_regras():
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from piko.assistente.compativel import AgenteCompativel

    mao, f, pedidos = preparar(resposta_da_pessoa=False)
    chamada = {
        "id": "a1",
        "type": "function",
        "function": {"name": "clicar", "arguments": '{"janela": "j1", "botao": "Salvar"}'},
    }
    roteiro = [
        {"role": "assistant", "content": None, "tool_calls": [chamada]},
        {"role": "assistant", "content": "<think>hum</think>**Tudo bem**, não salvei."},
    ]
    recebidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            recebidos.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            corpo = json.dumps({"choices": [{"message": roteiro[len(recebidos) - 1]}]}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(corpo)

    servidor = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    ditas = []
    url = f"http://127.0.0.1:{servidor.server_port}/v1"
    a = AgenteCompativel(url, "", f, ditas.append, lambda _: None, lambda _: None, "modelo")
    assert a.conversar("salva") == "Tudo bem, não salvei."
    assert mao.cliques == [] and len(pedidos) == 1
    assert "não autorizou" in recebidos[1]["messages"][-1]["content"]
    with pytest.raises(RuntimeError):
        AgenteCompativel("http://exemplo.com/v1", "", f, None, None, None, "m")


def test_modelo_da_nvidia_responde_direto_e_nunca_recebe_imagem(monkeypatch):
    from piko.assistente import compativel

    mao, f, _ = preparar()
    fotos, corpos = [], []
    monkeypatch.setattr(f, "_fotografar", lambda janela: fotos.append(janela))

    def ler_pagina(**_):
        f.imagem = "abc"  # uma página digitalizada
        return {"texto": ""}

    monkeypatch.setattr(f, "_ler_arquivo", ler_pagina)

    def chamar(nome, dados):
        chamada = {"id": nome, "type": "function", "function": {"name": nome, "arguments": json.dumps(dados)}}
        return {"role": "assistant", "content": None, "tool_calls": [chamada]}

    roteiro = [
        chamar("olhar", {"janela": "j1"}),
        chamar("ler_arquivo", {"arquivo": "a1"}),
        {"role": "assistant", "content": "Não consigo ler essa página."},
    ]

    def pedir(url, chave, corpo, prazo=0):
        corpos.append(json.loads(json.dumps(corpo)))
        assert prazo in (compativel.PRAZO_DA_PRIMEIRA, compativel.PRAZO)
        return {"choices": [{"message": roteiro[len(corpos) - 1]}]}

    monkeypatch.setattr(compativel, "pedir", pedir)
    nada = lambda *_: None  # noqa: E731
    a = compativel.AgenteCompativel(compativel.NVIDIA[1], "k", f, nada, nada, nada, compativel.NVIDIA[0])
    a.conversar("lê esse arquivo")
    assert not fotos and "image_url" not in json.dumps(corpos)
    assert corpos[0]["chat_template_kwargs"] == {"enable_thinking": False}
    assert "não recebe imagem" in corpos[1]["messages"][-1]["content"]
    assert "não recebe imagem" in json.dumps(corpos[2]["messages"][-1], ensure_ascii=False)
    compativel.AgenteCompativel("http://localhost:11434/v1", "", f, nada, nada, nada, "outro")
    assert f.enxerga


def test_gemini_segue_sem_o_ajuste_que_o_modelo_recusar(monkeypatch):
    from piko.assistente import compativel

    corpos = []

    def pedir(url, chave, corpo, prazo=0):
        corpos.append(dict(corpo))
        if "reasoning_effort" in corpo:
            raise RuntimeError("o modelo recusou o pedido (reasoning_effort)")
        return {"choices": [{"message": {"role": "assistant", "content": "Oi!"}}]}

    monkeypatch.setattr(compativel, "pedir", pedir)
    _, f, _ = preparar()
    nada = lambda *_: None  # noqa: E731
    a = compativel.AgenteCompativel(
        "https://generativelanguage.googleapis.com/v1beta/openai", "k", f, nada, nada, nada, "gemini"
    )
    assert a.conversar("oi") == "Oi!" and a.conversar("oi de novo") == "Oi!"
    assert ["reasoning_effort" in c for c in corpos] == [True, False, False]


def test_ligar_ao_claude_preserva_o_que_ja_existe(tmp_path):
    from piko.assistente.config import desligar_do_claude, ligar_ao_claude

    arquivo = tmp_path / "claude_desktop_config.json"
    arquivo.write_text('{"tema": 1, "mcpServers": {"outro": {"command": "x"}}}', encoding="utf-8")
    ligar_ao_claude([arquivo])
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados["tema"] == 1 and set(dados["mcpServers"]) == {"outro", "piko"}
    assert desligar_do_claude([arquivo]) and not desligar_do_claude([arquivo])
    assert json.loads(arquivo.read_text(encoding="utf-8")) == {"tema": 1, "mcpServers": {"outro": {"command": "x"}}}
    arquivo.write_text("{quebrado", encoding="utf-8")
    with pytest.raises(ValueError):
        ligar_ao_claude([arquivo])
    assert arquivo.read_text(encoding="utf-8") == "{quebrado"


def test_ligar_ao_claude_acha_a_pasta_do_instalador_novo(tmp_path, monkeypatch):
    from piko.assistente.config import desligar_do_claude, ligar_ao_claude

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    with pytest.raises(FileNotFoundError):
        ligar_ao_claude()
    # Instalado e nunca aberto: a pasta do pacote existe, a configuração ainda não.
    (tmp_path / "Local" / "Packages" / "Claude_pzs8sxrjxfjjc").mkdir(parents=True)
    (novo,) = ligar_ao_claude()
    assert "Claude_pzs8sxrjxfjjc" in str(novo) and "piko" in json.loads(novo.read_text(encoding="utf-8"))["mcpServers"]
    # Com os dois lugares, vale nos dois, e desinstalar limpa os dois.
    (tmp_path / "Roaming" / "Claude").mkdir(parents=True)
    ambos = ligar_ao_claude()
    assert len(ambos) == 2 and desligar_do_claude()
    assert all("piko" not in json.loads(a.read_text(encoding="utf-8"))["mcpServers"] for a in ambos)


def test_download_da_voz_continua_de_onde_parou(tmp_path):
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from piko.assistente import modelos

    conteudo, pedidos = bytes(range(256)) * 9000, []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            faixa = self.headers.get("range")
            pedidos.append(faixa)
            inicio = int(faixa.split("=")[1][:-1]) if faixa else 0
            self.send_response(206 if faixa else 200)
            self.send_header("content-length", str(len(conteudo) - inicio))
            self.end_headers()
            # A primeira conexão cai no meio.
            self.wfile.write(conteudo[inicio : inicio + 1_200_000] if len(pedidos) == 1 else conteudo[inicio:])

    servidor = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    destino = tmp_path / "voz"
    modelos.time.sleep, antes = (lambda _: None), modelos.time.sleep
    try:
        modelos._trazer(f"http://127.0.0.1:{servidor.server_port}/x", destino, lambda _: None)
    finally:
        modelos.time.sleep = antes
    assert destino.read_bytes() == conteudo and pedidos[0] is None and pedidos[1].startswith("bytes=")


def test_nao_salva_com_campo_que_nao_ficou_certo():
    mao, f, pedidos = preparar(True)
    escrever = mao.escrever
    mao.escrever = lambda ref, valor: escrever(ref, valor if "Cliente" in ref else "")
    campos = [{"campo": "c1", "valor": "Ana"}, {"campo": "c2", "valor": "50"}]
    f.usar("preencher", {"janela": "j1", "campos": campos})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro and "Quantidade" in saida and not mao.cliques and not pedidos
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})  # releu e insistiu: a pessoa decide, avisada
    f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert mao.cliques == ["Salvar"] and pedidos[0][1][0] == ("Não confirmei", "Quantidade")
    mao.escrever = escrever
    f.usar("preencher", {"janela": "j1", "campos": campos})
    f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert len(mao.cliques) == 2 and "Não confirmei" not in dict(pedidos[1][1])


def test_pedido_de_lancar_ja_leva_a_tela():
    mao, f, _ = preparar()
    mao.valores = {"Cliente": "", "Quantidade": "", "Entrega": ""}
    janelas = mao.janelas
    mao.janelas = lambda: [{**j, "is_focused": True} for j in janelas()]
    f.novo_pedido("x")
    assert "Quantidade" in f.adiantar("Lança 50 galões pro Mercado São João")
    assert f.adiantar("Que horas são?") == "" and f.adiantar("Abre o WhatsApp") == ""
    del mao.valores["Entrega"], mao.valores["Quantidade"]  # um campo só não é tela de cadastro
    assert f.adiantar("Lança 50 galões pro Mercado São João") == ""


def test_conexao_fica_aberta_e_se_refaz():
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from piko.assistente import compativel

    conexoes = []

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            conexoes.append(self.connection)

        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(400 if self.path == "/ruim" else 200)
            self.send_header("content-length", "2")
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *_):
            pass

    servidor = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{servidor.server_port}"
    assert compativel.pedir(f"{base}/a", "", {}) == {} == compativel.pedir(f"{base}/a", "", {})
    with pytest.raises(compativel.Recusado):
        compativel.pedir(f"{base}/ruim", "", {})
    assert len(conexoes) == 1
    conexoes[0].shutdown(2)  # o servidor desligou a conexão parada
    assert compativel.pedir(f"{base}/a", "", {}) == {} and len(conexoes) == 2
    servidor.shutdown()


def test_nao_salva_lancamento_com_quantidade_vazia():
    mao, f, pedidos = preparar(True)
    f.novo_pedido("Lança pro Ana e salva")
    dados = {"janela": "j1", "campos": [{"campo": "c1", "valor": "Ana"}]}
    mao.valores["Quantidade"] = ""
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})
    f.usar("preencher", dados)
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro and "Quantidade" in saida and not mao.cliques and not pedidos
    f.usar("clicar", {"janela": "j1", "botao": "Salvar"})  # insistiu: a pessoa decide, vendo o que falta
    assert mao.cliques == ["Salvar"] and ("Em branco", "Quantidade") in pedidos[0][1]


@pytest.mark.parametrize(
    ("pedido", "produto", "disse"),
    [
        ("Lança 10 caixas de refrigerante pro Bar do Porto e salva", "Água 20L", False),  # aconteceu na medição
        ("Lança 20 caixas de refrigerante pro Bar do Porto e salva", "Água 20L", False),
        ("Lança 10 galões de água de vinte litros pro Bar do Porto e salva", "Água 20L", True),
        ("Lança 10 galões de água de 20 litros pro Bar do Porto e salva", "Água 500ml", False),
        ("Lança 10 de 500 ml pro Bar do Porto e salva", "Água 500ml", True),
        ("Lança 10 refri pro Bar do Porto e salva", "Refrigerante 2L", True),
        ("Lança 10 copos pro Bar do Porto e salva", "Copo descartável", True),
        ("Lança 10 galões pro Bar do Porto e salva", "Galão Mineral", True),
    ],
)
def test_produto_que_ninguem_disse_nao_passa_calado(pedido, produto, disse):
    mao, f, cartoes = preparar(True)
    mao.valores["Produto"] = ""
    f.novo_pedido(pedido)
    f.usar("ler_tela", {"janela": "j1"})
    valores = {"c1": "Bar do Porto", "c2": "20" if "20 caixas" in pedido else "10", "c3": produto}
    f.usar("preencher", {"janela": "j1", "campos": [{"campo": c, "valor": v} for c, v in valores.items()]})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    if disse:
        assert not erro and mao.cliques == ["Salvar"] and "Você não disse" not in dict(cartoes[0][1])
        return
    assert erro and f"a pessoa não disse Produto {produto}" in saida and not cartoes
    assert (
        f.falta_perguntar == f"Ainda não gravei. Em Produto, o mais parecido que achei foi “{produto}”. É esse mesmo?"
    )
    f.usar("clicar", {"janela": "j1", "botao": "Salvar"})  # a IA insistiu: a pessoa decide, avisada
    assert dict(cartoes[0][1])["Você não disse"] == f"Produto {produto}" and not f.falta_perguntar


def test_produto_lido_em_outro_lugar_nao_e_palpite():
    """“Lança o pedido dessa conversa”: a pessoa não disse o produto, mas ele estava escrito."""
    mao, f, cartoes = preparar(True)
    mao.valores["Produto"] = ""
    f.novo_pedido("Lança o pedido que está nessa conversa e salva")
    f._ver_nomes({"textos": ["me manda 10 caixas de refri", "aqui é do Bar do Porto"]})
    f.ouvir("10")
    f.usar("ler_tela", {"janela": "j1"})
    valores = {"c1": "Bar do Porto", "c2": "10", "c3": "Refrigerante"}
    f.usar("preencher", {"janela": "j1", "campos": [{"campo": c, "valor": v} for c, v in valores.items()]})
    assert not f.usar("clicar", {"janela": "j1", "botao": "Salvar"})[1] and "Você não disse" not in dict(cartoes[0][1])


def test_so_as_opcoes_da_lista_nao_provam_de_onde_veio_o_nome():
    _, f, _ = preparar(True)
    f.novo_pedido("lança 10 caixas de refrigerante")
    f.palavras_lidas.clear()
    campos = [{"nome": "Produto", "valor": "", "opcoes": ["Água 20L"]}, {"nome": "Cliente", "valor": "Mercado Lima"}]
    f._ver_nomes({"conteudo_da_tela": {"campos": campos, "textos": ["Promoção de copos"]}})
    assert {"lima", "copos"} <= f.palavras_lidas and "agua" not in f.palavras_lidas
    assert f._palpite("Produto", "Água 20L") and not f._palpite("Produto", "Copo 300ml")
    assert f._palpite("Cliente", "Bar do Porto") and not f._palpite("Cliente", "Mercado Lima")
    f.usar("ler_tela", {"janela": "j1"})
    f.usar("preencher", {"janela": "j1", "campos": [{"campo": "c1", "valor": "Umbelina Modas"}]})
    f.usar("ler_tela", {"janela": "j1"})  # agora está escrito na tela, mas foi a IA que escreveu
    assert f._palpite("Cliente", "Umbelina Modas")


def test_acha_o_botao_sem_a_ia_grande():
    from piko.assistente.rapido import alvo_na_tela

    assert alvo_na_tela("Onde eu clico pra emitir a nota?") == ("apontar", "emitir a nota")
    assert alvo_na_tela("Onde fica o botão de salvar?") == ("apontar", "salvar")
    assert alvo_na_tela("Clica em Faturar") == ("clicar", "faturar")
    assert alvo_na_tela("Clica no botão novo") == ("clicar", "novo")
    assert alvo_na_tela("No Painel de Vendas, onde eu clico pra exportar?") == ("apontar", "exportar")
    assert alvo_na_tela("Em Contas a Receber, aciona gerar remessa.") == ("clicar", "gerar remessa")
    for outro in (
        "Onde está o arquivo do contrato?",
        "Clica em salvar e depois fecha",
        "Abre o Excel",
        "Onde você mora?",
    ):
        assert alvo_na_tela(outro) is None, outro
    mao, f, pedidos = preparar(False)
    janelas = mao.janelas
    mao.janelas = lambda: [{**j, "is_focused": True} for j in janelas()]
    vistos = []

    def decidir(resposta):
        return lambda pergunta, opcoes: vistos.append(opcoes) or (opcoes.index(resposta[0]), resposta[1])

    assert f.no_alvo("x", "apontar", "emitir a nota", decidir(("Faturar", 0.97))) == "É aqui: Faturar."
    assert "Quantidade" in vistos[0] and "Salvar" in vistos[0]
    assert f.no_alvo("x", "apontar", "emitir a nota", decidir(("Faturar", 0.6))) == ""  # na dúvida, a IA lê a tela
    assert f.no_alvo("x", "apontar", "emitir a nota", None) == ""
    assert f.no_alvo("No Excel, clica em Novo", "clicar", "novo", None) == ""  # quem está na frente é outro programa
    assert f.no_alvo("No Pedido, clica em Novo", "clicar", "novo", None).startswith(("Cliquei em Novo.", "Tudo bem"))
    mao.cliques.clear()
    assert f.no_alvo("x", "clicar", "salvar", None) == "Tudo bem, não cliquei."  # o cartão vale aqui também
    assert mao.cliques == [] and "Salvar" in pedidos[-1][0]


def test_gemini_escolhe_o_modelo_pela_tarefa(monkeypatch):
    from piko.assistente import compativel
    from piko.assistente.compativel import AUTOMATICO, AgenteCompativel, Ocupado, Recusado

    _, f, _ = preparar()
    nada = lambda *_: None  # noqa: E731
    a = AgenteCompativel(
        "https://generativelanguage.googleapis.com/v1beta/openai", "k", f, nada, nada, nada, AUTOMATICO
    )
    usados, erros, prazos = [], {}, []

    def pedir(url, chave, corpo, prazo):
        prazos.append(prazo)
        usados.append((corpo["model"], corpo["reasoning_effort"]))
        if corpo["model"] in erros:
            raise erros[corpo["model"]]
        return {"choices": [{"message": {"role": "assistant", "content": "Pronto."}}]}

    monkeypatch.setattr(compativel, "pedir", pedir)
    a.conversar("Lança 50 galões")
    a.conversar("Compara as vendas dos dois meses")
    assert usados == [("gemini-3.5-flash-lite", "low"), ("gemini-3.5-flash-lite", "medium")]
    assert len(a.historico) == 4  # o modelo é o mesmo: a conversa e a cópia guardada continuam valendo
    usados.clear()
    erros["gemini-3.5-flash-lite"] = Recusado("não achei", 404)
    assert a.conversar("Abre o cadastro") == "Pronto."
    assert len(a.historico) == 2  # trocou de modelo: conversa nova, sem as assinaturas do outro
    a.conversar("Abre o cadastro")
    assert [m for m, _ in usados] == ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.6-flash"]
    usados.clear()
    erros["gemini-3.6-flash"] = Ocupado("cheio", 30)
    assert a.conversar("Abre o cadastro") == "Pronto." and usados[-1][0] == "gemini-3.8-flash"
    usados.clear()
    prazos.clear()
    erros.clear()
    a.sem_acesso.clear()
    erros["gemini-3.5-flash-lite"] = compativel.Demorou("demorou")  # aconteceu com o Gemini: 3 minutos parado
    assert a.conversar("Abre o cadastro") == "Pronto." and usados[-1][0] == "gemini-3.6-flash"
    assert prazos == [9, 9] and a.sem_acesso == set()
    erros["gemini-3.5-flash-lite"] = RuntimeError("acabou o crédito dessa chave")
    usados.clear()
    with pytest.raises(RuntimeError, match="crédito"):
        a.conversar("Abre o cadastro")
    assert len(usados) == 1  # nos outros modelos o crédito é o mesmo


def test_linha_vazia_da_grade_e_data_nao_travam_o_salvar():
    mao, f, pedidos = preparar(True)
    mao.valores = {"Cliente": "", "Produto 1": "Água", "Produto 4": "", "Data de entrega": ""}
    f.novo_pedido("Lança pro Ana e salva")
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})
    f.usar("preencher", {"janela": "j1", "campos": [{"campo": "c1", "valor": "Ana"}]})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert not erro and mao.cliques == ["Salvar"] and ("Em branco", "Data de entrega") in pedidos[0][1], saida


def test_nao_salva_numero_que_ninguem_disse():
    mao, f, pedidos = preparar(True)
    mao.valores["Quantidade"] = ""
    campos = [{"campo": "c1", "valor": "Bar do Porto"}, {"campo": "c2", "valor": "1"}]
    f.novo_pedido("Lança água de 20 litros pro Bar do Porto, entrega amanhã, e salva")
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})
    f.usar("preencher", {"janela": "j1", "campos": campos})  # o Gemini de verdade fez isso
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro and "Quantidade 1" in saida and not mao.cliques and not pedidos
    f.novo_pedido("São cinquenta")
    campos[1]["valor"] = "50"
    f.usar("preencher", {"janela": "j1", "campos": campos})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert not erro and mao.cliques == ["Salvar"] and "Você não disse" not in dict(pedidos[0][1])


@pytest.mark.parametrize(
    ("fala", "vale"),
    [
        ("Lança água de 20 litros pro Bar do Porto e salva", False),
        ("Lança galão de vinte litros pro Bar do Porto e salva", False),
        ("Lança 20 galões de água de 20 litros pro Bar do Porto e salva", True),
        ("Lança 20 litros de óleo pro Bar do Porto e salva", True),
        ("Lança um pedido de 20 litros de óleo pro Bar do Porto e salva", True),
    ],
)
def test_o_tamanho_do_produto_nao_e_a_quantidade(fala, vale):
    """Medido com um modelo de verdade: faltou a quantidade, e ele pôs o 20 de “água de 20 litros”."""
    mao, f, pedidos = preparar(True)
    mao.valores["Quantidade"] = ""
    campos = [{"campo": "c1", "valor": "Bar do Porto"}, {"campo": "c2", "valor": "20"}]
    f.novo_pedido(fala)
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})
    f.usar("preencher", {"janela": "j1", "campos": campos})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro is not vale and (mao.cliques == ["Salvar"]) is vale, saida
    assert vale or "Quantidade 20" in saida and "Quantidade" in f.falta_perguntar


def test_numeros_do_jeito_brasileiro():
    from piko.texto import numeros

    for frase, certos in (
        ("cento e vinte e cinco a 12,50", {125, 12.5}),
        ("dois mil e quinhentos reais", {2500}),
        ("R$ 1.234,56", {1234.56}),
        ("meia dúzia de copos e duas dúzias de galões", {6, 12, 24}),
        ("água de 20 litros", {20}),
        ("c1 e j2", set()),
    ):
        assert numeros(frase) == certos, frase


def test_nao_aproveita_o_que_sobrou_do_pedido_anterior():
    """Aconteceu com o Gemini de verdade: pediram refrigerante, e ele salvou a água que já estava na tela."""
    mao, f, pedidos = preparar(True)
    mao.valores = {"Cliente": "Padaria", "Produto": "Água 20L", "Quantidade": "", "Entrega": ""}
    campos = [{"campo": "c1", "valor": "Bar do Porto"}, {"campo": "c3", "valor": "10"}]
    f.novo_pedido("Lança 10 caixas de refrigerante pro Bar do Porto e salva")
    f.usar("ler_tela", {"janela": "j1", "procurar": ""})
    f.usar("preencher", {"janela": "j1", "campos": campos})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert erro and "Produto Água 20L" in saida and not mao.cliques and not pedidos
    f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
    assert ("Já estava na tela", "Produto Água 20L") in pedidos[0][1]
    for fala in ("Troca a quantidade desse pedido para 10 e salva", "Mais 10 de água pro Bar do Porto, e salva"):
        mao.valores |= {"Cliente": "Bar do Porto", "Produto": "Água 20L", "Quantidade": ""}
        mao.cliques.clear()
        f.novo_pedido(fala)
        f.usar("ler_tela", {"janela": "j1", "procurar": ""})
        f.usar("preencher", {"janela": "j1", "campos": campos[1:]})
        saida, erro = f.usar("clicar", {"janela": "j1", "botao": "Salvar"})
        assert not erro and mao.cliques == ["Salvar"], saida


@pytest.mark.parametrize(
    ("url", "codigo", "esperado"),
    [
        (GOOGLE, 402, "acabou o crédito do Gemini. Recarregue em aistudio.google.com"),
        (GOOGLE, 401, "a chave do Gemini não foi aceita (credits are depleted)"),
        (NVIDIA, 402, "acabou o crédito da NVIDIA. Recarregue em build.nvidia.com"),
        (NVIDIA, 503, "o servidor da NVIDIA está cheio agora (credits are depleted)"),
        ("https://outro.com/v1", 402, "acabou o crédito dessa chave. Recarregue na página de cobrança dela"),
    ],
)
def test_o_erro_diz_de_quem_e_a_chave(monkeypatch, url, codigo, esperado):
    """“Acabou o crédito dessa chave”, com duas chaves no computador, fez a pessoa achar que a troca não valeu."""

    def mandar(pedido, prazo):
        corpo = io.BytesIO(b'{"error": {"message": "credits are depleted"}}')
        raise urllib.error.HTTPError(pedido.full_url, codigo, "x", {}, corpo)

    monkeypatch.setattr(compativel, "_mandar", mandar)
    with pytest.raises(RuntimeError) as erro:
        compativel.pedir(f"{url}/chat/completions", "k", {})
    assert str(erro.value) == esperado


def test_a_demora_diz_de_quem_e_o_que_fazer(monkeypatch):
    def mandar(pedido, prazo):
        raise TimeoutError

    monkeypatch.setattr(compativel, "_mandar", mandar)
    with pytest.raises(compativel.Demorou, match=r"^o Gemini não respondeu em 9 segundos$"):
        compativel.pedir(f"{GOOGLE}/chat/completions", "k", {}, 9)
    nada = lambda *_: None  # noqa: E731
    _, f, _ = preparar()
    sozinha = compativel.AgenteCompativel(NVIDIA, "k", f, nada, nada, nada, compativel.NVIDIA[0])
    with pytest.raises(RuntimeError, match="a NVIDIA não respondeu em 60 segundos. .* troque em Modelo"):
        sozinha.conversar("monta um resumo")


def _calada(monkeypatch):
    """Um serviço que só responde quando o teste deixa. Devolve (chegou, soltar)."""
    chegou, soltar = threading.Event(), threading.Event()
    dita = {
        "choices": [{"message": {"content": "Tarde demais."}}],
        "usage": {"prompt_tokens": 90, "completion_tokens": 9},
    }

    def mandar(pedido, prazo):
        chegou.set()
        soltar.wait(5)
        return json.dumps(dita).encode()

    monkeypatch.setattr(compativel, "_mandar", mandar)
    return chegou, soltar


@pytest.mark.parametrize("modelo", ["sozinha", "juntos"])
def test_desistir_vale_na_hora_mesmo_com_a_ia_calada(monkeypatch, modelo):
    """“Para desistir, toque em mim”: ele dizia “Parando…” e ficava preso até a resposta chegar, por até um minuto."""
    from piko.assistente.juntos import AgenteJunto

    chegou, soltar = _calada(monkeypatch)
    _, f, _ = preparar()
    dito, gastos, resposta = [], [], []
    falas, conta = (dito.append, dito.append, lambda *_: None), lambda *g: gastos.append(g)
    if modelo == "juntos":
        a = AgenteJunto(GOOGLE, "g", f, *falas, compativel.JUNTOS, "n", gasto=conta)
    else:
        a = compativel.AgenteCompativel(NVIDIA, "n", f, *falas, compativel.NVIDIA[0], gasto=conta)
    fio = threading.Thread(target=lambda: resposta.append(a.conversar("monta um resumo disso")), daemon=True)
    fio.start()
    assert chegou.wait(5)
    a.cancelar()
    fio.join(1)
    assert not fio.is_alive() and resposta == [""] and not gastos
    soltar.set()
    fim = time.monotonic() + 5
    while not gastos and time.monotonic() < fim:
        time.sleep(0.01)
    assert gastos == [(compativel.NVIDIA[0], {"entrada": 90, "lido": 0, "saida": 9})]  # foi cobrada: entra na conta
    assert not dito and "Tarde demais" not in str(a.historico)
