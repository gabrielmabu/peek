"""O histórico dos pedidos: conta onde ele mexeu, sem o que foi escrito, e some quando a pessoa quer."""

import datetime as dt
import json

import pytest
from test_assistente import preparar

from piko.assistente import registro
from piko.assistente.relato import Relato, descrever


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    return tmp_path


def test_conta_onde_mexeu_e_nao_o_que_escreveu(pasta):
    _, f, _ = preparar(True)
    r = Relato()
    f.contar = r.ferramenta
    r.comecar("lança 50 galões e salva")
    campos = [{"campo": "c1", "valor": "Fulano Sigiloso"}, {"campo": "c2", "valor": "50"}]
    f.usar("preencher", {"janela": "j1", "campos": campos})
    f.usar("clicar", {"janela": "j1", "botao": "Exportar"})
    r.cartao("Clicar em “Salvar” em Pedido?", True)
    r.anotar("a pessoa disse no meio: “entrega amanhã”")
    r.terminar("Pronto, lancei.", "gemini-3.6-flash", 4, 0.0123)
    guardado = (pasta / "historico.jsonl").read_text(encoding="utf-8")
    assert "Sigiloso" not in guardado
    texto = r.texto()
    assert "“lança 50 galões e salva” (gemini-3.6-flash, 0,0 s, 4 chamadas, US$ 0,012)" in texto
    assert "preencher: Cliente, Quantidade em Pedido" in texto
    assert "clicar: Exportar em Pedido → não deu: não há um único botão ativo chamado “Exportar”" in texto
    assert "cartão “Clicar em “Salvar” em Pedido?”: sim" in texto and "respondeu: Pronto, lancei." in texto


@pytest.mark.parametrize(
    ("nome", "dados"),
    [
        ("digitar", {"texto": "segredo", "enter": False}),
        ("escrever_email", {"para": "segredo@x.com", "assunto": "segredo", "corpo": "segredo", "onde": "gmail"}),
        ("abrir_whatsapp", {"telefone": "81 98888-segredo", "mensagem": "segredo"}),
        ("excel_escrever", {"celula": "B2", "linhas": [["segredo"]]}),
        ("criar_planilha", {"titulo": "segredo", "colunas": ["segredo"], "linhas": [["segredo"]], "grafico": "nenhum"}),
        ("lembrar", {"nota": "segredo"}),
        ("me_avisar", {"recado": "segredo", "hora": "", "texto": "segredo"}),
        ("abrir_site", {"endereco": "https://x.com.br/?dados=segredo"}),
        ("ferramenta_que_ainda_nao_existe", {"dado_novo": "segredo"}),
    ],
)
def test_o_que_foi_escrito_fica_de_fora(nome, dados):
    r = Relato()
    r.comecar("x")
    r.ferramenta(nome, descrever(dados), json.dumps({"feito": True}), False)
    assert "segredo" not in json.dumps(r.atual)


def test_erro_nao_repete_o_valor_nem_a_lista_de_clientes():
    r = Relato()
    r.comecar("x")
    erro = "não escrevi nada. Cliente: “Fulano” não está na lista: Beltrano, Sicrano"
    r.ferramenta("preencher", "Cliente", json.dumps({"erro": erro}), True)
    assert r.atual["passos"] == ["preencher: Cliente → não deu: não escrevi nada. Cliente: “…” não está "]


def test_o_que_nao_era_com_ele_nao_fica(pasta):
    r = Relato()
    r.comecar("você viu o jogo ontem?")
    r.largar()
    r.terminar("[nada]")
    assert not (pasta / "historico.jsonl").exists() and r.texto() == ""


def test_some_em_uma_semana_ou_quando_a_pessoa_desliga(pasta):
    r = Relato()
    for dias in (8, 6):
        r.comecar(f"pedido de {dias} dias")
        r.atual["quando"] = (dt.datetime.now() - dt.timedelta(days=dias)).isoformat(timespec="seconds")
        r.terminar("Pronto.")
    with (pasta / "historico.jsonl").open("a", encoding="utf-8") as f:
        f.write('{"quando": "2026-')  # a luz caiu no meio da gravação
    r = Relato()
    assert "pedido de 6 dias" in r.texto() and "pedido de 8 dias" not in r.texto()
    r.ligar(False)
    r.comecar("outro")
    r.terminar("Pronto.")
    assert not (pasta / "historico.jsonl").exists()
    assert Relato(False).texto() == ""


def test_diagnostico_junta_o_que_se_repete_e_esconde_chave(pasta):
    linhas = [f"22/12 17:0{i}:00 WARNING pedido: Falta a chave da IA." for i in range(5)]
    linhas += ["22/12 17:09:00 WARNING teste da chave: AIzaSyEXEMPLO1234567890 não vale"]
    (pasta / "piko.log").write_text("\n".join(linhas), encoding="utf-8")
    texto = registro.diagnostico("Gemini", {"atalho": "Ctrl+Alt+P"})
    assert "17:04:00 WARNING pedido: Falta a chave da IA. (5 vezes seguidas)" in texto and "17:03" not in texto
    assert "AIza" not in texto and "(chave) não vale" in texto and "atalho: Ctrl+Alt+P" in texto


@pytest.mark.parametrize(
    "comum", ["Clicar em “Salvar” em Pedido de Venda 000123?", "https://web.whatsapp.com/", "50 galões"]
)
def test_texto_comum_nao_parece_chave(comum):
    assert registro.sem_chave(comum) == comum
