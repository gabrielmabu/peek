"""O histórico dos pedidos: o que a pessoa pediu, onde ele mexeu e o que respondeu, para entender o que saiu errado.

Fica só neste computador, por uma semana, e a pessoa apaga e desliga em Ajustes. Guarda o nome dos botões, dos campos e
das janelas. O que foi escrito num campo, numa mensagem ou numa planilha fica de fora, e o conteúdo da tela também.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import threading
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
    "excel_copiar": "Copiar para {celula} no Excel", "excel_trazer": "Trazer o arquivo para {celula} no Excel",
    "excel_apagar_linhas": "Apagar linhas no Excel",
    "excel_atualizar": "Atualizar as tabelas do Excel", "excel_salvar": "Salvar a planilha do Excel",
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


def _s(segundos: float) -> str:
    return f"{segundos:.1f} s".replace(".", ",")


class Relato:
    def __init__(self, ligado: bool = True):
        self.arquivo = pasta_de_dados() / "historico.jsonl"
        self.trava = threading.Lock()  # quem trabalha e a janela escrevem aqui
        self.ligado = ligado
        self.atual: dict | None = None
        self.inicio = 0.0
        self.desde = 0.0  # quando começou a esperar a IA, ou zero
        self.sem_nome: tuple[int, dt.datetime | None] = (0, None)  # quantas falas não eram com ele, e a hora da última
        if ligado:
            self._podar()
        else:
            self.apagar()

    def _ler(self) -> list[dict]:
        """Cada pedido é gravado quando começa e de novo quando termina. Vale a última linha dele."""
        pedidos = {}
        with contextlib.suppress(OSError):
            for n, linha in enumerate(self.arquivo.read_text(encoding="utf-8").splitlines()):
                with contextlib.suppress(json.JSONDecodeError):  # a luz caiu no meio da gravação
                    pedido = json.loads(linha)
                    pedidos[pedido.get("id", n)] = pedido
        return list(pedidos.values())

    def _regravar(self, pedidos: list[dict]) -> None:
        if pedidos:
            linhas = "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pedidos)
            self.arquivo.write_text(linhas, encoding="utf-8")
        else:
            self.arquivo.unlink(missing_ok=True)

    def _gravar(self, pedido: dict) -> None:
        with contextlib.suppress(OSError), self.trava, self.arquivo.open("a", encoding="utf-8") as f:
            f.write(json.dumps(pedido, ensure_ascii=False) + "\n")

    def _podar(self) -> None:
        """Some com o que passou de uma semana."""
        if antes := self._ler():
            limite = (dt.datetime.now() - dt.timedelta(days=DIAS)).isoformat()
            self._regravar([p for p in antes if p.get("quando", "") >= limite][-PEDIDOS:])

    def ligar(self, sim: bool) -> None:
        self.ligado = sim
        if not sim:
            self.apagar()

    def apagar(self) -> None:
        self.atual, self.sem_nome = None, (0, None)
        self.arquivo.unlink(missing_ok=True)

    # --- um pedido por vez ---

    @staticmethod
    def _novo(pedido: str) -> dict:
        agora = dt.datetime.now()
        dito = {"pedido": sem_chave(pedido)[:400], "passos": []}
        return {"id": agora.isoformat(), "quando": agora.isoformat(timespec="seconds"), **dito}

    def comecar(self, pedido: str, com_ele: bool = True, ouvir: float = 0) -> None:
        """Entra no histórico já. Se ele emperrar, ou for fechado no meio, o que a pessoa pediu continua lá.
        `ouvir`: segundos para transformar a fala em texto."""
        if not self.ligado:
            return
        self.atual = self._novo(pedido) | ({"ouvir": round(ouvir, 1)} if ouvir else {})
        self.inicio = time.monotonic()
        if com_ele:  # sem o nome, pode ser conversa da sala: só fica se a IA disser que era com ele
            self._gravar(self.atual)

    def com(self, quem: str) -> None:
        """Quem está atendendo. Fica anotado antes da resposta, para aparecer também quando ela não vem."""
        if self.atual is not None:
            self.atual["como"] = quem

    @contextlib.contextmanager
    def esperar(self):
        """Enquanto a IA não responde. É quase sempre daí que vem a demora."""
        self.desde = time.monotonic()
        try:
            yield
        finally:
            if self.atual is not None:
                self.atual.setdefault("esperas", []).append(round(time.monotonic() - self.desde, 1))
            self.desde = 0.0

    def anotar(self, passo: str) -> None:
        if self.atual is not None and len(self.atual["passos"]) < 60:
            self.atual["passos"].append([round(time.monotonic() - self.inicio, 1), sem_chave(passo)[:320]])

    def ferramenta(self, nome: str, onde: str, saida: str, erro: bool) -> None:
        deu = ""
        with contextlib.suppress(ValueError, TypeError, AttributeError):  # o histórico nunca atrapalha o pedido
            deu = no_que_deu(nome, saida, erro)
        self.anotar(f"{nome}: {onde}" + (f" → {deu}" if deu else ""))

    def cartao(self, titulo: str, resposta: bool | str) -> None:
        self.anotar(f"cartão “{titulo}”: {resposta if isinstance(resposta, str) else 'sim' if resposta else 'não'}")

    def ignorou(self) -> None:
        """Ouviu alguém, mas sem o nome. Fica só a conta: pode ser outra conversa na sala."""
        if self.ligado:
            self.sem_nome = (self.sem_nome[0] + 1, dt.datetime.now())

    def largar(self) -> None:
        """Não era com ele: nada disso fica guardado."""
        largado, self.atual = self.atual, None
        if largado:
            with self.trava:
                pedidos = self._ler()
                if any(p.get("id") == largado["id"] for p in pedidos):
                    self._regravar([p for p in pedidos if p.get("id") != largado["id"]])

    def avulso(self, pedido: str, resposta: str) -> None:
        """O que ele respondeu na hora, no meio de outro pedido."""
        if self.ligado:
            fim = {"resposta": sem_chave(resposta)[:400], "como": "sem IA", "segundos": 0.0}
            self._gravar(self._novo(pedido) | fim)

    def terminar(self, resposta: str, como: str = "", chamadas: int = 0, dolares: float = 0) -> None:
        if self.atual is None:
            return
        pronto, self.atual = self.atual, None
        pronto |= {"resposta": sem_chave(resposta)[:400], "como": como or pronto.get("como", ""), "chamadas": chamadas}
        pronto |= {"dolares": round(dolares, 4), "segundos": round(time.monotonic() - self.inicio, 1)}
        self._gravar(pronto)

    # --- para copiar ---

    def texto(self, quantos: int = 30) -> str:
        """Do mais antigo ao mais novo, com o que está em andamento."""
        atual, pedidos = self.atual, self._ler()
        if atual and all(p.get("id") != atual["id"] for p in pedidos):
            pedidos.append(atual)
        linhas = []
        vezes, ultima = self.sem_nome
        if vezes:
            quantas = "Ouvi 1 fala" if vezes == 1 else f"Ouvi {vezes} falas"
            linhas += [f"{quantas} sem “Piko” no começo e não atendi. A última foi às {ultima:%H:%M:%S}.", ""]
        for p in pedidos[-quantos:]:
            agora = atual is not None and p.get("id") == atual["id"]
            linhas += self._linhas(atual if agora else p, agora)
        return "\n".join(linhas).strip()

    def _linhas(self, p: dict, em_andamento: bool) -> list[str]:
        conta = [p.get("como", "")]
        if em_andamento:
            conta.append(f"ainda não terminou: {_s(time.monotonic() - self.inicio)} até agora")
        elif "resposta" in p:
            conta.append(_s(p.get("segundos", 0)))
        else:
            conta.append("não terminou: eu fui fechado antes")
        if p.get("chamadas"):
            conta.append(f"{p['chamadas']} chamadas, {dolar(p.get('dolares', 0), 3)}")
        quando = dt.datetime.fromisoformat(p["quando"])
        linhas = [f"{quando:%d/%m %H:%M:%S} “{p['pedido']}” ({', '.join(c for c in conta if c)})"]
        if tempos := self._tempos(p, em_andamento):
            linhas.append(f"  tempo: {tempos}")
        for passo in list(p.get("passos", [])):  # até a 0.4.3, o passo era só o texto
            linhas.append(f"  {passo}" if isinstance(passo, str) else f"  +{_s(passo[0])} {passo[1]}")
        if "resposta" in p:
            linhas.append(f"  respondeu: {p['resposta'] or '(nada)'}")
        return [*linhas, ""]

    def _tempos(self, p: dict, em_andamento: bool) -> str:
        """Onde o tempo foi. O que sobra é a tela, e a pessoa lendo os cartões."""
        partes = [f"{_s(p['ouvir'])} para entender a fala"] if p.get("ouvir") else []
        if esperas := list(p.get("esperas", [])):
            uma_a_uma = " + ".join(f"{e:.1f}".replace(".", ",") for e in esperas)
            partes.append(f"{_s(sum(esperas))} esperando a IA" + (f" ({uma_a_uma})" if len(esperas) > 1 else ""))
        if em_andamento and (desde := self.desde):
            parada = _s(time.monotonic() - desde)
            partes.append(f"e ela está sem responder há {parada}" if partes else f"a IA está sem responder há {parada}")
        return ", ".join(partes)
