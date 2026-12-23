"""Comandos do terminal."""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import os
import sys
import time
from pathlib import Path

from . import __version__, letras
from .cerebro import ErroCerebro, Plano, disponiveis, escolher, ligar_colunas, montar_plano
from .diario import Diario
from .executor import NaoDeu, abrir, achar_janela, ler_janela, preencher, pronta, salvar
from .mao import VERSAO_MINIMA, ErroMao, Mao
from .mapa import SemImagem, em_base64, numerar
from .perfil import (
    Perfil,
    PerfilInvalido,
    caminho,
    carregar,
    confiado,
    confiar,
    modelo,
    pasta_de_dados,
    salvar_mapa,
)
from .planilha import PlanilhaInvalida, gravar_relatorio, lancar, ler_planilha
from .tela import Tela, TelaMudou, ler
from .texto import normalizar


def perguntar(texto: str) -> str:
    try:
        return input(texto)
    except EOFError:
        print()
        return ""  # sem ninguém para responder, a resposta é não


def sim(texto: str) -> bool:
    return normalizar(perguntar(texto)) in ("s", "sim")


def _segundos(inicio: float) -> str:
    return f"{time.perf_counter() - inicio:.1f} s".replace(".", ",")


def tabela(linhas: list[tuple[str, ...]]) -> None:
    larguras = [max(len(c) for c in coluna) for coluna in zip(*linhas, strict=True)] if linhas else []
    for linha in linhas:
        print("  " + "  ".join(c.ljust(n) for c, n in zip(linha, larguras, strict=True)).rstrip())


def mostrar_campos(tela: Tela) -> None:
    linhas = [("nº", "campo", "tipo", "agora", "")]
    for n, c in enumerate(tela.campos, 1):
        nota = "travado" if c.travado else ""
        if c.opcoes:
            nota = f"{len(c.opcoes)} opções: {', '.join(c.opcoes[:3])}{'…' if len(c.opcoes) > 3 else ''}"
        valor = c.valor if len(c.valor) <= 30 else c.valor[:29] + "…"
        linhas.append((str(n), c.rotulo or "(sem nome)", c.tipo, valor or "-", nota))
    tabela(linhas)
    if tela.botoes:
        print("  botões: " + ", ".join(b.rotulo for b in tela.botoes))
    if tela.secretos:
        print(f"  {tela.secretos} campo(s) de senha ignorado(s)")


def pedir_confianca(perfil: Perfil) -> None:
    """Perfil abre programa e clica em menu. Na primeira vez, e quando ele muda, a pessoa confere."""
    if confiado(perfil):
        return
    print(f"O perfil “{perfil.nome}” vai mexer no seu computador assim:")
    if perfil.programa:
        print(f"  abrir   {' '.join((perfil.programa, *perfil.argumentos))}")
    for passo in (*perfil.passos, *perfil.antes_de_cada):
        ((acao, valor),) = passo.items()
        print(f"  {acao:<7} {valor}")
    if not sim("Confia nele? [s/N] "):
        raise NaoDeu("perfil não autorizado")
    confiar(perfil)


# --- comandos ------------------------------------------------------------------


def _cofre() -> str:
    import keyring

    keyring.set_password("piko-teste", "teste", "abc")
    lido = keyring.get_password("piko-teste", "teste")
    keyring.delete_password("piko-teste", "teste")
    if lido != "abc":
        raise OSError("o cofre não devolveu o que foi guardado")
    return type(keyring.get_keyring()).__name__


def _voz() -> str:
    import sherpa_onnx
    import sounddevice

    from .assistente import modelos

    falta = "vozes por baixar" if modelos.faltam() else "vozes prontas"
    return f"sherpa-onnx {sherpa_onnx.__version__}, {len(sounddevice.query_devices())} aparelhos de som, {falta}"


def _eco() -> str:
    from .assistente.som import Eco

    if not Eco().ativo:
        raise ImportError("livekit")
    return "cancelamento de eco"


def _planilhas() -> str:
    import openpyxl

    if sys.platform == "win32":
        import pythoncom  # noqa: F401
        import pywintypes
        import win32com.client.dynamic  # noqa: F401
        import win32gui  # noqa: F401

        pywintypes.Time(0)  # data do Excel depende de uma parte que costuma faltar no programa empacotado
    return f"openpyxl {openpyxl.__version__}"


def _documentos() -> str:
    import pypdfium2

    pdf = pypdfium2.PdfDocument.new()
    pdf.new_page(100, 100)
    pdf[0].render()
    return f"pypdfium2 {pypdfium2.version.PYPDFIUM_INFO}"


def _ia() -> str:
    import anthropic

    return f"anthropic {anthropic.__version__}"


def _celular() -> str:
    from http.client import HTTPConnection

    import segno

    from .assistente.celular import Celular, enderecos, nova_chave

    c = Celular(nova_chave(), print, porta=0, onde="127.0.0.1")  # só aqui dentro: não pede licença para usar a rede
    c.ligar()
    try:
        conexao = HTTPConnection("127.0.0.1", c.porta, timeout=5)
        conexao.request("GET", "/")
        if b"<title>Piko</title>" not in conexao.getresponse().read():
            raise OSError("a página não abriu")
    finally:
        c.desligar()
    segno.make(c.link("127.0.0.1"))
    return f"página do celular, {len(enderecos())} endereço(s) na rede"


PARTES = {
    "Cofre de chaves": _cofre,
    "Voz": _voz,
    "Eco": _eco,
    "Excel": _planilhas,
    "PDF": _documentos,
    "Claude": _ia,
    "Letras": letras.conferir,
    "Celular": _celular,
}


def cmd_diagnostico(_) -> int:
    print(f"Piko {__version__}, Python {sys.version.split()[0]}, {sys.platform}")
    mao = Mao()
    versao = mao.versao()
    texto = ".".join(map(str, versao))
    print(f"agent-desktop {texto}: {mao.programa}")
    if versao < VERSAO_MINIMA:
        print("  versão antiga. Atualize: npm install -g agent-desktop@latest")
        return 1
    try:
        print(f"IA: {escolher().nome}")
    except ErroCerebro as erro:
        print(f"IA: {erro}")
    for nome, conferir in PARTES.items():
        try:
            print(f"{nome}: ok ({conferir()})")
        except Exception as erro:  # o diagnóstico existe para contar o que falta
            print(f"{nome}: FALTA ({type(erro).__name__}: {erro})")
    print(f"Seus perfis ficam em {pasta_de_dados() / 'perfis'}")
    print("Janelas abertas:")
    for j in mao.janelas():
        if not j.get("title"):
            continue
        if j.get("minimized"):
            print(f"  {j['title']}: minimizada")
            continue
        try:
            tela = ler(mao.arvore(j["id"]))
            mudos = f", {len(tela.sem_nome)} sem nome" if tela.sem_nome else ""
            print(f"  {j['title']}: {len(tela.campos)} campos{mudos}, {len(tela.botoes)} botões")
        except ErroMao as erro:
            print(f"  {j['title']}: não consegui ler ({erro.codigo})")
    return 0


def _janela_ou_perfil(mao: Mao, alvo: str) -> tuple[Perfil | None, str]:
    with contextlib.suppress(PerfilInvalido):
        if caminho(alvo).exists():
            perfil = carregar(alvo)
            pedir_confianca(perfil)
            return perfil, abrir(mao, perfil, perguntar)
    janela = achar_janela(mao, alvo)
    if not janela:
        raise NaoDeu(f"não achei perfil nem janela com o nome “{alvo}”")
    return None, janela["id"]


def cmd_campos(args) -> int:
    mao = Mao()
    perfil, janela = _janela_ou_perfil(mao, args.alvo)
    inicio = time.perf_counter()
    tela = ler_janela(mao, janela, perfil)
    print(f"{tela.titulo}: {len(tela.campos)} campos, lidos em {_segundos(inicio)}")
    mostrar_campos(tela)
    if tela.sem_nome:
        print("Há campos sem nome. Crie o perfil e rode “piko mapear” para dar nome a eles.")
    return 0


def cmd_novo(args) -> int:
    arquivo = caminho(args.perfil)
    if arquivo.exists():
        raise NaoDeu(f"o perfil {arquivo} já existe")
    mao = Mao()
    janela = achar_janela(mao, args.janela)
    if not janela:
        raise NaoDeu(f"não há janela com “{args.janela}” no título")
    tela = pronta(ler_janela(mao, janela["id"]))
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    texto = modelo(
        args.janela,
        args.programa or "",
        [c.rotulo for c in tela.campos if c.rotulo],
        [b.rotulo for b in tela.botoes],
    )
    arquivo.write_text(texto, encoding="utf-8")
    print(f"Perfil criado em {arquivo}")
    mostrar_campos(tela)
    proximo = f"piko mapear {args.perfil}" if tela.sem_nome else f'piko fazer {args.perfil} "seu pedido"'
    print(f"Próximo passo: {proximo}")
    return 0


def cmd_mapear(args) -> int:
    perfil = carregar(args.perfil)
    pedir_confianca(perfil)
    mao = Mao()
    id_ = abrir(mao, perfil, perguntar)
    tela = pronta(ler(mao.arvore(id_)))
    janela = next(j for j in mao.janelas() if j["id"] == id_)

    pasta = pasta_de_dados() / "mapas"
    pasta.mkdir(exist_ok=True)
    crua = pasta / f"{perfil.nome}-original.png"
    numerada = pasta / f"{perfil.nome}.png"
    crua.unlink(missing_ok=True)
    escala = mao.foto(id_, str(crua)).get("scale_factor") or 1.0
    try:
        png = numerar(str(crua), janela, tela, escala)
    finally:
        crua.unlink(missing_ok=True)
    numerada.write_bytes(png)
    print(f"Foto numerada: {numerada}")
    if sys.platform == "win32" and sys.stdin.isatty():
        os.startfile(numerada)

    sugeridos = {n: c.rotulo for n, c in enumerate(tela.campos, 1) if c.rotulo}
    if args.com_ia:
        cerebro = escolher("claude", args.modelo)
        print("A foto dessa tela, com os dados que estão nela, vai ser enviada à Anthropic.")
        if sim("Enviar? [s/N] "):
            for numero, nome in cerebro.nomear(em_base64(png)).items():
                if nome:
                    sugeridos.setdefault(numero, nome)
    print("Diga o nome de cada campo. Enter aceita o que está entre colchetes.")
    rotulos = []
    for numero in range(1, len(tela.campos) + 1):
        atual = sugeridos.get(numero, "")
        rotulos.append(perguntar(f"  {numero} [{atual}]: ").strip() or atual)
    nomes = [normalizar(r) for r in rotulos if r]
    if len(set(nomes)) < len(nomes):
        raise NaoDeu("dois campos ficaram com o mesmo nome. Rode de novo e diferencie os dois")
    if not nomes:
        raise NaoDeu("nenhum campo ganhou nome")
    print(f"Mapa salvo em {salvar_mapa(perfil, tela.assinatura, rotulos)}")
    return 0


def mostrar_plano(plano: Plano) -> None:
    linhas = []
    for item in plano.itens:
        antes = f"(antes: {item.campo.valor})" if item.campo.valor and item.campo.tipo in ("texto", "lista") else ""
        linhas.append(
            (item.campo.rotulo, item.valor, " ".join(filter(None, (antes, item.aviso and f"! {item.aviso}"))))
        )
    tabela(linhas)
    for problema in plano.problemas:
        print(f"  ! {problema}")
    for pergunta in plano.perguntas:
        print(f"  ? {pergunta}")


def cmd_fazer(args) -> int:
    perfil = carregar(args.perfil)
    cerebro = escolher(args.ia, args.modelo, args.url)
    pedir_confianca(perfil)
    mao = Mao()
    tela = pronta(ler_janela(mao, abrir(mao, perfil, perguntar), perfil))
    if not disponiveis(tela.campos):
        raise NaoDeu(f"nenhum campo tem nome. Rode antes: piko mapear {perfil.nome}")

    hoje = dt.date.today()
    inicio = time.perf_counter()
    plano = montar_plano(
        cerebro.planejar(args.pedido, tela.campos, perfil, hoje), tela.campos, perfil, args.pedido, hoje
    )
    print(f"{tela.titulo}. Decidido em {_segundos(inicio)} ({cerebro.nome}):")
    mostrar_plano(plano)
    if not plano.itens:
        raise NaoDeu("nada para preencher")
    if plano.perguntas or plano.problemas:
        print("Há pontos em aberto acima. O que segue preenche só o que está claro.")
    if not sim("Preencher? [s/N] "):
        return 1

    inicio = time.perf_counter()
    depois, resultados = preencher(mao, tela, plano.itens, perfil)
    ruins = [r for r in resultados if not r.ok]
    print(f"{len(resultados) - len(ruins)} de {len(resultados)} campos conferidos em {_segundos(inicio)}")
    for r in ruins:
        print(f"  ! {r.rotulo}: queria “{r.esperado}”, está “{r.lido}”. {r.motivo}")
    if ruins:
        print("Não vou salvar. Corrija na tela ou ajuste o perfil.")
        return 1
    if not perfil.botao_salvar:
        print("Confira na tela e salve você mesmo.")
        return 0
    if not sim(f"Clicar em “{perfil.botao_salvar}”? [s/N] "):
        return 0
    estado, detalhe = salvar(mao, depois, plano.itens, perfil)
    print(
        {"salvo": "Salvo", "recusado": "O programa recusou", "incerto": "Não tenho certeza se salvou"}[estado],
        end="",
    )
    print(f": {detalhe}")
    return 0 if estado == "salvo" else 1


def cmd_planilha(args) -> int:
    perfil = carregar(args.perfil)
    planilha = ler_planilha(args.arquivo, args.aba)
    cerebro = escolher(args.ia, args.modelo, args.url)
    pedir_confianca(perfil)
    mao = Mao()
    tela = pronta(ler_janela(mao, abrir(mao, perfil, perguntar), perfil))

    ligacoes = ligar_colunas(cerebro, planilha.colunas, tela.campos, perfil)
    if not ligacoes:
        raise NaoDeu("nenhuma coluna combina com os campos da tela. Use apelidos no perfil ou uma IA")
    print(f"{len(planilha.linhas)} linhas. Cada coluna vai para:")
    tabela([(c, "→", ligacoes[c].rotulo if c in ligacoes else "(fica de fora)") for c in planilha.colunas])
    if not sim("Está certo? [s/N] "):
        return 1

    diario = Diario(pasta_de_dados() / "diarios" / f"{perfil.nome}.jsonl")
    inicio = time.perf_counter()
    arquivo = Path(args.arquivo)
    resumo = lancar(
        mao,
        perfil,
        planilha,
        ligacoes,
        tela,
        diario,
        arquivo.name,
        perguntar,
        print,
        args.continuar,
        args.de_novo,
    )
    print(
        f"{resumo.salvas} salvas, {resumo.puladas} puladas, {resumo.com_problema} com problema, em {_segundos(inicio)}"
    )
    if resumo.parou:
        print(f"Parei na {resumo.parou}")
    relatorio = arquivo.with_name(f"{arquivo.stem}-resultado.csv")
    try:
        print(f"Relatório: {gravar_relatorio(resumo, relatorio)}")
    except OSError:
        print(f"Relatório: {gravar_relatorio(resumo, pasta_de_dados() / relatorio.name)}")
    return 1 if resumo.parou or resumo.com_problema else 0


def cmd_assistente(_) -> int:
    try:
        from .assistente.app import rodar
    except ImportError as erro:
        print(f'Falta instalar: pip install "piko-assistente[assistente]" ({erro.name})', file=sys.stderr)
        return 1
    return rodar()


def cmd_conector(args) -> int:
    if args.desligar:
        from .assistente.config import desligar_do_claude

        print("Pronto." if desligar_do_claude() else "O Piko não estava no aplicativo do Claude.")
        return 0
    from .assistente.conector import rodar

    return rodar()


def montar_argumentos() -> argparse.ArgumentParser:
    raiz = argparse.ArgumentParser(prog="piko", description="Assistente que vê a tela e usa os programas com você.")
    raiz.add_argument("--versao", action="version", version=__version__)
    comandos = raiz.add_subparsers(dest="comando")

    raiz.set_defaults(funcao=cmd_assistente)
    c = comandos.add_parser("assistente", help="abre o mascote flutuante (é o que acontece sem comando)")
    c.set_defaults(funcao=cmd_assistente)

    c = comandos.add_parser("conector", help="usado pelo aplicativo do Claude (servidor MCP)")
    c.add_argument("--desligar", action="store_true", help="tira o Piko da configuração do aplicativo do Claude")
    c.set_defaults(funcao=cmd_conector)

    c = comandos.add_parser("diagnostico", help="confere a instalação e lista as janelas abertas")
    c.set_defaults(funcao=cmd_diagnostico)

    c = comandos.add_parser("campos", help="mostra os campos de uma janela ou perfil")
    c.add_argument("alvo", help="nome do perfil ou pedaço do título da janela")
    c.set_defaults(funcao=cmd_campos)

    c = comandos.add_parser("novo", help="cria um perfil a partir de uma janela aberta")
    c.add_argument("perfil")
    c.add_argument("--janela", required=True, help="pedaço do título da janela")
    c.add_argument("--programa", help="caminho do programa, para abrir quando estiver fechado")
    c.set_defaults(funcao=cmd_novo)

    c = comandos.add_parser("mapear", help="dá nome aos campos que o programa não identifica")
    c.add_argument("perfil")
    c.add_argument("--com-ia", action="store_true", help="o Claude lê a foto da tela e sugere os nomes")
    c.add_argument("--modelo", default="")
    c.set_defaults(funcao=cmd_mapear)

    ia = argparse.ArgumentParser(add_help=False)
    ia.add_argument(
        "--ia", choices=("claude", "compativel", "nenhum"), default="", help="padrão: claude, se houver chave"
    )
    ia.add_argument("--modelo", default="")
    ia.add_argument("--url", default="", help="servidor compatível com a API da OpenAI, como o Ollama")

    c = comandos.add_parser("fazer", parents=[ia], help="preenche a tela a partir de um pedido")
    c.add_argument("perfil")
    c.add_argument("pedido")
    c.set_defaults(funcao=cmd_fazer)

    c = comandos.add_parser("planilha", parents=[ia], help="lança uma planilha inteira")
    c.add_argument("perfil")
    c.add_argument("arquivo", help=".xlsx ou .csv, com títulos na primeira linha")
    c.add_argument("--aba", default="")
    c.add_argument("--continuar", action="store_true", help="segue para a próxima quando uma linha é recusada")
    c.add_argument("--de-novo", action="store_true", help="lança também o que o diário diz que já foi salvo")
    c.set_defaults(funcao=cmd_planilha)
    return raiz


def principal(argumentos: list[str] | None = None) -> int:
    for saida in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            saida.reconfigure(encoding="utf-8", errors="replace")
    args = montar_argumentos().parse_args(argumentos)
    try:
        return args.funcao(args)
    except (NaoDeu, PerfilInvalido, PlanilhaInvalida, ErroCerebro, SemImagem, TelaMudou) as erro:
        print(f"Parei: {erro}", file=sys.stderr)
    except ErroMao as erro:
        print(f"Parei: {erro}", file=sys.stderr)
        if erro.sugestao:
            print(f"  {erro.sugestao}", file=sys.stderr)
    except KeyboardInterrupt:
        print("\nParei a seu pedido. Confira na tela o que já foi preenchido.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(principal())
