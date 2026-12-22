"""Arquivos de verdade no Windows: procurar nas pastas da pessoa, abrir, ler, arrumar e desfazer."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent.parent / "src"), str(AQUI.parent)]
from test_documento import nfe, pdf_de_texto  # noqa: E402

from piqui import arquivos  # noqa: E402
from piqui.assistente.ferramentas import Ferramentas  # noqa: E402
from piqui.mao import Mao  # noqa: E402

cartoes, problemas, tocou = [], [], []


def autorizar(titulo, detalhes, sempre=""):
    cartoes.append((titulo, dict(detalhes)))
    print("  CARTÃO:", titulo, detalhes, flush=True)
    return True


f = Ferramentas(Mao(), autorizar)
f.novo_pedido("teste")
f.avisos.tocar = lambda recado: (tocou.append(recado), print("  AVISO:", recado, flush=True))


def usar(nome, /, **dados):
    t = time.perf_counter()
    texto, erro = f.usar(nome, dados)
    print(f"{nome} {time.perf_counter() - t:.2f}s {'ERRO ' if erro else ''}{texto[:900]}", flush=True)
    return json.loads(texto)


def conferir(o_que, certo):
    print(("  certo: " if certo else "  ERRADO: ") + o_que, flush=True)
    if not certo:
        problemas.append(o_que)


def esperar(condicao, segundos=30):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite and not condicao():
        time.sleep(0.5)
    return bool(condicao())


def procurar(palavras="", onde="", tipo="qualquer"):
    saida = usar("procurar_arquivos", onde=onde, palavras=palavras, tipo=tipo, desde="")
    return saida, {a["nome"]: a["codigo"] for a in saida.get("conteudo_da_tela", {}).get("arquivos", [])}


pastas = arquivos.pastas_da_pessoa()
print("PASTAS:", {n: str(p) for n, p in pastas.items()}, flush=True)
conferir("achou as pastas da pessoa", {"Documentos", "Downloads", "Área de Trabalho"} <= set(pastas))
conferir("achou o disco do Windows", any(n.startswith("Disco") for n in pastas))
documentos, baixados = pastas["Documentos"], pastas["Downloads"]
for caminho, conteudo in {
    documentos / "Contratos" / "Contrato Crystal 2026.txt": "Contrato de água mineral, prazo de um ano".encode(),
    documentos / "Contratos" / "Contrato Crystal 2026.pdf": pdf_de_texto("Contrato de fornecimento de água mineral"),
    baixados / "Piqui teste" / "nota 1.xml": nfe(1),
    baixados / "Piqui teste" / "nota 2.xml": nfe(2),
    baixados / "Piqui teste" / "foto da praia.jpg": b"x",
    baixados / "Piqui teste" / "limpar.bat": b"echo nunca > %USERPROFILE%\\piqui-executou.txt",
}.items():
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo)

# “Cristal” é como a transcrição escreve. O arquivo se chama Crystal.
saida, codigos = procurar("contrato da cristal")
conferir("achou o contrato em Documentos", {"Contrato Crystal 2026.txt", "Contrato Crystal 2026.pdf"} <= set(codigos))
lugares = {a["fica_em"] for a in saida["conteudo_da_tela"]["arquivos"] if a["nome"].startswith("Contrato Crystal")}
conferir("disse a pasta em português", lugares == {"Documentos > Contratos"})

r = usar("abrir_arquivo", arquivo=codigos["Contrato Crystal 2026.txt"], como="abrir")
conferir("abriu no Bloco de Notas", "Contrato Crystal 2026" in r.get("titulo", ""))
if j := r.get("janela"):
    time.sleep(1)
    tela = json.dumps(usar("ler_tela", janela=j, procurar=""), ensure_ascii=False)
    conferir("o conteúdo está na tela", "prazo de um ano" in tela)
    vazio = {"hora": "", "janela": "", "texto": "", "sumir": False, "pasta": ""}
    r = usar("me_avisar", **{**vazio, "recado": "a nota saiu", "janela": j, "texto": "autorizada"})
    conferir("combinou o aviso", "autorizada" in r.get("combinado", ""))
    usar("digitar", janela=j, texto=" Nota autorizada.", enter=False)
    conferir("avisou quando o texto apareceu", esperar(lambda: "a nota saiu" in tocou))
    usar("me_avisar", **{**vazio, "recado": "baixou", "pasta": "downloads"})
    (baixados / "boleto.pdf").write_bytes(b"x" * 5000)
    conferir("avisou do arquivo novo", esperar(lambda: "baixou (boleto.pdf)" in tocou))
subprocess.run(["taskkill", "/F", "/IM", "Notepad.exe"], check=False, capture_output=True)

r = usar("abrir_arquivo", arquivo=codigos["Contrato Crystal 2026.pdf"], como="mostrar_na_pasta")
conferir("mostrou na pasta", "Contratos" in r.get("titulo", ""))
if j := r.get("janela"):
    usar("organizar_janela", janela=j, acao="fechar")
    fechou = lambda: not any("Contratos" in (k.get("title") or "") for k in f.mao.janelas())  # noqa: E731
    conferir("fechou só a pasta", esperar(fechou, 10))
r = usar("ler_arquivo", arquivo=codigos["Contrato Crystal 2026.pdf"], parte=1)
conferir(
    "leu o PDF", "água mineral" in json.dumps(r, ensure_ascii=False) and cartoes[-1][0] == "Posso ler este arquivo?"
)

_, pasta = procurar("piqui teste", "downloads", "pasta")
_, codigos = procurar(onde=pasta["Piqui teste"])
conferir("listou a pasta", len(codigos) == 4)
r = usar("abrir_arquivo", arquivo=codigos["limpar.bat"], como="abrir")
conferir("não executou o .bat", "erro" in r and not (Path.home() / "piqui-executou.txt").exists())
print("  programas:", {e: arquivos.tem_programa(e) for e in (".txt", ".jpg", ".html", ".xlsx", ".pdf", ".zzz")})
conferir("sabe o que tem programa para abrir", arquivos.tem_programa(".txt") and not arquivos.tem_programa(".zzz"))
r = usar("planilha_de_notas", arquivo=pasta["Piqui teste"], por_item=True)
conferir("juntou as notas", r.get("notas") == 2 and r.get("valor_total") == "1370,00")

plano = [{"arquivo": codigos[f"nota {n}.xml"], "pasta": "Notas/2026", "nome": f"NF {n}"} for n in (1, 2)]
plano.append({"arquivo": codigos["foto da praia.jpg"], "pasta": "Imagens", "nome": ""})
teste = baixados / "Piqui teste"
aberto = open(teste / "nota 2.xml", "rb")  # noqa: SIM115 -- aberto em outro programa: o Windows não deixa mover
r = usar("organizar_arquivos", mudancas=plano, desfazer=False)
conferir("moveu o que dava e contou o resto", r.get("mudaram") == 2 and "nota 2.xml" in str(r.get("problemas")))
conferir("não deixou cópia do que não deu", not (teste / "Notas/2026/NF 2.xml").exists())
aberto.close()
conferir("foi para o lugar certo", (teste / "Notas/2026/NF 1.xml").exists())
conferir("a foto foi para Imagens", (pastas["Imagens"] / "foto da praia.jpg").exists())
r = usar("organizar_arquivos", mudancas=[], desfazer=True)
conferir("desfez", r.get("voltaram") == 2 and {p.name for p in teste.iterdir()} == set(codigos))

# Endereço de rede vindo de um texto: nem olhar.
r = usar("procurar_arquivos", onde=r"\\10.255.255.1\pasta", palavras="", tipo="qualquer", desde="")
conferir("não encostou na rede", "não conheço a pasta" in r.get("erro", ""))
print("PROBLEMAS:", problemas or "nenhum")
os._exit(bool(problemas))
