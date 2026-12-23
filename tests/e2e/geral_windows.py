"""Programas comuns do Windows: abrir, escrever, organizar a janela, abrir site e respeitar a pessoa."""

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent.parent / "src"))
from piko import atalhos  # noqa: E402
from piko.assistente.atalho import escutar_atalho  # noqa: E402
from piko.assistente.ferramentas import Ferramentas  # noqa: E402
from piko.atalhos import escolher  # noqa: E402
from piko.mao import Mao  # noqa: E402

cartoes, problemas = [], []


def autorizar(titulo, detalhes, sempre=""):
    cartoes.append(titulo)
    print("  CARTÃO:", titulo, detalhes, flush=True)
    return "sempre" if sempre else True


f = Ferramentas(Mao(), autorizar)
f.pode_ver = lambda: True
f.novo_pedido("abre o bloco de notas e um site")


def usar(nome, /, **dados):
    t = time.perf_counter()
    texto, erro = f.usar(nome, dados)
    print(f"{nome} {time.perf_counter() - t:.2f}s {'ERRO ' if erro else ''}{texto[:900]}", flush=True)
    return json.loads(texto)


def conferir(o_que, certo):
    print(("  certo: " if certo else "  ERRADO: ") + o_que, flush=True)
    if not certo:
        problemas.append(o_que)


def foto(nome):
    if os.environ.get("FOTOS") and f.imagem:
        Path(os.environ["FOTOS"], f"{nome}.jpg").write_bytes(base64.b64decode(f.imagem))


def limites(j):
    return next(k["bounds"] for k in f.mao.janelas() if k["id"] == f.apelidos[j])


print("ATALHO:", escutar_atalho(lambda: None))
r = usar("abrir_programa", nome="bloco de notas")
j = r.get("janela")
if not j:
    time.sleep(3)
    j = next(x["id"] for x in usar("listar_janelas")["janelas"] if "otepad" in x["titulo"] + x["programa"])
time.sleep(1)
tela = usar("ler_tela", janela=j, procurar="")
texto = "Olá! Relatório de dezembro:\n1. Água 20L — R$ 12,50 ✔"
usar("digitar", janela=j, texto=texto, enter=False)
tela = json.dumps(usar("ler_tela", janela=j, procurar=""), ensure_ascii=False)
conferir("escreveu no Bloco de Notas", "Relatório de dezembro" in tela and "R$ 12,50 ✔" in tela)
usar("olhar", janela=j)
foto("bloco")
usar("organizar_janela", janela=j, acao="metade_esquerda")
b = limites(j)
print("  metade esquerda:", b)
tela_toda = f.mao.monitores()[0]["bounds"]["width"]
conferir("ficou na metade esquerda", b["x"] <= 10 and abs(b["width"] - tela_toda / 2) < 30)
usar("organizar_janela", janela=j, acao="maximizar")
conferir("maximizou", limites(j)["width"] >= tela_toda - 10)
usar("apertar_teclas", janela=j, teclas="ctrl+a")
usar("apertar_teclas", janela=j, teclas="delete")

# O nome que a pessoa usa é o do atalho na área de trabalho.
import win32com.client  # noqa: E402

mesa = Path.home() / "Desktop"
mesa.mkdir(exist_ok=True)
atalho = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(mesa / "Sistema de Pedidos.lnk"))
atalho.TargetPath = r"C:\Windows\System32\charmap.exe"
atalho.Save()
r = usar("abrir_programa", nome="o sistema de pedidos")
conferir("abriu pelo atalho da área de trabalho", "Character Map" in r.get("titulo", ""))
usar("abrir_programa", nome="sistema de pedidos")
conferir("“sempre” valeu para abrir", cartoes.count("Abrir o programa “Sistema de Pedidos”?") == 1)
subprocess.run(["taskkill", "/F", "/IM", "charmap.exe"], check=False, capture_output=True)
da_loja = atalhos._da_loja()
print("  programas que o Windows lista:", len(da_loja), list(da_loja)[:6])
conferir("listou os programas da loja", bool(escolher("settings", da_loja) or escolher("configurações", da_loja)))

r = usar("abrir_site", endereco="https://example.com")
conferir("perguntou antes de abrir site desconhecido", "Abrir este site?" in cartoes)
site = None
for _ in range(30):  # na primeira vez, o navegador demora a abrir
    abertas = json.loads(f.usar("listar_janelas", {})[0])["janelas"]
    if site := next((x["id"] for x in abertas if "Example Domain" in x["titulo"]), None):
        break
    time.sleep(1)
conferir("abriu o site no navegador", bool(site))
if site:
    time.sleep(1)
    tela = usar("ler_tela", janela=site, procurar="")
    conferir("leu a página", "Example Domain" in json.dumps(tela))
    usar("olhar", janela=site)
    foto("site")

# Aplicativo da loja da Microsoft: a moldura da janela é de um processo, e o conteúdo é de outro.
os.startfile("ms-settings:")
loja = None
for _ in range(30):
    abertas = json.loads(f.usar("listar_janelas", {})[0])["janelas"]
    if loja := next((x["id"] for x in abertas if x["titulo"] in ("Settings", "Configurações")), None):
        break
    time.sleep(1)
conferir("abriu um aplicativo da loja", bool(loja))
if loja:
    time.sleep(3)
    usar("ler_tela", janela=loja, procurar="")
    busca = next((c for c in f.telas[loja].campos if "setting" in c.rotulo.lower()), None)
    conferir("achou a busca do aplicativo da loja", bool(busca))
    if busca:
        f.mao.focar(busca.ref)
        usar("digitar", janela=loja, texto="mouse", enter=False)
        time.sleep(1)
        tela = json.dumps(usar("ler_tela", janela=loja, procurar=""), ensure_ascii=False)
        conferir("escreveu em aplicativo da loja", '"valor": "mouse"' in tela)
    usar("olhar", janela=loja)
    foto("loja")
    usar("organizar_janela", janela=loja, acao="fechar")

# Outro processo faz o papel da pessoa. Passar o mouse só espera; clicar ou digitar interrompe, uma vez por pedido.
COMECO = "import ctypes,time; u=ctypes.windll.user32\n"


def pessoa(acao):
    time.sleep(0.4)  # gente não reage em menos de um décimo de segundo
    subprocess.run([sys.executable, "-c", COMECO + acao], check=True)


usar("organizar_janela", janela=j, acao="maximizar")
usar("ler_tela", janela=j, procurar="")
pessoa("for i in range(12): u.mouse_event(1, 5, 5, 0, 0); time.sleep(0.05)")
r = usar("digitar", janela=j, texto="mouse não atrapalha", enter=False)
conferir("passar o mouse não interrompe", r.get("feito") is True)
pessoa("u.SetCursorPos(400, 400); time.sleep(0.1); u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0)")
r = usar("digitar", janela=j, texto="não devia aparecer", enter=False)
conferir("clicar interrompe", "a pessoa clicou ou digitou" in r.get("erro", ""))
f.vez.novo_pedido()
pessoa("u.keybd_event(0x5A, 0, 0, 0); u.keybd_event(0x5A, 0, 2, 0)")
r = usar("digitar", janela=j, texto="não devia aparecer", enter=False)
conferir("digitar interrompe", "a pessoa clicou ou digitou" in r.get("erro", ""))
tela = json.dumps(usar("ler_tela", janela=j, procurar=""), ensure_ascii=False)
conferir("nada foi escrito por cima", "não devia" not in tela and "mouse não atrapalha" in tela)

# O mouse sem fio parado na mesa também manda sinais, e o Windows os conta como entrada. Não é ninguém mexendo.
f.vez.novo_pedido()
sinal = subprocess.Popen([sys.executable, "-c", COMECO + "\nwhile 1: u.mouse_event(1, 0, 0, 0, 0); time.sleep(0.2)"])
time.sleep(1)
comeco = time.monotonic()
for n in (1, 2, 3):
    r = usar("digitar", janela=j, texto=f" sinal {n}", enter=False)
    conferir(f"mouse parado não atrapalha: {n}", r.get("feito") is True)
conferir("nem deixa mais lento", time.monotonic() - comeco < 12)
sinal.kill()
subprocess.run(["taskkill", "/F", "/IM", "Notepad.exe"], check=False, capture_output=True)
print("PROBLEMAS:", problemas or "nenhum")
os._exit(bool(problemas))
