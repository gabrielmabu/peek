"""As ferramentas do Excel para rotina: o que pede cartão, o que demora e o que não passa pela conversa."""

import json
import threading
import types

import pytest

from piko.assistente import ferramentas as modulo
from piko.assistente.ferramentas import ESQUEMAS, SO_OLHAM, Ferramentas


class ExcelFalso:
    def __init__(self, dados):
        self.d, self.folha = dados, types.SimpleNamespace(Name="BASE")
        self.recusadas = []

    def na_aba(self, nome):
        self.d["feito"].append(("aba", nome))
        return self

    def ler(self, intervalo):
        return {"pasta_de_trabalho": "x.xlsx", "aba": "BASE", "abas": ["BASE", "ETL"], "valores": [["1"]]}

    def tamanho(self, _):
        return 700, 24

    def escrever(self, celula, linhas):
        self.d["feito"].append(("escrever", celula, linhas))
        return celula

    def acrescentar(self, celula, linhas):
        self.d["feito"].append(("acrescentar", celula, linhas))
        return "A500:C501"

    def ocupadas(self, *_):
        return self.d.get("ocupadas", 0)

    def copiar(self, *args):
        if self.d.get("espera"):
            self.d["pode"].wait(5)
        self.d["feito"].append(("copiar", *args))
        return "A500:X1199"

    def linhas_com(self, *_):
        return list(self.d["trechos"])

    def apagar_linhas(self, trechos):
        self.d["feito"].append(("apagar", trechos))
        self.d["trechos"] = self.d.get("sobra", [])

    def atualizar(self):
        self.d["pode"].wait(5)
        return self.d.get("tabelas", 1)

    def calculo(self, modo):
        self.d["feito"].append(("calculo", modo))

    def arquivo(self):
        return self.d.get("arquivo", "R:\\x.xlsx")

    def salvar(self):
        self.d["feito"].append("salvar")
        return self.d.get("salva", True)


@pytest.fixture
def rotina(tmp_path, monkeypatch):
    monkeypatch.setenv("PIKO_PASTA", str(tmp_path))
    monkeypatch.setattr(modulo, "PRAZO_DO_EXCEL", 0.3)
    dados = {"feito": [], "trechos": [(3, 5), (9, 9)], "pode": threading.Event(), "sim": True, "cartoes": []}
    dados["pode"].set()

    def autorizar(titulo, detalhes, *_):
        dados["cartoes"].append((titulo, dict(detalhes)))
        if "no_cartao" in dados:
            dados["no_cartao"]()
        return dados["sim"]

    f = Ferramentas(object(), autorizar)
    f.excel = lambda: ExcelFalso(dados)
    dados["f"] = f

    def usar(nome, **args):
        saida, erro = f.usar(nome, args)
        return json.loads(saida), erro

    return usar, dados


def test_ler_outra_aba_nao_repete_a_lista_de_abas(rotina):
    usar, d = rotina
    assert "abas" not in usar("excel_ler", intervalo="ultimas", aba="BASE")[0]["conteudo_da_tela"]
    assert "abas" in usar("excel_ler", intervalo="A1", aba="")[0]["conteudo_da_tela"]
    assert not usar("excel_ler", intervalo="A1")[1]  # quem ainda não conhece o campo novo continua servindo


def test_copiar_so_pergunta_se_ja_ha_algo_la(rotina):
    usar, d = rotina
    pedido = {"aba": "ETL", "intervalo": "A2:X701", "para_aba": "BASE", "celula": "A500"}
    assert usar("excel_copiar", **pedido)[0]["linhas"] == 700 and not d["cartoes"]
    d["ocupadas"], d["sim"], d["feito"] = 90, False, []
    saida, erro = usar("excel_copiar", **pedido)
    assert erro and "não autorizou" in saida["erro"] and "90" in d["cartoes"][0][0]
    assert not [x for x in d["feito"] if x[0] == "copiar"]


def test_achar_diz_onde_sem_trazer_os_dados(rotina):
    usar, d = rotina
    pedido = {"aba": "BASE", "coluna": "DATA_EMISSAO", "valor": "21/12/2026"}
    saida, erro = usar("excel_achar", **pedido)
    assert not erro and (saida["linhas"], saida["primeira"], saida["ultima"]) == (4, 3, 9)
    assert saida["trechos"] == "3 a 5, 9" and "aviso" in saida and not d["cartoes"]
    d["trechos"] = [(7, 9)]
    assert "aviso" not in usar("excel_achar", **pedido)[0]
    d["trechos"] = [(n, n) for n in range(1, 60, 2)]
    assert usar("excel_achar", **pedido)[0]["trechos"].endswith("39 e mais 10 trechos")
    d["trechos"] = []
    assert usar("excel_achar", **pedido)[0]["linhas"] == 0


def test_trazer_cola_o_arquivo_inteiro_sem_passar_pela_conversa(rotina, tmp_path):
    usar, d = rotina
    from piko.planilha import ler_planilha

    arquivo = tmp_path / "pedidos.csv"
    arquivo.write_text("LIQ;Nota;Cliente\n101672;374517-002;Água & Cia\n101673;374518-002;\n", encoding="utf-8")
    d["f"].planilhas["p1"] = ler_planilha(str(arquivo))
    saida, erro = usar("excel_trazer", planilha="p1", aba="DE PARA", celula="A500")
    assert not erro and saida["linhas"] == 2 and saida["colado_em"] == "A500:C501"
    linhas = [["101672", "374517-002", "Água & Cia"], ["101673", "374518-002", ""]]
    assert ("acrescentar", "A500", linhas) in d["feito"]
    assert usar("excel_trazer", planilha="p9", aba="", celula="A1")[1]
    d["ocupadas"], d["sim"], d["feito"] = 3, False, []
    assert usar("excel_trazer", planilha="p1", aba="DE PARA", celula="A2")[1] and d["cartoes"]
    assert not [x for x in d["feito"] if x[0] == "acrescentar"]


def test_se_a_pessoa_troca_de_aba_com_o_cartao_aberto_vale_a_do_cartao(rotina):
    usar, d = rotina
    d["ocupadas"] = 5
    usar("excel_copiar", aba="", intervalo="A1:B2", para_aba="", celula="C1")
    assert "BASE" in d["cartoes"][0][1]["Para"] and d["feito"][-1] == ("copiar", "A1:B2", "BASE", "C1")
    assert d["feito"][-2] == ("aba", "BASE")


def test_apagar_linhas_sempre_pergunta_e_confere_de_novo(rotina):
    usar, d = rotina
    pedido = {"aba": "BASE", "coluna": "DATA REAL", "valor": "23/12/2026"}
    saida, erro = usar("excel_apagar_linhas", **pedido)
    titulo, detalhes = d["cartoes"][0]
    assert not erro and saida["apagadas"] == 4 and "Excluir 4" in titulo and detalhes["Linhas"] == "3 a 5, 9"
    d["trechos"], d["sobra"] = [(3, 5), (9, 9)], [(3, 3)]
    assert "1 de 4 linhas continuam" in usar("excel_apagar_linhas", **pedido)[0]["erro"]
    d["trechos"], d["sobra"] = [(3, 5), (9, 9)], []
    d["feito"].clear()
    d["sim"] = False
    assert usar("excel_apagar_linhas", **pedido)[1]
    d["sim"], d["no_cartao"] = True, lambda: d.update(trechos=[(1, 2)])
    assert "mudou" in usar("excel_apagar_linhas", **pedido)[0]["erro"]
    assert not [x for x in d["feito"] if x[0] == "apagar"]
    d["trechos"] = []
    assert usar("excel_apagar_linhas", **pedido)[0]["apagadas"] == 0


def test_colagem_pesada_nao_segura_a_conversa(rotina):
    usar, d = rotina
    d["pode"].clear()
    d["espera"] = True
    pedido = {"aba": "ETL", "intervalo": "A2:X701", "para_aba": "BASE", "celula": "A500"}
    saida, erro = usar("excel_copiar", **pedido)
    assert not erro and saida["situacao"] == "continua" and saida["agora"] == "excel_andamento"
    d["pode"].set()
    assert usar("excel_andamento")[0]["linhas"] == 700


def test_atualizacao_longa_continua_e_avisa_quando_termina(rotina):
    usar, d = rotina
    d["pode"].clear()
    saida, erro = usar("excel_atualizar", aba="PERFORMANCE GERAL")
    assert not erro and saida["situacao"] == "continua"
    for nome, args in (("excel_salvar", {}), ("excel_calculo", {"modo": "manual"}), ("excel_atualizar", {"aba": ""})):
        saida, erro = usar(nome, **args)
        assert erro and "excel_andamento" in saida["erro"], nome
    assert not d["cartoes"] and "salvar" not in d["feito"]
    d["pode"].set()
    saida, erro = usar("excel_andamento")
    assert not erro and saida["situacao"] == "terminou" and saida["tabelas_atualizadas"] == 1
    assert usar("excel_andamento")[0]["situacao"] == "nada em andamento"
    d["tabelas"] = 0
    assert "não tem tabela" in usar("excel_atualizar", aba="X")[0]["erro"]


def test_salvar_sempre_pergunta_e_so_diz_que_salvou_se_salvou(rotina):
    usar, d = rotina
    assert usar("excel_salvar")[0]["salvo"] == "R:\\x.xlsx" and d["cartoes"][0][1]["Arquivo"] == "R:\\x.xlsx"
    d["salva"] = False
    saida, erro = usar("excel_salvar")
    assert erro and "não confirmou" in saida["erro"]
    d["feito"].clear()
    d["no_cartao"] = lambda: d.update(arquivo="R:\\outra.xlsx")
    assert "mudou" in usar("excel_salvar")[0]["erro"]
    d["sim"] = False
    assert usar("excel_salvar")[1] and "salvar" not in d["feito"]


def test_as_novas_nao_sao_estritas_e_so_a_espera_e_livre():
    novas = {e["name"]: e for e in ESQUEMAS if e["name"].startswith("excel_")}
    assert {"excel_andamento", "excel_achar"} <= SO_OLHAM and not {
        "excel_salvar",
        "excel_apagar_linhas",
        "excel_copiar",
    } & SO_OLHAM
    assert not any(novas[n].get("strict") for n in ("excel_salvar", "excel_copiar", "excel_atualizar"))
