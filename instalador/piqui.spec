# Uso: pyinstaller instalador/piqui.spec --noconfirm
# AGENT_DESKTOP aponta para a pasta bin do pacote npm agent-desktop.
import os
import platform
import sys

from PyInstaller.utils.hooks import collect_all, collect_submodules

arm = platform.machine().lower() in ("arm64", "aarch64")
arquitetura = "arm64" if arm else "x64"
nome = f"agent-desktop-win32-{arquitetura}.exe" if sys.platform == "win32" else f"agent-desktop-linux-{arquitetura}"
binarios, dados, ocultos = [(os.path.join(os.environ["AGENT_DESKTOP"], nome), ".")], [], []
for pacote in ("sherpa_onnx", "livekit", "sounddevice", "pypdfium2", "pypdfium2_raw"):
    d, b, o = collect_all(pacote)
    dados, binarios, ocultos = dados + d, binarios + b, ocultos + o
ocultos += collect_submodules("keyring.backends") + collect_submodules("piqui")
if sys.platform == "win32":
    ocultos += ["win32gui", "win32timezone"]  # o segundo só é pedido quando o Excel devolve uma data

a = Analysis(["iniciar.py"], pathex=["../src"], binaries=binarios, datas=dados, hiddenimports=ocultos)
# Com janela preta: o aplicativo do Claude conversa com este pela entrada e saída padrão.
pyz = PYZ(a.pure)
conector = EXE(pyz, a.scripts, exclude_binaries=True, name="piqui-terminal", console=True, icon="piqui.ico")
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="Piqui", console=False, icon="piqui.ico")
COLLECT(exe, conector, a.binaries, a.datas, name="Piqui")
