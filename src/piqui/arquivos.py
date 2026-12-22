"""Acha, lista e arruma arquivos nas pastas da pessoa.

Nada aqui apaga um arquivo nem grava por cima de outro. Toda mudança fica
anotada, para dar para desfazer.
"""

from __future__ import annotations

import contextlib
import errno
import json
import os
import re
import shutil
import sys
import threading
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path, PureWindowsPath

from .texto import normalizar

TIPOS = {
    "planilha": {".xlsx", ".xlsm", ".xls", ".xlsb", ".csv", ".ods"},
    "pdf": {".pdf"},
    "documento": {".docx", ".doc", ".odt", ".rtf", ".txt", ".md"},
    "apresentacao": {".pptx", ".ppsx", ".ppt", ".odp"},
    "imagem": {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".heic", ".tif", ".tiff", ".svg"},
    "video": {".mp4", ".mov", ".avi", ".mkv", ".wmv", ".webm"},
    "audio": {".mp3", ".wav", ".m4a", ".ogg", ".opus", ".flac", ".aac", ".wma"},
    "nota_fiscal_xml": {".xml"},
    "compactado": {".zip", ".rar", ".7z"},
}
# Pastas de sistema e de programa: a pessoa não guarda nada ali, e são milhões de arquivos.
PULAR = {
    "appdata", "windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "$windows.~bt",
    "system volume information", "node_modules", "__pycache__", "site-packages", "venv", "recovery", "perflogs",
}  # fmt: skip
SEGREDOS = {".pfx", ".p12", ".pem", ".key", ".ppk", ".kdbx", ".kdb", ".jks", ".ovpn", ".rdp"}
SOBRAM = set(
    "o a os as um uma de do da dos das em no na nos nas para pra pro com que e meu minha aquele aquela esse essa este "
    "esta arquivo arquivos pasta documento planilha pdf foto imagem".split()
)
PROIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
RESERVADOS = re.compile(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?")
ATALHO_DE_PASTA = (0xA000000C, 0xA0000003)  # link simbólico e junção: seguir poderia dar voltas sem fim


class ArquivoRecusado(Exception):
    pass


@dataclass(frozen=True)
class Achado:
    caminho: Path
    pasta: bool = False
    modificado: float = 0.0
    tamanho: int = 0
    acertos: int = 0  # quantas palavras do pedido ele tem, no nome ou na pasta
    pontos: float = 0.0


# --- onde procurar ---


def pastas_da_pessoa() -> dict[str, Path]:
    """Nome que a pessoa usa -> caminho. A empresa pode ter mudado essas pastas para o OneDrive ou para a rede."""
    casa = Path.home()
    padrao = {
        "Área de Trabalho": ("Desktop", casa / "Desktop"),
        "Documentos": ("Personal", casa / "Documents"),
        "Downloads": ("{374DE290-123F-4565-9164-39C4925E467B}", casa / "Downloads"),
        "Imagens": ("My Pictures", casa / "Pictures"),
        "Vídeos": ("My Video", casa / "Videos"),
        "Músicas": ("My Music", casa / "Music"),
    }
    pastas = {nome: caminho for nome, (_, caminho) in padrao.items()}
    if sys.platform == "win32":
        pastas |= _do_registro({nome: valor for nome, (valor, _) in padrao.items()})
    for variavel in ("OneDriveCommercial", "OneDrive"):
        if nuvem := os.environ.get(variavel):
            pastas.setdefault(Path(nuvem).name, Path(nuvem))
    if sys.platform == "win32":
        pastas |= _unidades()
    return _que_respondem(pastas)


def _que_respondem(pastas: dict[str, Path], espera: float = 1.5) -> dict[str, Path]:
    """Uma unidade de rede desligada prende o Windows por meio minuto. Quem não responde logo fica de fora."""
    vivas = set()

    def conferir(nome: str) -> None:
        if _existe(pastas[nome]):
            vivas.add(nome)

    fios = [threading.Thread(target=conferir, args=(nome,), daemon=True) for nome in pastas]
    limite = time.monotonic() + espera
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(max(0, limite - time.monotonic()))
    return {nome: caminho for nome, caminho in pastas.items() if nome in vivas}


def _existe(caminho: Path) -> bool:
    try:
        return caminho.is_dir()
    except OSError:
        return False


def _do_registro(valores: dict[str, str]) -> dict[str, Path]:
    import winreg

    achadas = {}
    lugar = r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, lugar) as chave:
        for nome, valor in valores.items():
            with contextlib.suppress(OSError):
                achadas[nome] = Path(os.path.expandvars(winreg.QueryValueEx(chave, valor)[0]))
    return achadas


def _unidades() -> dict[str, Path]:
    """Os outros discos e as pastas da rede, como Z:. O disco do Windows fica por último: é o maior."""
    import ctypes

    sistema = os.environ.get("SystemDrive", "C:").upper()
    letras = ctypes.windll.kernel32.GetLogicalDrives()
    achadas = {}
    for i in range(26):
        unidade = f"{chr(65 + i)}:"
        if letras >> i & 1 and unidade != sistema:
            tipo = ctypes.windll.kernel32.GetDriveTypeW(f"{unidade}\\")
            if tipo in (2, 3, 4):  # removível, disco e rede
                achadas[f"Unidade {unidade}"] = Path(f"{unidade}\\")
    return achadas | {f"Disco {sistema}": Path(f"{sistema}\\")}


def tem_programa(extensao: str) -> bool:
    """O Windows sabe com que programa abrir? Se não, ele mostraria uma pergunta por cima de tudo."""
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    def consultar(o_que: int) -> str:
        texto, tamanho = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
        falhou = ctypes.windll.shlwapi.AssocQueryStringW(0, o_que, extensao, None, texto, ctypes.byref(tamanho))
        return "" if falhou else texto.value

    programa, tipo = consultar(2), consultar(20)  # ASSOCSTR_EXECUTABLE e ASSOCSTR_PROGID
    # Aplicativo da loja não tem um .exe para mostrar, mas tem o tipo registrado.
    return bool(tipo) if not programa else not programa.lower().endswith("openwith.exe")


def pasta_pelo_nome(nome: str, pastas: dict[str, Path]) -> Path | None:
    """“downloads”, “área de trabalho”, “Z:” ou um caminho completo deste computador.

    Caminho de rede (\\\\servidor\\pasta) não vale: só de olhar, o Windows manda a identificação da pessoa ao servidor,
    e o endereço pode ter vindo de um texto mal-intencionado. Pasta de rede entra pela letra da unidade.
    """
    limpo = normalizar(nome)
    apelidos = {"desktop": "area de trabalho", "meus documentos": "documentos", "fotos": "imagens", "rede": "unidade"}
    limpo = apelidos.get(limpo, limpo)
    for chave, caminho in pastas.items():
        if normalizar(chave) in (limpo, f"unidade {limpo}", f"disco {limpo}"):
            return caminho
    caminho = Path(nome.strip())
    de_programa = {p.lower() for p in caminho.parts} & PULAR
    if nome.strip()[:2] in ("\\\\", "//", "\\/", "/\\") or de_programa or not caminho.is_absolute():
        return None
    return caminho if _existe(caminho) else None


# --- procurar ---


def _entradas(pasta: Path) -> Iterable[tuple[os.DirEntry, os.stat_result]]:
    try:
        with os.scandir(pasta) as leitor:
            for entrada in leitor:
                with contextlib.suppress(OSError):
                    dados = entrada.stat(follow_symlinks=False)
                    if not _escondida(entrada, dados):
                        yield entrada, dados
    except OSError:
        return  # sem permissão, ou a rede caiu no meio


def _escondida(entrada: os.DirEntry, dados: os.stat_result) -> bool:
    if entrada.name.startswith((".", "~$")) or entrada.is_symlink():
        return True
    marcas = getattr(dados, "st_file_attributes", 0)  # 2: oculto, 4: do sistema
    return bool(marcas & 6) or getattr(dados, "st_reparse_tag", 0) in ATALHO_DE_PASTA


def listar(pasta: Path) -> list[Achado]:
    """O que está direto na pasta: pastas primeiro, depois os arquivos mais novos."""
    achados = [
        Achado(Path(e.path), e.is_dir(follow_symlinks=False), d.st_mtime, d.st_size) for e, d in _entradas(pasta)
    ]
    return sorted(achados, key=lambda a: (not a.pasta, a.caminho.name.lower() if a.pasta else -a.modificado))


def procurar(
    raizes: Iterable[Path],
    palavras: str = "",
    tipo: str = "qualquer",
    desde: float = 0.0,
    prazo: float = 8.0,
    parou: Callable[[], bool] = lambda: False,
) -> tuple[list[Achado], list[Path]]:
    """(achados, do melhor para o pior; onde não deu tempo de olhar). Só nomes e pastas: nenhum arquivo é aberto."""
    termos, extensoes = termos_da_busca(palavras), TIPOS.get(tipo)
    limite, vistas, faltaram = time.monotonic() + prazo, set(), []
    achados: dict[Path, Achado] = {}
    for raiz in raizes:  # uma por vez, para um disco lento não atrasar as pastas da pessoa
        fila = deque([(raiz, "")])
        while fila and time.monotonic() < limite and not parou():
            pasta, trilha = fila.popleft()
            chave = os.path.normcase(str(pasta))
            if chave in vistas:
                continue  # Documentos pode estar dentro do OneDrive
            vistas.add(chave)
            for entrada, dados in _entradas(pasta):
                eh_pasta = entrada.is_dir(follow_symlinks=False)
                nome = normalizar(entrada.name if eh_pasta else Path(entrada.name).stem)
                if eh_pasta and entrada.name.lower() not in PULAR:
                    fila.append((Path(entrada.path), f"{trilha} {nome}"))
                serve = eh_pasta if tipo == "pasta" else not eh_pasta or tipo == "qualquer"
                if not serve or (extensoes and Path(entrada.name).suffix.lower() not in extensoes):
                    continue
                if dados.st_mtime < desde:
                    continue
                acertos, pontos = _pontuar(termos, nome, trilha)
                if acertos or not termos:
                    caminho = Path(entrada.path)
                    achados[caminho] = Achado(caminho, eh_pasta, dados.st_mtime, dados.st_size, acertos, pontos)
        if fila:
            faltaram.append(raiz)
        if termos and any(a.acertos == len(termos) for a in achados.values()):
            limite = min(limite, time.monotonic() + 2)  # já há um bom: os outros discos têm só mais um instante
    # Se alguém tem todas as palavras, quem só tem uma parte delas atrapalha.
    melhor = max((a.acertos for a in achados.values()), default=0)
    ordem = sorted((a for a in achados.values() if a.acertos == melhor), key=lambda a: (-a.pontos, -a.modificado))
    return ordem, faltaram


def termos_da_busca(palavras: str) -> list[str]:
    """Sem “o”, “da”, “arquivo”. Se só sobrar isso, vale o que foi dito."""
    ditas = normalizar(palavras).split()
    return [t for t in ditas if t not in SOBRAM] or ditas


def _pontuar(termos: list[str], nome: str, trilha: str) -> tuple[int, float]:
    """(palavras achadas, pontos). No nome vale mais do que na pasta, e igual vale mais do que parecido."""
    acertos, pontos = 0, 0.0
    for t in termos:
        raiz = t[:-1] if len(t) > 4 and t.endswith("s") else t
        if raiz in nome:
            valor = 3.0
        elif any(_parecidas(t, p) for p in nome.split()):
            valor = 2.0  # “cristal” acha Crystal: quem ouve escreve diferente
        elif raiz in trilha or any(_parecidas(t, p) for p in trilha.split()):
            valor = 1.0
        else:
            continue
        acertos, pontos = acertos + 1, pontos + valor
    return acertos, pontos


def _parecidas(a: str, b: str) -> bool:
    if len(a) < 4 or not b or a[0] != b[0] or abs(len(a) - len(b)) > 2:
        return False
    return SequenceMatcher(None, a, b).ratio() >= 0.8


# --- mover e renomear ---


def nome_valido(nome: str, original: Path) -> str:
    """O nome novo, com a mesma extensão do arquivo."""
    limpo = nome.strip().rstrip(". ")
    if not limpo or PROIBIDOS.search(limpo) or RESERVADOS.fullmatch(limpo):
        raise ArquivoRecusado(f"“{nome}” não serve como nome de arquivo")
    if PureWindowsPath(limpo).suffix.lower() != original.suffix.lower():
        limpo += original.suffix
    return limpo[:180] if len(limpo) <= 180 else limpo[: 180 - len(original.suffix)] + original.suffix


def pasta_valida(nome: str, dentro_de: Path) -> Path:
    """“Notas” ou “Notas/2026”, sempre dentro da pasta em que o arquivo já está."""
    partes = [p.strip().rstrip(". ") for p in re.split(r"[/\\]", nome) if p.strip()]
    if not partes or len(partes) > 4 or any(PROIBIDOS.search(p) or RESERVADOS.fullmatch(p) or not p for p in partes):
        raise ArquivoRecusado(f"“{nome}” não serve como nome de pasta")
    return dentro_de.joinpath(*partes)


def conferir_origem(arquivo: Path) -> None:
    if not arquivo.is_file():
        raise ArquivoRecusado(f"não achei mais {arquivo.name}")
    if arquivo.suffix.lower() in SEGREDOS:
        raise ArquivoRecusado(f"não mexo em certificado nem em cofre de senha: {arquivo.name}")
    if {p.lower() for p in arquivo.parts} & PULAR:
        raise ArquivoRecusado(f"não mexo em pasta de programa: {arquivo.name}")


def mover(mudancas: list[tuple[Path, Path]], diario: Path) -> tuple[int, list[str]]:
    """(quantos mudaram, problemas). Nunca grava por cima: o segundo “foto.jpg” vira “foto (2).jpg”."""
    feitas, problemas, novas = [], [], []
    try:
        for origem, destino in mudancas:
            try:
                for pasta in reversed([p for p in (destino.parent, *destino.parent.parents) if not p.exists()]):
                    pasta.mkdir()
                    novas.append(str(pasta))
                destino = _livre(destino, origem)
                if str(destino) == str(
                    origem
                ):  # como texto: para o Windows, Boleto.pdf e boleto.pdf são o mesmo caminho
                    continue
                _levar(origem, destino)
                feitas.append([str(origem), str(destino)])
            except OSError as erro:
                problemas.append(f"{origem.name}: {_motivo(erro)}")
    finally:
        # Mesmo se algo quebrar no meio, o que já mudou de lugar precisa poder voltar.
        if feitas or novas:
            linha = {"quando": time.strftime("%Y-%m-%d %H:%M"), "mudancas": feitas, "pastas": novas}
            with open(diario, "a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    return len(feitas), problemas


def _levar(origem: Path, destino: Path) -> None:
    """Muda de lugar por inteiro ou não muda.

    O `shutil.move` copia quando o arquivo está aberto em outro programa, não consegue tirar o original e deixa dois.
    """
    try:
        os.rename(origem, destino)
    except OSError as erro:
        if erro.errno != errno.EXDEV and getattr(erro, "winerror", 0) != 17:
            raise
        try:  # é outro disco: copia, e só então tira do lugar antigo
            shutil.copy2(origem, destino)
            os.unlink(origem)
        except OSError:
            with contextlib.suppress(OSError):
                os.unlink(destino)
            raise


def _livre(destino: Path, origem: Path) -> Path:
    base, vez = destino, 2
    while destino.exists() and not _mesmo(destino, origem):
        destino = base.with_name(f"{base.stem} ({vez}){base.suffix}")
        vez += 1
    return destino


def _mesmo(a: Path, b: Path) -> bool:
    try:
        return a.samefile(b)  # trocar só maiúscula por minúscula é o mesmo arquivo no Windows
    except OSError:
        return False


def _motivo(erro: OSError) -> str:
    if getattr(erro, "winerror", 0) in (32, 33):
        return "está aberto em outro programa"
    return "sem permissão" if isinstance(erro, PermissionError) else (erro.strerror or "não deu")


def desfazer(diario: Path) -> tuple[int, list[str]]:
    """Devolve a última arrumação ao lugar. Chamar de novo desfaz a anterior."""
    linhas = diario.read_text(encoding="utf-8").splitlines() if diario.exists() else []
    if not linhas:
        raise ArquivoRecusado("não há arrumação para desfazer")
    ultima, voltaram, problemas = json.loads(linhas[-1]), 0, []
    for origem, destino in reversed([(Path(a), Path(b)) for a, b in ultima["mudancas"]]):
        try:
            if not destino.exists():
                problemas.append(f"{destino.name}: não está mais onde deixei")
            elif origem.exists() and not _mesmo(origem, destino):
                problemas.append(f"{origem.name}: já há outro com esse nome no lugar antigo")
            else:
                origem.parent.mkdir(parents=True, exist_ok=True)
                _levar(destino, origem)
                voltaram += 1
        except OSError as erro:
            problemas.append(f"{destino.name}: {_motivo(erro)}")
    for pasta in reversed(ultima.get("pastas", [])):
        with contextlib.suppress(OSError):
            os.rmdir(pasta)  # só sai se estiver vazia
    diario.write_text("".join(f"{x}\n" for x in linhas[:-1]), encoding="utf-8")
    return voltaram, problemas
