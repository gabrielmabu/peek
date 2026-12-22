"""Ler PDF, Word, slides, planilha, imagem e nota fiscal."""

import base64
import datetime as dt
import io
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from piqui import documento, notas, relatorio
from piqui.documento import DocumentoIlegivel, ler

NFE = """<?xml version="1.0" encoding="UTF-8"?>
<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe" versao="4.00"><NFe><infNFe Id="NFe{chave}" versao="4.00">
<ide><natOp>Venda</natOp><mod>55</mod><serie>1</serie><nNF>{numero}</nNF><dhEmi>2026-12-{dia:02}T09:10:00-03:00</dhEmi></ide>
<emit><CNPJ>12345678000195</CNPJ><xNome>Distribuidora Água Boa</xNome></emit>
<dest><CPF>12345678909</CPF><xNome>Mercado São João</xNome></dest>
<det nItem="1"><prod><cProd>007</cProd><xProd>Água 20L</xProd><NCM>22011000</NCM><CFOP>5102</CFOP><uCom>UN</uCom>
<qCom>50.0000</qCom><vUnCom>12.5000000000</vUnCom><vProd>625.00</vProd></prod></det>
<det nItem="2"><prod><cProd>12</cProd><xProd>Copo</xProd><NCM>39241000</NCM><CFOP>5102</CFOP><uCom>CX</uCom>
<qCom>2.0000</qCom><vUnCom>30.0000000000</vUnCom><vProd>60.00</vProd></prod></det>
<total><ICMSTot><vProd>685.00</vProd><vNF>685.00</vNF></ICMSTot></total>
<cobr><dup><nDup>001</nDup><dVenc>2027-01-10</dVenc><vDup>685.00</vDup></dup></cobr>
</infNFe></NFe><protNFe><infProt><cStat>100</cStat></infProt></protNFe></nfeProc>"""
CANCELOU = """<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe"><evento><infEvento><chNFe>{chave}</chNFe>
<tpEvento>110111</tpEvento></infEvento></evento></procEventoNFe>"""


def nfe(numero, dia=5):
    return NFE.format(chave=str(numero).zfill(44), numero=numero, dia=dia).encode()


def pdf_de_texto(*paginas):
    """Um PDF pequeno, escrito à mão, com uma linha de texto por página."""
    corpos = [f"BT /F1 12 Tf 40 700 Td ({t}) Tj ET".encode("latin-1") for t in paginas]
    filhos = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(paginas)))
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{filhos}] /Count {len(paginas)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, corpo in enumerate(corpos):
        recursos = f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R"
        objetos.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] {recursos} >>".encode())
        objetos.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(corpo), corpo))
    saida, lugares = bytearray(b"%PDF-1.4\n"), []
    for i, objeto in enumerate(objetos, 1):
        lugares.append(len(saida))
        saida += b"%d 0 obj\n%s\nendobj\n" % (i, objeto)
    inicio = len(saida)
    saida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    saida += b"".join(b"%010d 00000 n \n" % x for x in lugares)
    saida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objetos) + 1, inicio)
    return bytes(saida)


def test_pdf_com_texto_em_partes(tmp_path, monkeypatch):
    arquivo = tmp_path / "contrato.pdf"
    arquivo.write_bytes(pdf_de_texto("Contrato de fornecimento de água", "Cláusula segunda: prazo de um ano"))
    lido = ler(arquivo)
    assert "fornecimento de água" in lido.texto and "Cláusula segunda" in lido.texto
    assert (lido.proxima, lido.total, lido.imagem) == (0, 2, "")
    monkeypatch.setattr(documento, "MAX_TEXTO", 40)
    primeira = ler(arquivo)
    assert primeira.proxima == 2 and "Cláusula" not in primeira.texto and "prazo" in ler(arquivo, 2).texto
    with pytest.raises(DocumentoIlegivel, match="2 página"):
        ler(arquivo, 3)


def test_pdf_digitalizado_e_foto_viram_imagem(tmp_path):
    from PIL import Image

    Image.new("RGB", (3000, 1000), "white").save(tmp_path / "recibo.pdf")
    Image.new("RGBA", (3000, 1000), "white").save(tmp_path / "foto.png")
    for nome in ("recibo.pdf", "foto.png"):
        lido = ler(tmp_path / nome)
        assert lido.texto == "" and max(Image.open(io.BytesIO(base64.b64decode(lido.imagem))).size) == documento.LADO
    (tmp_path / "ruim.pdf").write_bytes(b"isto nao e um pdf")
    (tmp_path / "ruim.jpg").write_bytes(b"nem uma foto")
    for nome in ("ruim.pdf", "ruim.jpg"):
        with pytest.raises(DocumentoIlegivel):
            ler(tmp_path / nome)


def test_word_slides_planilha_e_texto(tmp_path):
    w, a = 'xmlns:w="' + documento.W[1:-1] + '"', 'xmlns:a="' + documento.A[1:-1] + '"'
    celula = "<w:tc><w:p><w:r><w:t>{}</w:t></w:r></w:p></w:tc>"
    corpo = "<w:p><w:r><w:t>Proposta </w:t></w:r><w:r><w:t>comercial</w:t></w:r></w:p>"
    corpo += f"<w:tbl><w:tr>{celula.format('Água')}{celula.format('12,50')}</w:tr></w:tbl>"
    with zipfile.ZipFile(tmp_path / "p.docx", "w") as z:
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{corpo}</w:body></w:document>")
    assert ler(tmp_path / "p.docx").texto == "Proposta comercial\nÁgua | 12,50"
    with zipfile.ZipFile(tmp_path / "p.pptx", "w") as z:
        for n in (10, 2):
            z.writestr(f"ppt/slides/slide{n}.xml", f"<s {a}><a:p><a:r><a:t>Slide {n}</a:t></a:r></a:p></s>")
    assert ler(tmp_path / "p.pptx").texto == "[slide 1]\nSlide 2\n\n[slide 2]\nSlide 10"
    openpyxl = pytest.importorskip("openpyxl")
    livro = openpyxl.Workbook()
    livro.active.append(["Mês", "Total"])
    livro.active.append(["Nov", 12.5])
    livro.save(tmp_path / "v.xlsx")
    assert ler(tmp_path / "v.xlsx").texto == "[aba Sheet]\nMês\tTotal\nNov\t12.5"
    (tmp_path / "antigo.txt").write_bytes("Relação de preços".encode("cp1252"))
    assert ler(tmp_path / "antigo.txt").texto == "Relação de preços"
    (tmp_path / "p.docx").write_bytes(b"PK quebrado")
    (tmp_path / "x.bin").write_bytes(b"\0\1\2")
    (tmp_path / "empresa.pfx").write_bytes(b"x")
    for nome in ("p.docx", "x.bin", "empresa.pfx"):
        with pytest.raises(DocumentoIlegivel):
            ler(tmp_path / nome)


def test_texto_comprido_vem_em_partes_sem_cortar_linha(tmp_path):
    arquivo = tmp_path / "log.txt"
    arquivo.write_text("\n".join(f"linha {i}" for i in range(4000)), encoding="utf-8")
    partes, parte = [], 1
    while parte:
        lido = ler(arquivo, parte)
        partes.append(lido.texto)
        parte = lido.proxima
    assert len(partes) == lido.total > 2 and "\n".join(partes).split("\n") == [f"linha {i}" for i in range(4000)]


def test_nota_fiscal_em_texto(tmp_path):
    (tmp_path / "nota.xml").write_bytes(nfe(1042))
    texto = ler(tmp_path / "nota.xml").texto
    for pedaco in ("1042", "05/12/2026", "12.345.678/0001-95", "123.456.789-09", "R$ 685,00", "10/01/2027"):
        assert pedaco in texto
    assert "007 | Água 20L | 50 UN | R$ 12,50 | R$ 625,00" in texto
    (tmp_path / "outro.xml").write_text("<config><a>1</a></config>", encoding="utf-8")
    assert ler(tmp_path / "outro.xml").texto == "<config><a>1</a></config>"


def test_pasta_de_notas_vira_planilha(tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    monkeypatch.setenv("PIQUI_RELATORIOS", str(tmp_path / "saida"))
    pasta = tmp_path / "notas"
    (pasta / "dezembro").mkdir(parents=True)
    for nome, bruto in {
        "b.xml": nfe(20, 9), "dezembro/a.xml": nfe(3, 2), "copia.xml": nfe(20, 9), "cancelada.xml": nfe(7),
        "evento.xml": CANCELOU.format(chave="7".zfill(44)).encode(), "config.xml": b"<a/>", "ruim.xml": b"<a",
    }.items():  # fmt: skip
        (pasta / nome).write_bytes(bruto)
    r = notas.ler_todas(pasta)
    assert [n.numero for n in r.notas] == ["3", "20"] and r.total == Decimal("1370.00")
    assert (r.repetidas, r.canceladas, r.outros) == (1, 1, 2)
    folha = openpyxl.load_workbook(relatorio.criar("Notas", *notas.tabela(r, False), total=True)).active
    assert [c.value for c in folha[2]][:4] == [dt.datetime(2026, 12, 2), "3", "1", "Distribuidora Água Boa"]
    assert folha["I2"].value == 685 and folha["I4"].value == "=SUM(I2:I3)" and folha["K2"].data_type == "s"
    colunas, linhas = notas.tabela(r, True)
    itens = openpyxl.load_workbook(relatorio.criar("Itens", colunas, linhas, total=True)).active
    assert len(linhas) == 4 and [itens.cell(6, x).value for x in (9, 10, 11)] == ["=SUM(I2:I5)", None, "=SUM(K2:K5)"]
    assert itens["D2"].value == "007"
    with zipfile.ZipFile(tmp_path / "contador.zip", "w") as z:
        z.writestr("x/nota.xml", nfe(99))
    assert [n.numero for n in notas.ler_todas(tmp_path / "contador.zip").notas] == ["99"]


def test_nenhuma_nota_some_calada(tmp_path, monkeypatch):
    """Um total menor do que o certo, sem aviso, é pior do que não ter total."""
    for n in range(4):
        (tmp_path / f"{n}.xml").write_bytes(nfe(n + 1))
    (tmp_path / "ruim.zip").write_bytes(b"nada")
    ler_bytes = Path.read_bytes

    def preso(caminho):
        if caminho.name == "2.xml":
            raise PermissionError("em uso")
        return ler_bytes(caminho)

    monkeypatch.setattr(Path, "read_bytes", preso)
    r = notas.ler_todas(tmp_path)
    assert len(r.notas) == 3 and r.ilegiveis == 1
    monkeypatch.setattr(notas, "MAX_NOTAS", 2)
    for lugar in (tmp_path, tmp_path / "ruim.zip", Path(tmp_path.anchor)):
        with pytest.raises(ValueError):
            notas.ler_todas(lugar)
