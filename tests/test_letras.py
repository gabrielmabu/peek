"""Programa antigo, que desenha o nome dos campos: a foto da janela, lida no próprio computador, devolve os nomes."""

import json
from dataclasses import replace

import pytest
from arvores import arvore, campo, no, texto

from piko import letras, tela
from piko.letras import Letras, em, juntar
from piko.tela import Caixa, ler
from piko.visao import onde_ficou


def palavras(*itens):
    return [(t, Caixa(x, y, largura, 10)) for t, x, y, largura in itens]


def mudo(x, y, valor="", ref="@s:e1"):
    return campo("", x, y, ref, valor)


def test_palavras_da_mesma_linha_com_vao_sao_textos_diferentes():
    linha = palavras(("Data", 20, 50, 24), ("de", 47, 50, 12), ("entrega:", 62, 50, 40), ("Total", 300, 51, 30))
    assert [t for t, _ in juntar(linha)] == ["Data de entrega:", "Total"]
    assert juntar(linha)[0][1] == Caixa(20, 50, 82, 10)


def test_o_que_esta_escrito_no_ponto():
    escritos = [("Gravar", Caixa(100, 50, 40, 10)), ("Gravar tudo", Caixa(100, 80, 60, 10))]
    assert em(escritos, 120, 55) == "Gravar" and em(escritos, 92, 48) == "Gravar"  # na beirada do botão
    assert em(escritos, 92, 48, folga=1) == "" and em(escritos, 300, 55) == ""


def test_a_foto_vem_sem_a_borda_invisivel_da_janela():
    janela = {"bounds": {"x": 80, "y": 60, "width": 900, "height": 600}}
    assert onde_ficou(janela, (886, 593)) == {"x": 87, "y": 60, "width": 886, "height": 593}
    cheia = {"bounds": {"x": -8, "y": -8, "width": 1936, "height": 1056}}  # maximizada, a borda passa por cima também
    assert onde_ficou(cheia, (1920, 1040)) == {"x": 0, "y": 0, "width": 1920, "height": 1040}
    assert onde_ficou(janela, (900, 600)) == janela["bounds"] == onde_ficou(janela, (450, 300))


def test_nome_desenhado_vira_o_nome_do_campo():
    dados = arvore(mudo(130, 20), mudo(130, 54), mudo(130, 88), campo("CNPJ", 130, 122, "@s:e4"))
    escritos = [
        ("Código:", Caixa(20, 26, 40, 10)),
        ("Cliente", Caixa(20, 60, 40, 10)),
        ("1.250,00", Caixa(20, 94, 40, 10)),  # número não é nome de campo
        ("CNPJ", Caixa(20, 128, 40, 10)),
        ("20", Caixa(135, 26, 10, 10)),  # é o que está dentro do campo
        ("Pedido em aberto", Caixa(20, 300, 90, 10)),
    ]
    lida = ler(dados, None, escritos)
    assert [(c.rotulo, c.origem) for c in lida.campos] == [
        ("Código", "imagem"), ("Cliente", "imagem"), ("", ""), ("CNPJ", "programa"),
    ]  # fmt: skip
    assert "Pedido em aberto" in lida.desenhados and "20" not in lida.desenhados and "Código:" not in lida.desenhados


def test_nome_desenhado_ao_lado_esconde_a_senha():
    dados = arvore(mudo(130, 20, "abc123"), titulo="Entrar")
    lida = ler(dados, None, [("Senha", Caixa(20, 26, 40, 10))])
    assert not lida.campos and lida.secretos == 1


def test_o_que_a_acessibilidade_conta_vale_mais():
    dados = arvore(texto("Fornecedor", 20, 24), mudo(130, 20))
    lida = ler(dados, None, [("Forneceder", Caixa(20, 26, 60, 10))])
    assert [c.rotulo for c in lida.campos] == ["Fornecedor"] and not lida.desenhados


def test_lista_desenhada_que_devolve_lixo():
    """Aconteceu no HeidiSQL, feito em Delphi: a lista de tipos de rede vinha como “鎠ۈ”."""
    dados = arvore(campo("", 130, 20, "@s:e1", "鎠ۈ", papel="combobox"))
    assert ler(dados).campos[0].valor == "(não consegui ler)"
    lida = ler(dados, None, [("Tipo de rede", Caixa(20, 26, 70, 10)), ("MySQL (TCP/IP)", Caixa(136, 26, 80, 10))])
    assert (lida.campos[0].rotulo, lida.campos[0].valor) == ("Tipo de rede", "MySQL (TCP/IP)")


def test_nome_com_uma_letra_trocada_ainda_serve_para_a_licao():
    from piko.assistente.ensino import _quase_igual

    dados = arvore(mudo(130, 20), mudo(130, 54), mudo(130, 88))
    nomes = ("Cliehte", 26), ("Valor total", 60), ("Valor unit", 94)
    lida = ler(dados, None, [(n, Caixa(20, y, 60, 10)) for n, y in nomes])
    assert _quase_igual(lida, "Cliente").rotulo == "Cliehte"
    assert _quase_igual(lida, "Vendedor") is None and _quase_igual(lida, "Valor pago") is None


def test_tela_dentro_da_janela_vale_a_da_frente():
    """No ERP que abre as telas dentro da janela principal, as que ficam atrás têm campos com os mesmos nomes."""
    frente = no("window", "Pedido de venda", children=[campo("Cliente", 130, 20, "@s:e1", "Sol")])
    atras = no("window", "Baixar título", children=[campo("Cliente", 130, 20, "@s:e2", "Mar")])
    lida = ler(arvore(no("group", children=[frente, atras]), titulo="Sistema Comercial"))
    assert (lida.dentro, lida.atras) == ("Pedido de venda", ("Baixar título",))
    assert [(c.rotulo, c.valor) for c in lida.campos] == [("Cliente", "Sol")]
    atras["children"][0]["states"] = ["focused"]
    lida = ler(arvore(no("group", children=[frente, atras]), titulo="Sistema Comercial"))
    assert lida.dentro == "Baixar título" and lida.campos[0].valor == "Mar"  # o cursor diz qual está em uso


class Camera:
    """Conta as fotos, e devolve um texto por foto."""

    def __init__(self, monkeypatch):
        self.fotos = 0
        monkeypatch.setattr("piko.visao.da_janela", self.tirar)

    def tirar(self, mao, janela):
        self.fotos += 1
        return self.fotos, {k: janela["bounds"][k] for k in ("x", "y", "width", "height")}

    def ler(self, imagem):
        return [palavras((f"Total {imagem}", 20, 26, 40))]


def test_so_le_a_imagem_de_novo_quando_a_tela_muda(monkeypatch):
    camera = Camera(monkeypatch)
    leitor = Letras(None, camera.ler)
    j = {"id": "w-1", "bounds": {"x": 100, "y": 50, "width": 800, "height": 600}}
    lida = ler(arvore(mudo(230, 70)))
    assert leitor.da_janela(j, lida) == leitor.da_janela(j, lida) == [("Total 1", Caixa(120, 76, 40, 10))]
    assert camera.fotos == 1
    j["bounds"]["x"] = 300  # a janela andou, com os campos junto: a leitura continua valendo
    andou = replace(lida, campos=tuple(replace(c, caixa=replace(c.caixa, x=c.caixa.x + 200)) for c in lida.campos))
    assert leitor.da_janela(j, andou) == [("Total 1", Caixa(320, 76, 40, 10))] and camera.fotos == 1
    assert leitor.da_janela(j, replace(andou, dentro="Outra")) == [("Total 2", Caixa(320, 76, 40, 10))]
    assert leitor.da_janela(j, replace(andou, dentro="Outra"), de_novo=True)[0][0] == "Total 3"
    assert leitor.onde(j, andou, "total 4") == Caixa(320, 76, 40, 10) and leitor.onde(j, andou, "Gravar") is None


def test_leitura_que_falha_nao_apaga_os_nomes_que_ja_se_sabia(monkeypatch):
    """Abriu uma caixinha na grade, e o leitor não deu conta: os nomes desenhados continuam no mesmo lugar."""
    camera = Camera(monkeypatch)
    leitor = Letras(None, camera.ler)
    j = {"id": "w-1", "bounds": {"x": 100, "y": 50, "width": 800, "height": 600}}
    lida = ler(arvore(mudo(230, 70)))
    certo = leitor.da_janela(j, lida)
    leitor.ler = lambda imagem: None
    com_mais_um = ler(arvore(mudo(230, 70), mudo(230, 300, ref="@s:e2")))
    assert leitor.da_janela(j, com_mais_um) == certo
    assert leitor.da_janela(j, com_mais_um, de_novo=True) == []  # para clicar, só vale o que se vê agora
    assert leitor.da_janela(j, replace(com_mais_um, dentro="Outra")) == []


def test_olha_mais_de_perto_uma_vez_so(monkeypatch):
    """Com a foto mais ampliada aparece a palavra que escapou. O que já tinha sido lido continua como estava."""
    camera, vezes = Camera(monkeypatch), []

    def ler_foto(imagem, ampliada=2):
        vezes.append(ampliada)
        return [palavras(("Cliente", 20, 60, 40))] + [palavras(("Código", 20, 26, 40))] * (ampliada == 3)

    leitor = Letras(None, ler_foto)
    j = {"id": "w-1", "bounds": {"x": 100, "y": 50, "width": 800, "height": 600}}
    lida = ler(arvore(mudo(230, 70), mudo(230, 104, ref="@s:e2")))
    assert [t for t, _ in leitor.da_janela(j, lida)] == ["Cliente"]
    assert [t for t, _ in leitor.da_janela(j, lida, de_perto=True)] == ["Cliente", "Código"]
    assert [t for t, _ in leitor.da_janela(j, lida)] == ["Cliente", "Código"]
    leitor.da_janela(j, lida, de_perto=True)
    assert vezes == [2, 3] and camera.fotos == 2


def test_sem_o_leitor_do_windows_segue_sem_nome(monkeypatch):
    monkeypatch.setattr(letras.sys, "platform", "linux")
    assert letras.reconhecer(object()) is None and letras.ler_imagem(object()) == []


# --- com as ferramentas ---

pytest.importorskip("numpy")
from piko.assistente.ferramentas import DELPHI, Ferramentas  # noqa: E402
from piko.teclado import GRADE  # noqa: E402


class Antigo:
    """Três campos mudos, com o nome só no desenho, um botão desenhado e um “Confirma?” ao apertar F10."""

    def __init__(self):
        self.valores, self.salvos, self.pergunta, self.cliques = ["", "", ""], [], False, []
        self.foco, self.teimoso = 0, False

    def janelas(self):
        medidas = {"x": 0, "y": 0, "width": 800, "height": 600}
        j = {"id": "w-1", "title": "Sistema", "pid": 7, "app_name": "erp.exe", "bounds": medidas}
        aviso = {**j, "id": "w-2", "title": "Pedido"}
        return [{**aviso, "is_focused": True}, j] if self.pergunta else [{**j, "is_focused": True}]

    def arvore(self, id_, prazo_ms=15000):
        if id_ == "w-2":
            botoes = [no("button", n, 20 + 90 * i, 60, ref_id=f"@s:{n}") for i, n in enumerate(("Sim", "Não"))]
            return {**arvore(texto("Confirma a gravação?", 20, 20), *botoes), "window": self.janelas()[0]}
        campos = [mudo(130, 20 + 34 * i, v, f"@s:{i}") for i, v in enumerate(self.valores)]
        dentro = no("window", "Pedido de venda", children=campos)
        return {**arvore(no("group", children=[dentro])), "window": self.janelas()[-1]}

    def focar(self, ref):
        self.foco = int(ref[3:])

    def teclou(self, valor, pid):
        if self.teimoso:  # o primeiro campo volta ao que era, porque o programa estava fechando outra coisa
            self.teimoso = False
        else:
            self.valores[self.foco] = valor

    def teclas(self, combinacao, id_, trazer=True):
        self.pergunta = self.pergunta or combinacao == "f10"
        if combinacao == "tab" and self.foco == 0 and self.valores[0] == "20":
            self.valores[1] = "Padaria Sol"  # só ao sair do campo ele busca o cliente

    def clicar(self, ref):
        if ref == "@s:Sim":
            self.salvos.append(list(self.valores))
        self.pergunta = False

    def trazer_para_frente(self, id_):
        pass

    def clicar_no_ponto(self, x, y, botao="left", vezes=1):
        self.cliques.append((x, y))


@pytest.fixture
def antigo(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    monkeypatch.setattr("piko.visao.da_janela", lambda mao, j: ("foto", j["bounds"]))
    monkeypatch.setattr("piko.assistente.ferramentas.NO_WINDOWS", False)
    monkeypatch.setattr("piko.assistente.mesa.ponto_livre", lambda *_: True)
    monkeypatch.setattr("piko.assistente.ferramentas.time.sleep", lambda s: None)
    erp, cartoes = Antigo(), []
    monkeypatch.setattr("piko.assistente.ferramentas.digitar", erp.teclou)
    f = Ferramentas(erp, lambda titulo, linhas, sempre="": cartoes.append((titulo, linhas)) or True)
    f.vez.esperar = lambda *_: None
    nomes = ("Código", 26), ("Cliente", 60), ("Quantidade", 94)
    escritos = [palavras((n, 20, y, 50)) for n, y in nomes] + [
        palavras(("Gerar", 400, 300, 30), ("remessa", 434, 300, 40))
    ]
    f.letras.ler = lambda imagem: escritos
    f.novo_pedido("Lança 50 pro cliente 20 e grava")
    f.usar("listar_janelas", {})
    return erp, f, cartoes, escritos


def test_lanca_num_programa_que_desenha_os_nomes(antigo):
    erp, f, cartoes, _ = antigo
    lida = json.loads(f.usar("ler_tela", {"janela": "j1"})[0])["conteudo_da_tela"]
    assert [c["nome"] for c in lida["campos"]] == ["Código", "Cliente", "Quantidade"]
    assert lida["tela_aberta"] == "Pedido de venda" and lida["lido_da_imagem"] == ["Gerar remessa"]
    erp.teimoso = True  # uma pessoa escreveria de novo, e ele também
    campos = [{"campo": "c1", "valor": "20"}, {"campo": "c3", "valor": "50"}]
    saida, erro = f.usar("preencher", {"janela": "j1", "campos": campos})
    assert not erro and '"nome": "Código", "conferido": true, "ficou": "20"' in saida
    assert json.loads(saida)["o_programa_preencheu"] == {"Cliente": "Padaria Sol"}
    saida, erro = f.usar("apertar_teclas", {"janela": "j1", "teclas": "f10"})
    assert ("Quantidade", "50") in cartoes[-1][1]
    nova = json.loads(saida)["janela_nova"]  # a pergunta do programa já vem lida
    assert nova["conteudo_da_tela"]["textos"] == ["Confirma a gravação?"] and nova["janela"] == "j2"
    saida, erro = f.usar("clicar", {"janela": "j2", "botao": "Sim"})
    assert not erro and erp.salvos == [["20", "Padaria Sol", "50"]], saida
    assert cartoes[-1] == ("Clicar em “Sim” em Pedido?", [("Está escrito", "Confirma a gravação?")])


def test_a_pergunta_que_abre_enquanto_ele_le_nao_se_perde(antigo, monkeypatch):
    erp, f, _, _ = antigo
    lista = erp.janelas
    monkeypatch.setattr("piko.assistente.ferramentas.bloqueada", lambda id_: erp.pergunta)
    f.usar("ler_tela", {"janela": "j1"})
    atrasada = iter([1, 1, 1])  # as primeiras vezes em que ele olha, ela ainda não apareceu

    def janelas():
        return [j for j in lista() if j["id"] != "w-2" or not next(atrasada, 0)]

    erp.janelas = janelas
    saida, erro = f.usar("apertar_teclas", {"janela": "j1", "teclas": "f10"})
    assert not erro and "Confirma a gravação?" in str(json.loads(saida).get("janela_nova")), saida


def test_clica_no_botao_que_e_so_desenho(antigo):
    erp, f, cartoes, escritos = antigo
    f.usar("ler_tela", {"janela": "j1"})
    saida, erro = f.usar("clicar", {"janela": "j1", "botao": "gerar remessa"})
    assert not erro and erp.cliques == [(437, 305)], saida
    antes = len(cartoes)
    escritos.append(palavras(("Gravar", 500, 300, 40)))  # este nome pede cartão, mesmo sendo desenho
    f.usar("clicar", {"janela": "j1", "botao": "Gravar"})
    assert cartoes[antes][0] == "Clicar em “Gravar” em Sistema?"
    apontados = []
    f.quadro.mostrar = lambda formas, segundos=20: apontados.append(formas[0]["pontos"][:2])
    f.usar("apontar", {"janela": "j1", "alvo": "Gerar remessa", "x": 0, "y": 0, "texto": ""})
    assert apontados == [[437, 305]]


def test_sem_leitor_o_campo_ganha_um_numero(antigo):
    _, f, _, escritos = antigo
    escritos.clear()
    saida = json.loads(f.usar("ler_tela", {"janela": "j1"})[0])
    assert [c["nome"] for c in saida["conteudo_da_tela"]["campos"]][:2] == ["campo 1 (sem nome)", "campo 2 (sem nome)"]
    assert "Use olhar" in saida["aviso"]


def test_reconhece_controle_feito_em_delphi():
    sim = ("TEdit", "TDBEdit", "TMaskEdit", "TcxCustomInnerTextEdit", "TDBLookupComboBox", "TMemo")
    assert all(DELPHI.match(c) for c in sim)
    assert not any(DELPHI.match(c) for c in ("Edit", "WindowsForms10.EDIT.app.0.1", "ThunderRT6TextBox", "TPanel"))
    grades = ("TDBGrid", "TStringGrid", "TcxGridSite", "TwwDBGrid", "MSFlexGridWndClass", "fpSpread70")
    assert all(GRADE.match(c) for c in grades)
    assert not any(GRADE.match(c) for c in ("TDBGridInplaceEdit", "TInplaceEdit", "TPanel", "TEdit"))


def test_nome_que_escapa_numa_leitura_e_o_da_leitura_anterior(antigo):
    erp, f, _, escritos = antigo
    assert [c.rotulo for c in f._ler("w-1", de_novo=True).campos] == ["Código", "Cliente", "Quantidade"]
    f.letras.ler = lambda imagem, vezes=2: escritos[1:]  # desta vez ele pulou “Código”, até de perto
    assert [c.rotulo for c in f._ler("w-1", de_novo=True).campos] == ["Código", "Cliente", "Quantidade"]
    f.nomes_lidos.clear()
    assert [c.rotulo for c in f._ler("w-1").campos][0] == "campo 1 (sem nome)"


def test_a_classe_da_janela_diz_onde_fica_a_grade(antigo, monkeypatch):
    erp, f, _, _ = antigo
    filhas = [
        (120, 60, 400, 80, "TDBEdit"),
        (120, 200, 520, 380, "TDBGrid"),
        (122, 224, 340, 240, "TDBGridInplaceEdit"),
    ]
    monkeypatch.setattr("piko.assistente.ferramentas.classes", lambda id_: filhas)
    tela = f._ler("w-1")
    assert tela.tabelas == (Caixa(120, 200, 400, 180),) and tela.numa_tabela(300, 230)


def test_item_de_menu_fechado_abre_o_menu_antes():
    aberto = {"valor": False}

    def dados():
        lado = 24 if aberto["valor"] else 0  # fechado, o item existe e não tem tamanho
        item = no("menuitem", "Baixar título", 20, 40, lado * 4, lado, ref_id="@s:b", states=["offscreen"])
        return arvore(no("menuitem", "Movimento", 10, 10, ref_id="@s:m", children=[item]))

    b = ler(dados()).botao("Baixar título")
    assert (b.menu, b.guardado) == ("Movimento", True)
    aberto["valor"] = True
    assert not ler(dados()).botao("Baixar título").guardado
    assert tela.Botao("x", "").guardado is False


def test_o_programa_prova_que_sabe_ler():
    """O instalador só sai se o programa montado ler esta palavra no Windows."""
    if letras.sys.platform == "win32":
        assert "Cliente" in letras.conferir()
        assert letras.situacao() != "não tem"
    else:
        assert letras.conferir() == "só no Windows" and letras.situacao() == "não tem"
