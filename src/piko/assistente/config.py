"""Preferências em JSON. A chave de API fica no cofre do sistema, nunca no arquivo."""

from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from ..perfil import pasta_de_dados
from .tour import Rotina

SERVICO = "piko"


@dataclass
class Config:
    modelo: str = "claude-sonnet-5-6"
    esforco: str = "low"
    url: str = ""  # servidor compatível com a API da OpenAI (Ollama, Gemini). Vazio: Claude
    microfone_ligado: bool = False  # só liga depois que a pessoa autoriza
    escuta: str = ""  # quem transcreve a fala: local, gemini ou vazio, quando a pessoa ainda não escolheu
    chamar_pelo_nome: bool = True
    falar: bool = True
    voz: int = 0
    x: int | None = None  # vazio: canto de baixo, à direita
    y: int | None = None
    apresentado: bool = False
    ver_tela: bool = False  # mandar imagem da tela para a IA
    devagar: bool = False  # espera um pouco antes de cada clique, para acompanhar
    instrucoes: str = ""
    notas: list = field(default_factory=list)
    rotina: dict = field(default_factory=dict)  # o que a pessoa contou no tour
    observar: bool = False  # perceber tarefa repetida e oferecer ajuda. Só com a autorização dela
    recusadas: dict = field(default_factory=dict)  # sugestão -> quantas vezes ela disse que não
    convidado: bool = False  # já ofereceu o tour
    liberados: list = field(default_factory=list)  # programas com “sempre” no mouse e no teclado
    historico: bool = True  # guarda por uma semana, neste computador, o que foi pedido e o que ele fez
    celular: bool = False  # atende pelo celular, na mesma rede. A chave fica no cofre
    limite_diario: float = 1.0  # dólares com a IA. Passou disso, pergunta antes de continuar. Zero: sem limite

    def __post_init__(self) -> None:
        self._lido = asdict(self)  # como estava no disco, para saber o que mudou aqui

    @classmethod
    def ler(cls) -> Config:
        guardado = _guardado()
        return cls(**{f.name: guardado[f.name] for f in fields(cls) if f.name in guardado})

    def reler(self, *nomes: str) -> None:
        """Estes, como estão no disco agora: o que a pessoa libera ou tira num Piko vale para todos os abertos."""
        guardado, meus = _guardado(), asdict(self)
        for nome in nomes:
            if nome in guardado and meus[nome] == self._lido[nome]:
                setattr(self, nome, guardado[nome])
                self._lido[nome] = asdict(self)[nome]

    def pessoal(self) -> str:
        """O que vai junto no começo de cada conversa."""
        partes = [self.instrucoes.strip(), Rotina.de(self.rotina).texto(), *(f"- {n}" for n in self.notas)]
        return "\n".join(p for p in partes if p)

    def apelidos(self) -> dict[str, str]:
        """O que ela chama de outro jeito, tirado das anotações: “SabWeb” é o mesmo que “Saibweb”."""
        achados = (re.fullmatch(r"“(.+)” é o mesmo que “(.+)”", n) for n in self.notas)
        return {m[1]: m[2] for m in achados if m}

    def salvar(self) -> None:
        """Só o que mudou aqui. O aplicativo do Claude abre um Piko para cada conversa, e todos usam este arquivo:
        gravar tudo desfaria o “sempre” que a pessoa acabou de dar em outro."""
        guardado = _guardado()
        for nome, meu in asdict(self).items():
            if nome in guardado:
                setattr(self, nome, _juntar(self._lido[nome], meu, guardado[nome]))
        self._lido = asdict(self)
        texto = json.dumps(self._lido, indent=2, ensure_ascii=False)
        (pasta_de_dados() / "assistente.json").write_text(texto, encoding="utf-8")


def _guardado() -> dict:
    """O que está no disco. Se outro Piko estiver gravando neste instante, o arquivo vem pela metade: tenta de novo."""
    for _ in range(5):
        try:
            dados = json.loads((pasta_de_dados() / "assistente.json").read_text(encoding="utf-8"))
            return dados if isinstance(dados, dict) else {}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            time.sleep(0.05)
    return {}


def _juntar(antes, meu, guardado):
    """O que mudou aqui, por cima do que está no disco. Em lista e dicionário, item por item."""
    if meu == antes:
        return guardado
    if guardado == antes:
        return meu
    if isinstance(meu, list) and isinstance(guardado, list):
        ficam = [x for x in guardado if x in meu or x not in antes]
        return ficam + [x for x in meu if x not in antes and x not in ficam]
    if isinstance(meu, dict) and isinstance(guardado, dict):
        mudaram = {k for k in {*antes, *meu} if antes.get(k) != meu.get(k)}
        return {k: v for k, v in guardado.items() if k not in mudaram} | {k: v for k, v in meu.items() if k in mudaram}
    return meu


def ler_chave(conta: str = "anthropic") -> str:
    if conta == "anthropic" and (chave := os.environ.get("ANTHROPIC_API_KEY")):
        return chave
    with contextlib.suppress(Exception):  # sem cofre disponível é o mesmo que sem chave
        import keyring

        return keyring.get_password(SERVICO, conta) or ""
    return ""


def guardar_chave(chave: str, conta: str = "anthropic") -> None:
    import keyring

    keyring.set_password(SERVICO, conta, chave.strip())


def apagar_chave(conta: str) -> None:
    with contextlib.suppress(Exception):  # não estava guardada
        import keyring

        keyring.delete_password(SERVICO, conta)


def configs_do_claude() -> list[Path]:
    """Onde o aplicativo do Claude guarda a configuração. Pode haver mais de um lugar no mesmo computador.

    No Windows, o instalador de hoje só lê a pasta do próprio pacote. O antigo lia a de APPDATA.
    """
    pastas = []
    if local := os.environ.get("LOCALAPPDATA"):
        pacotes = sorted(Path(local, "Packages").glob("Claude_*"))
        pastas += [p / "LocalCache" / "Roaming" / "Claude" for p in pacotes]
    antiga = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "Claude"
    if antiga.exists():
        pastas.append(antiga)
    return [p / "claude_desktop_config.json" for p in pastas]


def ligar_ao_claude(arquivos: list[Path] | None = None) -> list[Path]:
    """Acrescenta o Piko à configuração do Claude Desktop, sem tocar no resto e com cópia de segurança."""
    arquivos = configs_do_claude() if arquivos is None else arquivos
    if not arquivos:
        raise FileNotFoundError("não achei o aplicativo do Claude neste computador")
    if getattr(sys, "frozen", False):
        nome = "piko-terminal.exe" if sys.platform == "win32" else "piko-terminal"
        comando = {"command": str(Path(sys.executable).with_name(nome)), "args": ["conector"]}
    else:
        comando = {"command": sys.executable, "args": ["-m", "piko", "conector"]}
    lidos = []
    for arquivo in arquivos:  # lê todos antes de mexer em algum
        texto = arquivo.read_text(encoding="utf-8-sig") if arquivo.exists() else ""
        dados = json.loads(texto) if texto.strip() else {}
        if not isinstance(dados, dict) or not isinstance(dados.get("mcpServers", {}), dict):
            raise ValueError("a configuração do Claude está num formato que não conheço")
        lidos.append((arquivo, texto, dados))
    for arquivo, texto, dados in lidos:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        if texto:
            arquivo.with_suffix(".antes-do-piko.json").write_text(texto, encoding="utf-8")
        dados.setdefault("mcpServers", {})["piko"] = comando
        arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivos


def ligado_ao_claude() -> bool:
    """O aplicativo do Claude já sabe abrir o Piko? Se o programa mudou de lugar, não."""
    for arquivo in configs_do_claude():
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            if Path(json.loads(arquivo.read_text(encoding="utf-8-sig"))["mcpServers"]["piko"]["command"]).exists():
                return True
    return False


def desligar_do_claude(arquivos: list[Path] | None = None) -> bool:
    """Tira só o Piko da configuração do Claude Desktop. Usado na desinstalação."""
    tirou = False
    for arquivo in configs_do_claude() if arquivos is None else arquivos:
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
            del dados["mcpServers"]["piko"]
            arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
            tirou = True
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            continue
    return tirou


def abrir_com_o_windows(ligar: bool | None = None) -> bool:
    """Lê ou troca o início automático. Só existe no programa instalado."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import winreg

    caminho = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, caminho) as chave:
        if ligar is True:
            winreg.SetValueEx(chave, "Piko", 0, winreg.REG_SZ, f'"{sys.executable}"')
        elif ligar is False:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(chave, "Piko")
        try:
            return bool(winreg.QueryValueEx(chave, "Piko")[0])
        except FileNotFoundError:
            return False
