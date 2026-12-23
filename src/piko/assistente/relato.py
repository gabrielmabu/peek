"""O histórico dos pedidos: o que a pessoa pediu, onde ele mexeu e o que respondeu, para entender o que saiu errado.

Fica só neste computador, por uma semana, e a pessoa apaga e desliga em Ajustes. Guarda o nome dos botões, dos campos e
das janelas. O que foi escrito num campo, numa mensagem ou numa planilha fica de fora, e o conteúdo da tela também.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import time
from dataclasses import replace
from urllib.parse import urlsplit

from ..perfil import pasta_de_dados
from .registro import dolar, sem_chave

DIAS = 7
PEDIDOS = 200
# Só o que diz onde ele mexeu. Tudo o que não está aqui fica de fora, para um dado novo não vazar por esquecimento.
MOSTRA = {
    "botao", "alvo", "descricao", "x", "y", "x1", "y1", "x2", "y2", "teclas", "direcao", "quanto", "acao", "nome",
    "licao", "do_passo", "tipo", "o_que", "onde", "intervalo", "celula", "segundos", "como", "perfil", "enter",
}  # fmt: skip
# O erro destas repete o que a pessoa disse: “Fulano” não está na lista: Beltrano, Sicrano…
ESCREVEM = {
    "preencher", "seguir_licao", "digitar", "digitar_tabela", "colar_tabela", "excel_escrever", "me_avisar",
    "abrir_whatsapp", "escrever_email", "criar_compromisso", "criar_planilha", "lembrar",
}  # fmt: skip


def descrever(dados: dict, tela=None) -> str:
    """Onde a IA mandou mexer, sem o que ela mandou escrever."""
    nomes = {c.id: c.rotulo for c in tela.campos} if tela else {}
    partes = []
    for chave, valor in dados.items():
        if chave in MOSTRA and str(valor).strip():
            partes.append(str(valor)[:80])
        elif chave in ("campos", "valores") and isinstance(valor, list):
            pedidos = [str(v.get("campo", "")) for v in valor if isinstance(v, dict)]
            partes.append(", ".join(nomes.get(c) or c for c in pedidos))
        elif chave == "endereco":
            partes.append(urlsplit(str(valor) if "://" in str(valor) else f"//{valor}").hostname or "")
    onde = f" em {tela.titulo[:60]}" if tela and tela.titulo else ""
    return ", ".join(p for p in partes if p) + onde


# Como cada ação aparece para a pessoa na lista da atividade. As que só olham ficam de fora.
FEZ = {
    "abrir_programa": "Abrir {nome}", "abrir_site": "Abrir {endereco}", "clicar": "Clicar em {botao}",
    "clicar_em": "Clicar em {descricao}", "preencher": "Preencher {campos}", "apertar_teclas": "Apertar {teclas}",
    "arrastar": "Arrastar", "digitar": "Digitar no campo", "digitar_tabela": "Digitar a tabela",
    "colar_tabela": "Colar a tabela", "excel_escrever": "Escrever em {celula} no Excel",
    "excel_grafico": "Montar o gráfico no Excel", "seguir_licao": "Fazer a tarefa que você ensinou",
    "abrir_whatsapp": "Abrir a conversa no WhatsApp", "escrever_email": "Escrever o e-mail",
    "criar_compromisso": "Abrir o compromisso na agenda", "abrir_arquivo": "Abrir o arquivo",
    "anexar_arquivo": "Anexar o arquivo", "organizar_arquivos": "Arrumar os arquivos",
    "criar_planilha": "Criar a planilha", "resumir_planilha": "Resumir a planilha",
    "lancar_planilha": "Lançar a planilha", "planilha_de_notas": "Montar a planilha das notas",
}  # fmt: skip


def acao(nome: str, dados: dict, tela=None) -> str:
    """O que ele foi fazer, em palavras. Vazio para o que só olha. Nunca traz o que foi escrito."""
    if nome not in FEZ:
        return ""
    chave = re.search(r"{(\w+)}", FEZ[nome])
    if not chave:
        return FEZ[nome]
    onde = descrever({chave[1]: dados.get(chave[1], "")}, replace(tela, titulo="") if tela else None)
    return FEZ[nome].replace(chave[0], onde or "um lugar sem nome")


def no_que_deu(nome: str, saida: str, erro: bool) -> str:
    """O erro, o aviso ou a janela que abriu. Vazio quando deu certo e não há o que contar."""
    dados = json.loads(saida)
    if erro:
        texto = str(dados.get("erro", ""))
        if nome in ESCREVEM:
            texto = re.sub(r"“[^”]*”", "“…”", texto).split("na lista:")[0]
        return f"não deu: {texto[:200]}"
    novas = ", ".join(str(j.get("titulo", ""))[:60] for j in dados.get("janelas_novas") or [])
    return "; ".join(p for p in (str(dados.get("aviso", ""))[:200], f"abriu {novas}" if novas else "") if p)


class Relato:
    def __init__(self, ligado: bool = True):
        self.arquivo = pasta_de_dados() / "historico.jsonl"
        self.ligado = ligado
        self.atual: dict | None = None
        if ligado:
            self._podar()
        else:
            self.apagar()

    def _ler(self) -> list[dict]:
        pedidos = []
        with contextlib.suppress(OSError):
            for linha in self.arquivo.read_text(encoding="utf-8").splitlines():
                with contextlib.suppress(json.JSONDecodeError):  # a luz caiu no meio da gravação
                    pedidos.append(json.loads(linha))
        return pedidos

    def _podar(self) -> None:
        """Some com o que passou de uma semana."""
        antes = self._ler()
        limite = (dt.datetime.now() - dt.timedelta(days=DIAS)).isoformat()
        ficam = [p for p in antes if p.get("quando", "") >= limite][-PEDIDOS:]
        if ficam != antes:
            linhas = "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in ficam)
            self.arquivo.write_text(linhas, encoding="utf-8")

    def ligar(self, sim: bool) -> None:
        self.ligado = sim
        if not sim:
            self.apagar()

    def apagar(self) -> None:
        self.atual = None
        self.arquivo.unlink(missing_ok=True)

    # --- um pedido por vez ---

    def comecar(self, pedido: str) -> None:
        if self.ligado:
            quando = dt.datetime.now().isoformat(timespec="seconds")
            self.atual = {"quando": quando, "pedido": sem_chave(pedido)[:400], "passos": []}
            self.inicio = time.monotonic()

    def anotar(self, passo: str) -> None:
        if self.atual is not None and len(self.atual["passos"]) < 60:
            self.atual["passos"].append(sem_chave(passo)[:320])

    def ferramenta(self, nome: str, onde: str, saida: str, erro: bool) -> None:
        deu = ""
        with contextlib.suppress(ValueError, TypeError, AttributeError):  # o histórico nunca atrapalha o pedido
            deu = no_que_deu(nome, saida, erro)
        self.anotar(f"{nome}: {onde}" + (f" → {deu}" if deu else ""))

    def cartao(self, titulo: str, resposta: bool | str) -> None:
        self.anotar(f"cartão “{titulo}”: {resposta if isinstance(resposta, str) else 'sim' if resposta else 'não'}")

    def largar(self) -> None:
        """Não era com ele: nada disso fica guardado."""
        self.atual = None

    def terminar(self, resposta: str, como: str = "", chamadas: int = 0, dolares: float = 0) -> None:
        if self.atual is None:
            return
        pronto, self.atual = self.atual, None
        pronto |= {"resposta": sem_chave(resposta)[:400], "como": como, "chamadas": chamadas}
        pronto |= {"dolares": round(dolares, 4), "segundos": round(time.monotonic() - self.inicio, 1)}
        with contextlib.suppress(OSError), self.arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(pronto, ensure_ascii=False) + "\n")

    def texto(self, quantos: int = 15) -> str:
        """Para copiar: do mais antigo ao mais novo."""
        linhas = []
        for p in self._ler()[-quantos:]:
            quando = dt.datetime.fromisoformat(p["quando"])
            conta = [p.get("como", ""), f"{p.get('segundos', 0)} s".replace(".", ",")]
            if p.get("chamadas"):
                conta.append(f"{p['chamadas']} chamadas, {dolar(p.get('dolares', 0), 3)}")
            linhas.append(f"{quando:%d/%m %H:%M} “{p['pedido']}” ({', '.join(c for c in conta if c)})")
            linhas += [f"  {passo}" for passo in p.get("passos", [])]
            linhas += [f"  respondeu: {p.get('resposta') or '(nada)'}", ""]
        return "\n".join(linhas).strip()
