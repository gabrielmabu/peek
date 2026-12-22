"""Procurar e arrumar arquivos numa pasta de mentira."""

import json
import os
import time

import pytest

from piqui import arquivos
from piqui.arquivos import (
    ArquivoRecusado,
    conferir_origem,
    desfazer,
    listar,
    mover,
    nome_valido,
    pasta_pelo_nome,
    pasta_valida,
    procurar,
)


@pytest.fixture
def casa(tmp_path, monkeypatch):
    monkeypatch.setattr(arquivos, "PULAR", arquivos.PULAR - {"appdata"})  # no Windows, a pasta dos testes fica lá
    conteudo = {
        "Documentos/Contratos/Contrato Crystal 2026.pdf": 5,
        "Documentos/Contratos/Contrato antigo.pdf": 400,
        "Documentos/Vendas/novembro.xlsx": 20,
        "Documentos/Vendas/Vendas por vendedor.xlsx": 2,
        "Documentos/~$Vendas por vendedor.xlsx": 0,
        "Downloads/boleto.pdf": 1,
        "Downloads/Orçamentos fornecedor.docx": 3,
        "Downloads/foto praia.jpg": 9,
        "Downloads/node_modules/vendas/index.js": 1,
        "Downloads/.oculto/vendas.xlsx": 1,
    }
    for nome, dias in conteudo.items():
        arquivo = tmp_path / nome
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(nome, encoding="utf-8")
        quando = time.time() - dias * 86400
        os.utime(arquivo, (quando, quando))
    return tmp_path


def nomes(achados):
    return [a.caminho.name for a in achados]


@pytest.mark.parametrize(
    ("palavras", "tipo", "esperado"),
    [
        ("o contrato da Crystal", "qualquer", ["Contrato Crystal 2026.pdf"]),
        ("contrato cristal", "pdf", ["Contrato Crystal 2026.pdf"]),  # a transcrição erra o nome
        ("orcamento", "qualquer", ["Orçamentos fornecedor.docx"]),
        ("vendas de novembro", "planilha", ["novembro.xlsx"]),  # uma palavra é da pasta
        ("vendas", "planilha", ["Vendas por vendedor.xlsx", "novembro.xlsx"]),
        ("", "pdf", ["boleto.pdf", "Contrato Crystal 2026.pdf", "Contrato antigo.pdf"]),  # do mais novo para o antigo
        ("contratos", "pasta", ["Contratos"]),
        ("nada disso existe", "qualquer", []),
    ],
)
def test_acha_pelo_jeito_que_a_pessoa_fala(casa, palavras, tipo, esperado):
    achados, faltaram = procurar([casa], palavras, tipo)
    assert not faltaram and nomes(achados) == esperado


def test_data_prazo_e_pasta_repetida(casa):
    semana = time.time() - 7 * 86400
    assert nomes(procurar([casa], "", "pdf", desde=semana)[0]) == ["boleto.pdf", "Contrato Crystal 2026.pdf"]
    assert nomes(procurar([casa, casa / "Downloads"], "boleto")[0]) == ["boleto.pdf"]
    assert procurar([casa], "boleto", prazo=-1) == ([], [casa])
    assert procurar([casa], "boleto", parou=lambda: True)[1] == [casa]


def test_disco_lento_nao_atrasa_quando_ja_achou(casa, monkeypatch):
    relogio = [0.0]
    monkeypatch.setattr(arquivos.time, "monotonic", lambda: relogio[0])
    lento, entradas = casa / "Documentos", arquivos._entradas

    def devagar(pasta):
        relogio[0] += 3 if pasta.is_relative_to(lento) else 0.01
        return entradas(pasta)

    monkeypatch.setattr(arquivos, "_entradas", devagar)
    achados, faltaram = procurar([casa / "Downloads", lento], "boleto")
    assert nomes(achados) == ["boleto.pdf"] and faltaram == [lento] and relogio[0] < 4
    relogio[0] = 0
    achados, faltaram = procurar([casa / "Downloads", lento], "contrato crystal", prazo=60)
    assert nomes(achados) == ["Contrato Crystal 2026.pdf"] and not faltaram  # sem nada bom antes, olha tudo


def test_unidade_desligada_fica_de_fora(casa, monkeypatch):
    def existe(caminho):
        if caminho.name == "Z":
            time.sleep(1)
        return caminho.name != "A"

    monkeypatch.setattr(arquivos, "_existe", existe)
    pastas = {"Downloads": casa, "Unidade Z:": casa / "Z", "Unidade A:": casa / "A"}
    assert arquivos._que_respondem(pastas, 0.2) == {"Downloads": casa}


def test_arquivo_preso_nao_vira_dois(casa, monkeypatch):
    foto, destino = casa / "Downloads" / "foto praia.jpg", casa / "Downloads" / "nova.jpg"

    def rename(erro):
        def falhar(*_):
            raise erro

        return falhar

    monkeypatch.setattr(arquivos.os, "rename", rename(PermissionError(13, "em uso")))
    with pytest.raises(PermissionError):
        arquivos._levar(foto, destino)
    assert foto.exists() and not destino.exists()
    monkeypatch.setattr(arquivos.os, "rename", rename(OSError(18, "outro disco")))
    unlink = os.unlink
    monkeypatch.setattr(
        arquivos.os, "unlink", lambda p: rename(PermissionError(13, "em uso"))() if p == foto else unlink(p)
    )
    with pytest.raises(PermissionError):
        arquivos._levar(foto, destino)
    assert foto.exists() and not destino.exists()
    monkeypatch.setattr(arquivos.os, "unlink", unlink)
    arquivos._levar(foto, destino)
    assert destino.exists() and not foto.exists()


def test_lista_a_pasta_com_as_pastas_primeiro(casa):
    (casa / "Downloads" / "Notas").mkdir()
    lista = listar(casa / "Downloads")
    assert [a.caminho.name for a in lista if a.pasta] == ["node_modules", "Notas"]
    assert nomes(lista)[2:] == ["boleto.pdf", "Orçamentos fornecedor.docx", "foto praia.jpg"]
    assert listar(casa / "não existe") == []


def test_pasta_pelo_nome_falado(casa):
    pastas = {"Área de Trabalho": casa / "Desktop", "Downloads": casa / "Downloads", "Unidade Z:": casa}
    assert pasta_pelo_nome("downloads", pastas) == casa / "Downloads"
    assert pasta_pelo_nome("Desktop", pastas) == casa / "Desktop" and pasta_pelo_nome("z:", pastas) == casa
    assert pasta_pelo_nome(str(casa / "Documentos"), pastas) == casa / "Documentos"
    assert pasta_pelo_nome("inventada", pastas) is None
    (casa / "ProgramData").mkdir()
    assert pasta_pelo_nome(str(casa / "ProgramData"), pastas) is None  # pasta de programa


@pytest.mark.parametrize("rede", [r"\\servidor\pasta", "//servidor/pasta", r"\/servidor/pasta", r"  \\10.0.0.9\c$"])
def test_nao_encosta_em_endereco_de_rede(rede, monkeypatch):
    # O Windows manda a identificação da pessoa ao servidor já na primeira olhada.
    monkeypatch.setattr(arquivos, "_existe", lambda _: pytest.fail("olhou a rede"))
    assert pasta_pelo_nome(rede, {}) is None


def test_move_sem_gravar_por_cima_e_desfaz(casa, tmp_path):
    diario, baixados = tmp_path / "diario.jsonl", casa / "Downloads"
    (baixados / "PDFs").mkdir()
    (baixados / "PDFs" / "boleto.pdf").write_text("outro", encoding="utf-8")
    antes = sorted(p.relative_to(casa) for p in casa.rglob("*"))
    plano = [
        (baixados / "boleto.pdf", baixados / "PDFs" / "boleto.pdf"),
        (baixados / "foto praia.jpg", baixados / "Fotos" / "2026" / "praia.jpg"),
        (baixados / "sumiu.txt", baixados / "Textos" / "sumiu.txt"),
    ]
    quantos, problemas = mover(plano, diario)
    assert quantos == 2 and problemas and "sumiu.txt" in problemas[0]
    assert (baixados / "PDFs" / "boleto.pdf").read_text(encoding="utf-8") == "outro"
    assert (baixados / "PDFs" / "boleto (2).pdf").exists() and (baixados / "Fotos" / "2026" / "praia.jpg").exists()
    assert desfazer(diario) == (2, [])
    assert sorted(p.relative_to(casa) for p in casa.rglob("*") if p != diario) == antes
    with pytest.raises(ArquivoRecusado, match="não há"):
        desfazer(diario)


def test_desfazer_nao_grava_por_cima_do_que_chegou_depois(casa, tmp_path):
    diario, boleto = tmp_path / "diario.jsonl", casa / "Downloads" / "boleto.pdf"
    mover([(boleto, boleto.parent / "PDFs" / "boleto.pdf")], diario)
    boleto.write_text("novo", encoding="utf-8")
    voltaram, problemas = desfazer(diario)
    assert voltaram == 0 and "já há outro" in problemas[0] and boleto.read_text(encoding="utf-8") == "novo"
    assert (boleto.parent / "PDFs" / "boleto.pdf").exists()


def test_renomear_so_a_caixa_da_letra(casa, tmp_path):
    boleto = casa / "Downloads" / "boleto.pdf"
    assert mover([(boleto, boleto.with_name("Boleto.pdf"))], tmp_path / "d.jsonl") == (1, [])
    assert "Boleto.pdf" in os.listdir(boleto.parent)
    assert len(json.loads((tmp_path / "d.jsonl").read_text(encoding="utf-8"))["mudancas"]) == 1


def test_nomes_que_o_windows_nao_aceita(casa):
    foto = casa / "Downloads" / "foto praia.jpg"
    assert nome_valido("Praia 2026", foto) == "Praia 2026.jpg" and nome_valido("a.JPG", foto) == "a.JPG"
    assert nome_valido("relatorio.exe", foto) == "relatorio.exe.jpg"  # o tipo do arquivo não muda
    for ruim in ("", "a/b", "../x", "CON", "a:b", "x?"):
        with pytest.raises(ArquivoRecusado):
            nome_valido(ruim, foto)
    assert pasta_valida("Notas/2026", foto.parent) == foto.parent / "Notas" / "2026"
    for ruim in ("", "..", "a/../b", "C:\\Windows", "a/b/c/d/e"):
        with pytest.raises(ArquivoRecusado):
            pasta_valida(ruim, foto.parent)


def test_nao_mexe_em_certificado_nem_em_programa(casa):
    certificado = casa / "Documentos" / "empresa.pfx"
    certificado.write_text("x", encoding="utf-8")
    for ruim in (certificado, casa / "Downloads/node_modules/vendas/index.js", casa / "nada.txt"):
        with pytest.raises(ArquivoRecusado):
            conferir_origem(ruim)
    conferir_origem(casa / "Downloads" / "boleto.pdf")
