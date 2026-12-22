"""Nota fiscal eletrônica em XML (NF-e e NFC-e): lê tudo aqui no computador, sem IA e sem errar conta."""

from __future__ import annotations

import datetime as dt
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree

NS = "{http://www.portalfiscal.inf.br/nfe}"
MAX_XML = 20 * 1024 * 1024
MAX_NOTAS = 5000


@dataclass(frozen=True)
class ItemDaNota:
    codigo: str
    descricao: str
    ncm: str
    cfop: str
    unidade: str
    quantidade: Decimal
    unitario: Decimal
    total: Decimal


@dataclass(frozen=True)
class Nota:
    chave: str
    numero: str
    serie: str
    data: dt.date | None
    natureza: str
    emitente: str
    cnpj: str
    destinatario: str
    documento: str
    valor: Decimal
    itens: list[ItemDaNota] = field(default_factory=list)
    vencimentos: list[tuple[dt.date, Decimal]] = field(default_factory=list)


@dataclass
class Resumo:
    notas: list[Nota] = field(default_factory=list)
    repetidas: int = 0
    canceladas: int = 0
    outros: int = 0  # XML que não é nota
    ilegiveis: int = 0  # arquivo que o Windows não deixou abrir

    @property
    def total(self) -> Decimal:
        return sum((n.valor for n in self.notas), Decimal())


def _t(no, caminho: str) -> str:
    achado = no.find("/".join(NS + p for p in caminho.split("/"))) if no is not None else None
    return (achado.text or "").strip() if achado is not None else ""


def _n(no, caminho: str) -> Decimal:
    try:
        return Decimal(_t(no, caminho) or "0")
    except InvalidOperation:
        return Decimal()


def _d(texto: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(texto[:10])
    except ValueError:
        return None


def ler_nota(bruto: bytes) -> Nota | None:
    """None quando o XML não é de nota fiscal."""
    raiz = _raiz(bruto)
    inf = raiz if raiz is not None and raiz.tag == f"{NS}infNFe" else None
    if inf is None and raiz is not None:
        inf = next(raiz.iter(f"{NS}infNFe"), None)
    if inf is None:
        return None
    itens = [
        ItemDaNota(
            _t(p, "cProd"), _t(p, "xProd"), _t(p, "NCM"), _t(p, "CFOP"), _t(p, "uCom"),
            _n(p, "qCom"), _n(p, "vUnCom"), _n(p, "vProd"),
        )
        for p in inf.iter(f"{NS}prod")
    ]  # fmt: skip
    parcelas = [(_d(_t(d, "dVenc")), _n(d, "vDup")) for d in inf.iter(f"{NS}dup")]
    return Nota(
        chave=(inf.get("Id") or "").removeprefix("NFe"),
        numero=_t(inf, "ide/nNF"),
        serie=_t(inf, "ide/serie"),
        data=_d(_t(inf, "ide/dhEmi") or _t(inf, "ide/dEmi")),
        natureza=_t(inf, "ide/natOp"),
        emitente=_t(inf, "emit/xNome"),
        cnpj=_documento(_t(inf, "emit/CNPJ") or _t(inf, "emit/CPF")),
        destinatario=_t(inf, "dest/xNome"),
        documento=_documento(_t(inf, "dest/CNPJ") or _t(inf, "dest/CPF")),
        valor=_n(inf, "total/ICMSTot/vNF"),
        itens=itens,
        vencimentos=[(d, v) for d, v in parcelas if d],
    )


def _raiz(bruto: bytes):
    try:
        return ElementTree.fromstring(bruto)
    except ElementTree.ParseError:
        return None


def _cancelada(bruto: bytes) -> str:
    """A chave da nota, quando o XML é o evento que a cancelou."""
    raiz = _raiz(bruto)
    for evento in raiz.iter(f"{NS}infEvento") if raiz is not None else ():
        if _t(evento, "tpEvento") in ("110111", "110112"):
            return _t(evento, "chNFe")
    return ""


def _documento(n: str) -> str:
    if len(n) == 14:
        return f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}"
    return f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}" if len(n) == 11 else n


def _arquivos(lugar: Path) -> Iterator[bytes | None]:
    """Os XML de uma pasta, com as de dentro, ou de um .zip como os que o contador manda. None: não deu para abrir."""
    if lugar.is_file() and lugar.suffix.lower() == ".zip":
        try:
            with zipfile.ZipFile(lugar) as pacote:
                for item in pacote.infolist():
                    if item.filename.lower().endswith(".xml") and item.file_size <= MAX_XML:
                        yield pacote.read(item)
        except (zipfile.BadZipFile, RuntimeError):
            raise ValueError("o .zip está com defeito ou tem senha") from None
        return
    if lugar == Path(lugar.anchor):
        raise ValueError("escolha uma pasta, não o disco inteiro")
    for caminho in sorted([lugar] if lugar.is_file() else lugar.rglob("*.xml")):
        try:
            if caminho.stat().st_size <= MAX_XML:
                yield caminho.read_bytes()
        except OSError:
            yield None


def ler_todas(lugar: Path) -> Resumo:
    resumo, vistas, canceladas = Resumo(), set(), set()
    for bruto in _arquivos(lugar):
        if bruto is None:
            resumo.ilegiveis += 1
        elif chave := _cancelada(bruto):
            canceladas.add(chave)
        elif not (nota := ler_nota(bruto)):
            resumo.outros += 1
        elif nota.chave and nota.chave in vistas:
            resumo.repetidas += 1
        else:
            if len(resumo.notas) == MAX_NOTAS:  # parar aqui daria um total errado sem ninguém perceber
                raise ValueError(f"são mais de {MAX_NOTAS} notas. Separe em pastas, por mês")
            vistas.add(nota.chave)
            resumo.notas.append(nota)
    ficam = [n for n in resumo.notas if n.chave not in canceladas]
    resumo.canceladas, resumo.notas = len(resumo.notas) - len(ficam), ficam
    resumo.notas.sort(key=lambda n: (n.data or dt.date.min, n.emitente, n.numero.zfill(12)))
    return resumo


def tabela(resumo: Resumo, por_item: bool) -> tuple[list[str], list[list]]:
    if por_item:
        colunas = [
            "Data", "Nota", "Emitente", "Código", "Produto", "NCM", "CFOP", "Unidade", "Quantidade",
            "Preço unitário", "Valor total",
        ]  # fmt: skip
        return colunas, [
            [n.data, n.numero, n.emitente, i.codigo, i.descricao, i.ncm, i.cfop, i.unidade, i.quantidade, i.unitario,
             i.total]
            for n in resumo.notas
            for i in n.itens
        ]  # fmt: skip
    colunas = [
        "Data", "Nota", "Série", "Emitente", "CNPJ do emitente", "Destinatário", "CNPJ ou CPF", "Natureza",
        "Valor da nota", "Vencimentos", "Chave",
    ]  # fmt: skip
    return colunas, [
        [n.data, n.numero, n.serie, n.emitente, n.cnpj, n.destinatario, n.documento, n.natureza, n.valor,
         "; ".join(f"{d:%d/%m/%Y} {_reais(v)}" for d, v in n.vencimentos), n.chave]
        for n in resumo.notas
    ]  # fmt: skip


def _reais(v: Decimal) -> str:
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def descrever(n: Nota) -> str:
    """A nota em texto, para a pessoa perguntar sobre ela."""
    linhas = [
        f"Nota fiscal {n.numero}, série {n.serie}, de {n.data:%d/%m/%Y}" if n.data else f"Nota fiscal {n.numero}",
        f"Natureza: {n.natureza}",
        f"Emitente: {n.emitente}, {n.cnpj}",
        f"Destinatário: {n.destinatario}, {n.documento}",
        f"Valor da nota: {_reais(n.valor)}",
        *(f"Vence em {d:%d/%m/%Y}: {_reais(v)}" for d, v in n.vencimentos),
        "Itens (código | produto | quantidade | unitário | total):",
        *(
            f"{i.codigo} | {i.descricao} | {i.quantidade.normalize():f} {i.unidade} | {_reais(i.unitario)} | "
            f"{_reais(i.total)}"
            for i in n.itens
        ),
    ]
    return "\n".join(linhas)
