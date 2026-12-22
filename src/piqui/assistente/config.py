"""Preferências em JSON. A chave de API fica no cofre do sistema, nunca no arquivo."""

from __future__ import annotations

import contextlib
import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from ..perfil import pasta_de_dados

SERVICO = "piqui"


@dataclass
class Config:
    modelo: str = "claude-sonnet-5-6"
    esforco: str = "low"
    url: str = ""  # servidor compatível com a API da OpenAI (Ollama, Gemini). Vazio: Claude
    microfone_ligado: bool = False  # só liga depois que a pessoa autoriza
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
    liberados: list = field(default_factory=list)  # programas com “sempre” no mouse e no teclado

    @classmethod
    def ler(cls) -> Config:
        try:
            dados = json.loads((pasta_de_dados() / "assistente.json").read_text(encoding="utf-8"))
            return cls(**{f.name: dados[f.name] for f in fields(cls) if f.name in dados})
        except (OSError, json.JSONDecodeError, TypeError):
            return cls()

    def pessoal(self) -> str:
        """O que vai junto no começo de cada conversa."""
        partes = [self.instrucoes.strip(), *(f"- {n}" for n in self.notas)]
        return "\n".join(p for p in partes if p)

    def salvar(self) -> None:
        texto = json.dumps(asdict(self), indent=2, ensure_ascii=False)
        (pasta_de_dados() / "assistente.json").write_text(texto, encoding="utf-8")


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


def ligar_ao_claude(arquivo: Path | None = None) -> Path:
    """Acrescenta o Piqui à configuração do Claude Desktop, sem tocar no resto e com cópia de segurança."""
    base = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "Claude"
    arquivo = arquivo or base / "claude_desktop_config.json"
    dados = {}
    if arquivo.exists():
        texto = arquivo.read_text(encoding="utf-8-sig")
        dados = json.loads(texto) if texto.strip() else {}
        if not isinstance(dados, dict) or not isinstance(dados.get("mcpServers", {}), dict):
            raise ValueError("a configuração do Claude está num formato que não conheço")
        arquivo.with_suffix(".antes-do-piqui.json").write_text(texto, encoding="utf-8")
    elif not arquivo.parent.exists():
        raise FileNotFoundError("não achei o aplicativo do Claude neste computador")
    if getattr(sys, "frozen", False):
        nome = "piqui-terminal.exe" if sys.platform == "win32" else "piqui-terminal"
        comando = {"command": str(Path(sys.executable).with_name(nome)), "args": ["conector"]}
    else:
        comando = {"command": sys.executable, "args": ["-m", "piqui", "conector"]}
    dados.setdefault("mcpServers", {})["piqui"] = comando
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return arquivo


def desligar_do_claude(arquivo: Path | None = None) -> bool:
    """Tira só o Piqui da configuração do Claude Desktop. Usado na desinstalação."""
    base = Path(os.environ.get("APPDATA") or Path.home() / ".config") / "Claude"
    arquivo = arquivo or base / "claude_desktop_config.json"
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8-sig"))
        del dados["mcpServers"]["piqui"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        return False
    arquivo.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    return True


def abrir_com_o_windows(ligar: bool | None = None) -> bool:
    """Lê ou troca o início automático. Só existe no programa instalado."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return False
    import winreg

    caminho = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, caminho) as chave:
        if ligar is True:
            winreg.SetValueEx(chave, "Piqui", 0, winreg.REG_SZ, f'"{sys.executable}"')
        elif ligar is False:
            with contextlib.suppress(FileNotFoundError):
                winreg.DeleteValue(chave, "Piqui")
        try:
            return bool(winreg.QueryValueEx(chave, "Piqui")[0])
        except FileNotFoundError:
            return False
