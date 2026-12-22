import json

import openpyxl
import pytest
from test_assistente import MaoFalsa

from piqui.assistente.ferramentas import Ferramentas
from piqui.planilha import PlanilhaInvalida
from piqui.relatorio import criar


@pytest.fixture(autouse=True)
def pasta(tmp_path, monkeypatch):
    monkeypatch.setenv("PIQUI_PASTA", str(tmp_path))
    monkeypatch.setenv("PIQUI_RELATORIOS", str(tmp_path / "saida"))
    monkeypatch.setattr("piqui.assistente.ferramentas.abrir_arquivo", lambda _: True)


def test_relatorio_por_cliente(tmp_path):
    origem = tmp_path / "vendas.csv"
    origem.write_text("Cliente;Valor\nA;1.000,50\nB;200\nA;99,50\nB;erro\n", encoding="cp1252")
    f = Ferramentas(MaoFalsa(), lambda *_: False, lambda: str(origem))
    visto = json.loads(f.usar("ver_planilha", {})[0])
    assert visto["linhas"] == 4
    pedido = {
        "planilha": "p1",
        "titulo": "Vendas por cliente",
        "agrupar_por": ["cliente"],
        "calculos": [{"coluna": "Valor", "operacao": "soma"}, {"coluna": "Valor", "operacao": "contagem"}],
    }
    texto, erro = f.usar("resumir_planilha", pedido)
    saida = json.loads(texto)
    assert not erro and "5" in saida["avisos"][0]
    folha = openpyxl.load_workbook(saida["arquivo"]).active
    linhas = [[c.value for c in x] for x in folha.iter_rows()]
    assert linhas[0] == ["Cliente", "Total de Valor", "Quantidade de Valor"]
    assert linhas[1:3] == [["A", 1100, 2], ["B", 200, 2]]
    assert linhas[3] == ["Total", "=SUM(B2:B3)", "=SUM(C2:C3)"]
    assert f.usar("resumir_planilha", {**pedido, "agrupar_por": ["inventada"]})[1]


def test_planilha_nova_nao_sobrescreve_nem_vira_formula():
    a = criar("Lista: 1/2", ["Código", "Preço", "Nota"], [["007", "12,50", "=1+1"]], converter=True)
    b = criar("Lista: 1/2", ["Código", "Preço", "Nota"], [["8", "1.234", "x"]], converter=True)
    assert a != b
    linha = list(openpyxl.load_workbook(a).active.iter_rows(min_row=2))[0]
    assert [c.value for c in linha] == ["007", 12.5, "=1+1"] and linha[2].data_type != "f"
    with pytest.raises(PlanilhaInvalida):
        criar("x", ["a", "b"], [["só um"]])
