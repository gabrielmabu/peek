"""Lança uma planilha num formulário de verdade, com queda no meio, e confere o que o programa gravou."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

AQUI = Path(__file__).parent
sys.path[:0] = [str(AQUI.parent.parent / "src")]
from peek.cerebro import SemIA, ligar_colunas  # noqa: E402
from peek.diario import Diario  # noqa: E402
from peek.executor import abrir, ler_janela, pronta  # noqa: E402
from peek.mao import Mao  # noqa: E402
from peek.perfil import interpretar  # noqa: E402
from peek.planilha import lancar, ler_planilha  # noqa: E402

saida, pasta = Path(os.environ["SAIDA"]), Path(os.environ["PEEK_PASTA"])
if sys.platform == "win32":
    # A janela é aberta aqui: o teste é de preencher e salvar.
    formulario = str(AQUI / "formulario_windows.ps1")
    subprocess.Popen(["powershell", "-STA", "-ExecutionPolicy", "Bypass", "-File", formulario, str(saida)])
    limite = time.time() + 60
    while not any(j.get("title") == "Pedido de Venda" for j in Mao().janelas()):
        assert time.time() < limite, "o formulário não abriu"
        time.sleep(0.5)
perfil = interpretar(
    f"""
[abrir]
janela = "Pedido de Venda"
programa = "/usr/bin/python3.12"
argumentos = ["{(AQUI / "formulario_gtk.py").as_posix()}", "{saida.as_posix()}"]
[preencher]
modo = "{sys.argv[1] if len(sys.argv) > 1 else "direto"}"
[salvar]
botao = "Salvar"
sucesso = "salvo com sucesso"
erro = "erro"
espera = 4
[campos."Quantidade"]
apelidos = ["Qtd"]
""",
    "pedidos",
)
csv = pasta / "pedidos.csv"
linhas = ["Cliente;CNPJ;Produto;Qtd;Data de entrega"]
for i in range(1, 9):
    cnpj = "11.222.333/0001-80" if i == 4 else "11.222.333/0001-81"
    linhas.append(f"Mercado {i};{cnpj};Água 20L;{i * 10};2{i % 10}/12/2026")
csv.write_text("\n".join(linhas), encoding="cp1252")
planilha = ler_planilha(str(csv))
mao = Mao()
tela = pronta(ler_janela(mao, abrir(mao, perfil, lambda _: ""), perfil))
ligacoes = ligar_colunas(SemIA(), planilha.colunas, tela.campos, perfil)
diario = Diario(pasta / "diario.jsonl")


def rodar(responder):
    t = time.perf_counter()
    r = lancar(mao, perfil, planilha, ligacoes, tela, diario, "pedidos.csv", responder, lambda _: None)
    segundos = time.perf_counter() - t
    print(
        f"salvas={r.salvas} puladas={r.puladas} problema={r.com_problema} parou={r.parou!r} {segundos:.1f}s"
    )
    return r


sims = iter(["s", "n", "n"])  # salva a primeira, recusa seguir sozinho, recusa a segunda
rodar(lambda _: next(sims))
rodar(lambda _: "s")
rodar(lambda _: "s")
gravados = [json.loads(x) for x in saida.read_text(encoding="utf-8").splitlines()]
clientes = [g["Cliente"] for g in gravados]
print(clientes, [g["Quantidade"] for g in gravados])
assert clientes == [f"Mercado {i}" for i in (1, 2, 3, 5, 6, 7, 8)], "faltou ou repetiu linha"
assert all(int(g["Quantidade"]) == 10 * int(g["Cliente"][-1]) for g in gravados)
janela = next(j for j in mao.janelas() if j["title"] == "Pedido de Venda")
os.kill(janela["pid"], 15)
print("LOTE OK")
