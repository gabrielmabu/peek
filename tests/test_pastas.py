"""As ferramentas de arquivo, com a pessoa respondendo os cartões."""

import json

import pytest
from test_documento import nfe, pdf_de_texto
from test_mesa import MaoDeMesa

from piko import arquivos
from piko.assistente import mesa, pastas
from piko.assistente.ferramentas import ESQUEMAS, ESTRITAS, Ferramentas
from piko.assistente.pastas import _trechos
from piko.texto import normalizar


@pytest.fixture
def bancada(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path / "dados"))
    monkeypatch.setenv("PIKO_RELATORIOS", str(tmp_path / "relatorios"))
    monkeypatch.setattr(mesa.time, "sleep", lambda _: None)
    monkeypatch.setattr(arquivos, "PULAR", arquivos.PULAR - {"appdata"})  # no Windows, a pasta dos testes fica lá
    casa = tmp_path / "casa"
    for nome, conteudo in {
        "Documentos/Contratos/Contrato Crystal.pdf": pdf_de_texto("Contrato de fornecimento de água mineral"),
        "Documentos/Contratos/Contrato Serra.pdf": pdf_de_texto("Contrato da Serra, prazo de um ano"),
        "Downloads/nota 1.xml": nfe(1),
        "Downloads/nota 2.xml": nfe(2),
        "Downloads/foto.jpg": b"x",
        "Downloads/instalador.exe": b"MZ",
        "Downloads/limpa.bat": b"del *.*",
        "Downloads/empresa.pfx": b"x",
        "Downloads/arte.cdr": b"x",
        "Downloads/LEIAME": b"x",
    }.items():
        arquivo = casa / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_bytes(conteudo)

    def montar(*respostas):
        cartoes, fila, m = [], list(respostas), MaoDeMesa()

        def autorizar(titulo, detalhes, sempre=""):
            cartoes.append((titulo, dict(detalhes), sempre))
            return fila.pop(0) if fila else False

        f = Ferramentas(m, autorizar)
        lugares = {"Documentos": casa / "Documentos", "Downloads": casa / "Downloads"}
        f.pastas_da_pessoa = lambda: lugares
        f.abertos, f.copiados = [], []
        extras = []
        janelas = m.janelas
        m.janelas = lambda: [*janelas(), *extras]

        def abrir(caminho):
            f.abertos.append(caminho)
            caminho = caminho.rstrip("/")
            titulo = f"{caminho.replace(chr(92), '/').split('/')[-1]} - Leitor"
            extras.append({**janelas()[0], "id": f"w-{9 + len(extras)}", "title": titulo, "app_name": "leitor.exe"})
            return True

        f.abrir_caminho = f.abrir_endereco = abrir
        f.copiar_arquivo = f.copiados.append
        f.novo_pedido("teste")
        return casa, m, f, cartoes

    return montar


def usar(f, nome, **dados):
    texto, erro = f.usar(nome, dados)
    return json.loads(texto), erro


def procurar(f, palavras="", onde="", tipo="qualquer", desde=""):
    saida, erro = usar(f, "procurar_arquivos", onde=onde, palavras=palavras, tipo=tipo, desde=desde)
    assert not erro, saida
    return saida, {a["nome"]: a["codigo"] for a in saida["conteudo_da_tela"]["arquivos"]}


def test_procura_e_abre_na_janela_certa(bancada):
    _, _, f, cartoes = bancada()
    saida, codigos = procurar(f, "contrato da cristal")
    assert list(codigos) == ["Contrato Crystal.pdf"]
    assert saida["conteudo_da_tela"]["arquivos"][0]["fica_em"] == "Documentos > Contratos"
    aberto, erro = usar(f, "abrir_arquivo", arquivo=codigos["Contrato Crystal.pdf"], como="abrir")
    assert not erro and aberto["titulo"] == "Contrato Crystal.pdf - Leitor" and not cartoes
    assert procurar(f, "contrato da cristal")[1] == codigos  # o código não muda entre uma busca e outra


def test_lista_a_pasta_e_avisa_quando_nao_acha(bancada):
    _, _, f, _ = bancada()
    saida, codigos = procurar(f, onde="documentos")
    assert "Contratos" in codigos and f.achados[saida["codigo_da_pasta"]].name == "Documentos"
    pasta = procurar(f, "contratos", tipo="pasta")[1]["Contratos"]
    assert set(procurar(f, onde=pasta)[1]) == {"Contrato Crystal.pdf", "Contrato Serra.pdf"}
    assert "não achei" in procurar(f, "carnaval")[0]["aviso"]
    assert "confirme" in procurar(f, "contrato crystal assinado")[0]["aviso"]
    for ruim in ({"onde": "cofre"}, {"desde": "ontem"}):
        dados = {"onde": "", "palavras": "x", "tipo": "qualquer", "desde": "", **ruim}
        assert usar(f, "procurar_arquivos", **dados)[1]


def test_nao_executa_script_e_pergunta_antes_de_programa(bancada):
    _, _, f, cartoes = bancada(False, True)
    codigos = procurar(f, onde="downloads")[1]
    assert usar(f, "abrir_arquivo", arquivo=codigos["limpa.bat"], como="abrir")[1] and not cartoes
    assert usar(f, "abrir_arquivo", arquivo=codigos["instalador.exe"], como="abrir")[1] and not f.abertos
    assert cartoes[0][0] == "Executar este programa?" and cartoes[0][2] == ""
    assert not usar(f, "abrir_arquivo", arquivo=codigos["instalador.exe"], como="abrir")[1] and len(f.abertos) == 1
    assert usar(f, "abrir_arquivo", arquivo="C:\\Windows\\regedit.exe", como="abrir")[1]  # só o que já apareceu
    assert usar(f, "abrir_arquivo", arquivo=codigos["arte.cdr"], como="abrir")[1]
    assert (
        usar(f, "abrir_arquivo", arquivo=codigos["LEIAME"], como="abrir")[1] and cartoes.pop()[1]["Arquivo"] == "LEIAME"
    )
    assert cartoes[-1] == ("Abrir este arquivo?", {"Arquivo": "arte.cdr", "Fica em": cartoes[-1][1]["Fica em"]}, "")


def test_ler_pede_licenca_por_pasta(bancada):
    _, _, f, cartoes = bancada(True, "sempre")
    guardados = []
    f.liberar = guardados.append
    f.para_onde = lambda: "claude-sonnet-5-6"
    codigos = procurar(f, tipo="pdf")[1]
    lido, erro = usar(f, "ler_arquivo", arquivo=codigos["Contrato Crystal.pdf"], parte=1)
    assert not erro and "água mineral" in lido["conteudo_da_tela"]["texto"] and lido["proxima"] is None
    usar(f, "ler_arquivo", arquivo=codigos["Contrato Serra.pdf"], parte=1)
    assert [c[0] for c in cartoes] == ["Posso ler este arquivo?"]  # a mesma pasta, no mesmo pedido
    assert cartoes[0][1]["O texto vai para"] == "claude-sonnet-5-6"
    f.novo_pedido("outro")
    usar(f, "ler_arquivo", arquivo=codigos["Contrato Serra.pdf"], parte=1)
    f.novo_pedido("mais um")
    usar(f, "ler_arquivo", arquivo=codigos["Contrato Serra.pdf"], parte=1)
    assert len(cartoes) == 2 and guardados == [cartoes[1][2]] and cartoes[1][2].endswith("Contratos")


def test_sem_licenca_nao_le_e_modelo_local_nao_pergunta(bancada):
    _, _, f, cartoes = bancada(False)
    codigos = procurar(f, tipo="pdf")[1]
    assert usar(f, "ler_arquivo", arquivo=codigos["Contrato Crystal.pdf"], parte=1)[1]
    f.para_onde = lambda: ""
    assert not usar(f, "ler_arquivo", arquivo=codigos["Contrato Crystal.pdf"], parte=1)[1] and len(cartoes) == 1


def test_solto_na_pasta_do_usuario_o_sim_vale_so_para_o_arquivo(bancada, monkeypatch):
    casa, _, f, cartoes = bancada(True, True)
    monkeypatch.setattr(pastas.Path, "home", lambda: casa / "Documentos")
    (casa / "Documentos" / "lista.txt").write_text("leite")
    codigos = procurar(f, onde="documentos")[1] | procurar(f, "contrato crystal")[1]
    for nome in ("lista.txt", "lista.txt", "Contrato Crystal.pdf"):
        assert not usar(f, "ler_arquivo", arquivo=codigos[nome], parte=1)[1]
    assert [c[2] != "" for c in cartoes] == [False, True]  # o “sempre” só aparece para uma pasta de verdade


def test_o_que_foi_lido_no_arquivo_nao_vai_para_um_site_escondido(bancada, monkeypatch):
    _, m, f, cartoes = bancada(True, False)
    digitados = []
    monkeypatch.setattr(mesa, "digitar", lambda t, pid, nova_linha="": digitados.append(t))
    codigos = procurar(f, tipo="pdf")[1]
    usar(f, "ler_arquivo", arquivo=codigos["Contrato Crystal.pdf"], parte=1)
    f.usar("listar_janelas", {})
    texto = "O assunto é: contrato de fornecimento de água mineral!"
    assert usar(f, "digitar", janela="j1", texto=texto, enter=False)[1] and not digitados
    assert cartoes[-1][0] == "Levar estes dados para o site?"


def test_acha_o_dado_solto_no_meio_do_paragrafo():
    achados = {normalizar(t) for t in _trechos("O sócio João, CPF 123.456.789-09, mora em Olinda. Total: 1.234,56")}
    assert {"123 456 789 09", "mora em olinda", "o socio joao"} <= achados


def test_atalho_e_abre_sempre(bancada):
    casa, _, f, cartoes = bancada("sempre")
    (casa / "Documentos" / "Sistema Web.url").write_text("[InternetShortcut]\nURL=https://erp.exemplo.com.br/\n")
    codigo = procurar(f, "sistema web")[1]["Sistema Web.url"]
    for _ in range(2):
        usar(f, "abrir_arquivo", arquivo=codigo, como="abrir")
    assert f.abertos == ["https://erp.exemplo.com.br/"] * 2 and len(cartoes) == 1


def test_anexa_mostrando_o_arquivo_e_a_janela(bancada):
    casa, m, f, cartoes = bancada(True, True, False)
    f.usar("listar_janelas", {})
    codigo = procurar(f, "contrato crystal")[1]["Contrato Crystal.pdf"]
    saida, erro = usar(f, "anexar_arquivo", arquivo=codigo, janela="j1")
    assert not erro and saida["enviado"] is False and saida["apareceu"] is False and "não vi" in saida["aviso"]
    assert cartoes == [
        ("Anexar este arquivo?", {"Arquivo": "Contrato Crystal.pdf", "Em": "Ana - WhatsApp - Google Chrome"}, "")
    ]
    assert f.copiados == [casa / "Documentos/Contratos/Contrato Crystal.pdf"]
    assert ("teclas", "ctrl+v", "w-1") in m.feito
    copiar = f.copiar_arquivo
    f.copiar_arquivo = lambda c: (copiar(c), m.botoes.append(c.name))  # agora a conversa mostra a prévia
    saida, _ = usar(f, "anexar_arquivo", arquivo=codigo, janela="j1")
    assert saida["apareceu"] is True and "aviso" not in saida
    assert usar(f, "anexar_arquivo", arquivo=codigo, janela="j1")[1] and len(f.copiados) == 2  # disse não
    certificado = procurar(f, "empresa")[1]["empresa.pfx"]
    assert usar(f, "anexar_arquivo", arquivo=certificado, janela="j1")[1] and len(cartoes) == 3


@pytest.mark.parametrize("papel", ["document", "button"])
def test_nao_anexa_sem_o_cursor_na_mensagem(bancada, papel):
    _, m, f, cartoes = bancada(True)
    f.usar("listar_janelas", {})
    m.papel = papel
    codigo = procurar(f, "contrato crystal")[1]["Contrato Crystal.pdf"]
    saida, erro = usar(f, "anexar_arquivo", arquivo=codigo, janela="j1")
    assert erro and "cursor" in saida["erro"] and not cartoes and not f.copiados


def test_arruma_depois_do_sim_e_desfaz(bancada):
    casa, _, f, cartoes = bancada(False, True)
    codigos = procurar(f, onde="downloads")[1]
    plano = [{"arquivo": codigos[f"nota {n}.xml"], "pasta": "Notas", "nome": ""} for n in (1, 2)]
    plano.append({"arquivo": codigos["foto.jpg"], "pasta": "Documentos", "nome": "praia"})
    assert usar(f, "organizar_arquivos", mudancas=plano, desfazer=False)[1]
    assert (casa / "Downloads/nota 1.xml").exists()  # sem o sim, nada muda
    saida, erro = usar(f, "organizar_arquivos", mudancas=plano, desfazer=False)
    assert not erro and saida["mudaram"] == 3 and (casa / "Downloads/Notas/nota 1.xml").exists()
    titulo, detalhes, _ = cartoes[-1]
    assert titulo == "Mover 3 arquivos?"
    assert detalhes["2 para"] == "Downloads > Notas, pasta nova: nota 1.xml, nota 2.xml"
    assert detalhes["1 com nome novo"] == "foto.jpg → praia.jpg" and (casa / "Documentos/praia.jpg").exists()
    assert f.achados[codigos["foto.jpg"]] == casa / "Documentos/praia.jpg"
    saida, erro = usar(f, "organizar_arquivos", mudancas=[], desfazer=True)
    assert not erro and saida["voltaram"] == 3 and (casa / "Downloads/foto.jpg").exists()
    assert not (casa / "Downloads/Notas").exists()


def test_sempre_trocar_o_arquivo_do_dia_vale_so_para_ele(bancada):
    casa, _, f, cartoes = bancada("sempre")
    downloads = casa / "Downloads"

    def baixar(*nomes):
        for nome in nomes:
            (downloads / nome).write_text(nome)
        return procurar(f, onde="downloads")[1]

    def trocar(*mudancas):
        codigos = procurar(f, onde="downloads")[1]
        plano = [{"arquivo": codigos[de], "pasta": pasta, "nome": para} for de, para, pasta in mudancas]
        cartoes.clear()
        return usar(f, "organizar_arquivos", mudancas=plano, desfazer=False)

    baixar("Script.xlsx", "Script - 1.xlsx")
    # Na ordem errada também dá certo: o velho sai antes, e o novo não vira “Script (2).xlsx”.
    troca = ("Script - 1.xlsx", "Script", ""), ("Script.xlsx", "Script - antes 1", "")
    assert not trocar(*troca)[1] and (downloads / "Script.xlsx").read_text() == "Script - 1.xlsx"
    assert cartoes[0][2].startswith("renomear ") and "Script.xlsx" in cartoes[0][1]["Com “sempre”"]
    baixar("Script - 2.xlsx")
    assert not trocar(("Script.xlsx", "Script - antes 2", ""), ("Script - 2.xlsx", "Script", ""))[1] and not cartoes
    assert (downloads / "Script.xlsx").read_text() == "Script - 2.xlsx"
    baixar("Script - 3.xlsx", "Vendas.xlsx", "Vendas - 1.xlsx")
    saida, erro = trocar(("Script - 3.xlsx", "Script", ""))
    assert erro and "já há um Script.xlsx" in saida["erro"] and not cartoes
    for outra in (
        [("foto.jpg", "Script", ""), ("Script.xlsx", "Script - antes 3", "")],  # não é o mesmo tipo de arquivo
        [("Vendas.xlsx", "Script", ""), ("Script.xlsx", "Script - antes 3", "")],
        [("Script.xlsx", "velho", ""), ("Script - 3.xlsx", "Script", "")],
        [("Script.xlsx", "Script - antes 3", "Velhos"), ("Script - 3.xlsx", "Script", "")],
        [("Script.xlsx", "Script - antes 3", ""), ("Script - 3.xlsx", "Script", ""), ("foto.jpg", "praia", "")],
        [("Vendas.xlsx", "Vendas - antes", ""), ("Vendas - 1.xlsx", "Vendas", "")],
        [("Script - 3.xlsx", "Script - 4", "")],
    ):
        assert trocar(*outra)[1] and len(cartoes) == 1, outra
    assert (downloads / "Script.xlsx").read_text() == "Script - 2.xlsx"
    (downloads / "Script.xlsx").unlink()
    assert not trocar(("Script - 3.xlsx", "Script", ""))[1] and not cartoes  # na primeira vez do mês não há velho


def test_cartao_de_muitas_pastas_cabe_na_tela(bancada):
    casa, _, f, _ = bancada()
    plano = [(casa / f"foto {i}.jpg", casa / f"Pasta {i % 9}" / f"foto {i}.jpg") for i in range(90)]
    linhas = f._resumo_do_plano(plano, {"Downloads": casa})
    assert len(linhas) == 9 and linhas[-1] == ("E mais", "1 pasta")
    assert linhas[0] == ("10 para", "Downloads > Pasta 0, pasta nova: foto 0.jpg e mais 9")


def test_plano_ruim_nao_abre_cartao(bancada):
    _, _, f, cartoes = bancada(True)
    codigos = procurar(f, onde="downloads")[1]
    foto = codigos["foto.jpg"]
    for ruim in (
        {"arquivo": foto, "pasta": "../fora", "nome": ""},
        {"arquivo": foto, "pasta": "", "nome": "a/b"},
        {"arquivo": codigos["empresa.pfx"], "pasta": "Certificados", "nome": ""},
        {"arquivo": foto, "pasta": codigos["nota 1.xml"], "nome": ""},
        {"arquivo": "a999", "pasta": "X", "nome": ""},
    ):
        assert usar(f, "organizar_arquivos", mudancas=[ruim], desfazer=False)[1], ruim
    parado = usar(f, "organizar_arquivos", mudancas=[{"arquivo": foto, "pasta": "", "nome": ""}], desfazer=False)
    assert parado[0]["mudaram"] == 0 and not cartoes


def test_planilha_de_notas_nao_manda_as_notas_para_a_ia(bancada):
    _, _, f, cartoes = bancada()
    pasta = procurar(f, onde="downloads")[1]
    f._codigo(next(iter(f.achados.values())).parent)
    codigo = next(c for c, p in f.achados.items() if p.name == "Downloads")
    saida, erro = usar(f, "planilha_de_notas", arquivo=codigo, por_item=True)
    assert not erro and saida["notas"] == 2 and saida["linhas"] == 4 and saida["valor_total"] == "1370,00"
    assert "Água" not in json.dumps(saida, ensure_ascii=False) and not cartoes
    assert usar(f, "planilha_de_notas", arquivo=pasta["foto.jpg"], por_item=False)[1]


def test_planilha_achada_na_busca(bancada, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    casa, _, f, cartoes = bancada(True)
    livro = openpyxl.Workbook()
    for linha in (["Vendedor", "Total"], ["Ana", 10], ["Bia", 20]):
        livro.active.append(linha)
    livro.save(casa / "Documentos" / "vendas.xlsx")
    codigo = procurar(f, "vendas")[1]["vendas.xlsx"]
    saida, erro = usar(f, "ver_planilha", arquivo=codigo)
    assert not erro and saida["linhas"] == 2 and saida["conteudo_da_tela"]["colunas"] == ["Vendedor", "Total"]
    assert cartoes[0][0] == "Posso ler este arquivo?"


def test_no_maximo_vinte_ferramentas_estritas():
    assert len(ESTRITAS) <= 20 and sum(bool(e.get("strict")) for e in ESQUEMAS) == len(ESTRITAS)
    assert {e["name"] for e in pastas.esquemas(lambda **p: p, lambda t: t)} <= {e["name"] for e in ESQUEMAS}
