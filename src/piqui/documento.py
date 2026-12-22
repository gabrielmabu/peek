"""Lê o conteúdo de um arquivo aqui no computador: o texto quando há, uma imagem quando a página é digitalizada."""

from __future__ import annotations

import base64
import io
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from . import notas
from .arquivos import SEGREDOS, TIPOS

MAX_TEXTO = 12_000  # por vez
MAX_BYTES = 80 * 1024 * 1024
LADO = 1568  # maior lado da imagem que vai para a IA
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


class DocumentoIlegivel(Exception):
    pass


@dataclass(frozen=True)
class Lido:
    texto: str
    proxima: int = 0  # a parte seguinte, ou 0 quando acabou
    total: int = 1  # páginas ou partes
    imagem: str = ""  # JPEG em base64, quando não há texto


def ler(caminho: Path, parte: int = 1) -> Lido:
    extensao = caminho.suffix.lower()
    if extensao in SEGREDOS:
        raise DocumentoIlegivel("não leio certificado nem cofre de senha")
    if caminho.stat().st_size > MAX_BYTES:
        raise DocumentoIlegivel("o arquivo é grande demais para ler")
    if extensao == ".pdf":
        return _pdf(caminho, parte)
    if extensao in TIPOS["imagem"] - {".svg", ".heic"}:
        return _imagem(caminho)
    leitores = {".docx": _word, ".pptx": _slides, ".xlsx": _planilha, ".xlsm": _planilha, ".xml": _xml, ".zip": _zip}
    if extensao in leitores:
        try:
            return _fatiar(leitores[extensao](caminho), parte)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError):
            raise DocumentoIlegivel("o arquivo está com defeito ou tem senha") from None
    bruto = caminho.read_bytes()
    if b"\0" in bruto[:4000]:
        raise DocumentoIlegivel(f"não sei ler arquivo {extensao or 'desse tipo'}. Abra no programa dele")
    return _fatiar(_decodificar(bruto), parte)


def _decodificar(bruto: bytes) -> str:
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252", "replace")  # como os programas antigos salvam em português
    return texto.replace("\r\n", "\n")


def _fatiar(texto: str, parte: int) -> Lido:
    """Em partes que cabem na conversa, sem cortar uma linha ao meio."""
    partes, atual = [], ""
    for linha in texto.splitlines(keepends=True):
        for i in range(0, len(linha), MAX_TEXTO):  # linha gigante, como um XML sem quebra
            pedaco = linha[i : i + MAX_TEXTO]
            if atual and len(atual) + len(pedaco) > MAX_TEXTO:
                partes.append(atual)
                atual = ""
            atual += pedaco
    partes.append(atual)
    if not 1 <= parte <= len(partes):
        raise DocumentoIlegivel(f"o arquivo tem {len(partes)} parte(s)")
    return Lido(partes[parte - 1].strip(), parte + 1 if parte < len(partes) else 0, len(partes))


def _pdf(caminho: Path, parte: int) -> Lido:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(caminho.read_bytes())
    except pdfium.PdfiumError:
        raise DocumentoIlegivel("o PDF tem senha ou está com defeito") from None
    try:
        total, textos, n = len(pdf), [], parte
        if not 1 <= parte <= total:
            raise DocumentoIlegivel(f"o PDF tem {total} página(s)")
        while n <= total:
            pagina = pdf[n - 1]
            texto = pagina.get_textpage().get_text_bounded().strip()
            if len(re.sub(r"\W", "", texto)) < 15:  # digitalizada: só a imagem mostra o que está escrito
                if textos:
                    break
                imagem = pagina.render(scale=LADO / max(pagina.get_size())).to_pil()
                return Lido("", n + 1 if n < total else 0, total, _jpeg(imagem))
            if textos and sum(map(len, textos)) + len(texto) > MAX_TEXTO:
                break
            textos.append(f"[página {n}]\n{texto[:MAX_TEXTO]}")
            n += 1
        return Lido("\n\n".join(textos), n if n <= total else 0, total)
    finally:
        pdf.close()


def _imagem(caminho: Path) -> Lido:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(caminho) as aberta:
            return Lido("", imagem=_jpeg(ImageOps.exif_transpose(aberta)))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise DocumentoIlegivel("não consegui abrir essa imagem") from None


def _jpeg(imagem) -> str:
    imagem = imagem.convert("RGB")
    imagem.thumbnail((LADO, LADO))
    saida = io.BytesIO()
    imagem.save(saida, "JPEG", quality=85)
    return base64.b64encode(saida.getvalue()).decode()


def _do_zip(pacote: zipfile.ZipFile, nome: str) -> bytes:
    if pacote.getinfo(nome).file_size > MAX_BYTES:
        raise DocumentoIlegivel("o arquivo é grande demais para ler")
    return pacote.read(nome)


def _word(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as pacote:
        corpo = ElementTree.fromstring(_do_zip(pacote, "word/document.xml")).find(f"{W}body")
    linhas = []
    for bloco in corpo if corpo is not None else ():
        if bloco.tag == f"{W}tbl":
            for linha in bloco.iter(f"{W}tr"):
                linhas.append(" | ".join(_junta(celula, f"{W}t") for celula in linha.iter(f"{W}tc")))
        else:
            linhas.append(_junta(bloco, f"{W}t"))
    return "\n".join(linhas)


def _slides(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as pacote:
        nomes = [n for n in pacote.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
        nomes.sort(key=lambda n: int(re.sub(r"\D", "", n)))
        slides = [ElementTree.fromstring(_do_zip(pacote, n)) for n in nomes]
    paginas = ["\n".join(filter(None, (_junta(p, f"{A}t") for p in s.iter(f"{A}p")))) for s in slides]
    return "\n\n".join(f"[slide {i}]\n{t}" for i, t in enumerate(paginas, 1))


def _junta(no, marca: str) -> str:
    return "".join(t.text or "" for t in no.iter(marca)).strip()


def _planilha(caminho: Path) -> str:
    import openpyxl

    livro = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    try:
        partes = []
        for folha in livro.worksheets[:20]:
            linhas = []
            for linha in folha.iter_rows(max_row=2000, max_col=60, values_only=True):
                valores = ["" if v is None else str(v) for v in linha]
                if any(valores):
                    linhas.append("\t".join(valores).rstrip())
            partes.append(f"[aba {folha.title}]\n" + "\n".join(linhas))
        return "\n\n".join(partes)
    finally:
        livro.close()


def _xml(caminho: Path) -> str:
    bruto = caminho.read_bytes()
    nota = notas.ler_nota(bruto)
    return notas.descrever(nota) if nota else _decodificar(bruto)


def _zip(caminho: Path) -> str:
    with zipfile.ZipFile(caminho) as pacote:
        nomes = [i.filename for i in pacote.infolist() if not i.is_dir()]
    return f"Arquivo compactado com {len(nomes)} arquivo(s):\n" + "\n".join(nomes[:200])
