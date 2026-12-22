"""Aprende olhando: a pessoa faz a tarefa, e ele anota os passos.

O que ela digita não é registrado. Ele compara os campos de antes e de depois, e do teclado só vê atalhos e teclas de
comando. Campo de senha, gerenciador de senha e banco ficam de fora, como em todo o resto. O que ela escreve numa
tabela, ou onde não há campo para ler, vira um passo que a IA completa com o que for pedido.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import replace

from ..licoes import ITENS, NA_TABELA, SEM_CAMPO, SENHA, Lugar, Passo
from ..teclado import Gesto, espiar
from ..tela import Botao, Campo, Tela
from ..texto import normalizar

LOG = logging.getLogger("piko.aula")  # só nomes, nunca valores. Fica mudo, a não ser nos testes
CLICAVEIS = {"button", "menuitem", "link", "tab", "treeitem"}
# Copiar e colar aparecem no resultado: o campo ficou com o texto. Aqui só atrapalhariam.
SEM_INTERESSE = {"ctrl+c", "ctrl+v", "ctrl+x", "ctrl+a", "ctrl+z", "ctrl+y", "delete", "insert"}
DA_TABELA = {"enter", "esc", "f2"}  # confirmam ou desistem do que se escreve numa célula
DE_TEXTO = {"colar", "copiar", "recortar", "selecionar tudo", "paste", "copy", "cut", "select all"}  # idem, no menu
DOIS_CLIQUES = 0.6
ASSENTA = 0.35  # segundos para a tela reagir a um clique
PAUSA = 0.3  # de quanto em quanto tempo reler, enquanto a pessoa digita


def controle_em(tela: Tela, x: float, y: float) -> Botao | Campo | None:
    """O menor botão, aba ou campo que contém o ponto. Menu aberto fica por cima de tudo."""
    dentro = [
        (getattr(c, "papel", "") != "menuitem", c.caixa.largura * c.caixa.altura, i, c)
        for i, c in enumerate((*tela.botoes, *tela.abas, *tela.campos))
        if c.caixa and c.caixa.x <= x <= c.caixa.direita and c.caixa.y <= y <= c.caixa.base
    ]
    return min(dentro)[3] if dentro else None


def _valores(tela: Tela) -> dict[str, str]:
    return {_chave(c): c.valor.strip() for c in tela.campos if not c.travado}


def _chave(c: Campo) -> str:
    return c.rotulo or f"({c.id})"


class Olheiro:
    """Acompanha a pessoa de `comecar` até `terminar`, que devolve os passos."""

    def __init__(
        self,
        mao,
        ler: Callable[[str], Tela],
        pode: Callable[[dict], bool],
        programa: Callable[[dict], str] = lambda j: "",
        foto: Callable[[dict], object] | None = None,
        recortar: Callable[[object, float, float], str] = lambda *_: "",
        espiar: Callable[[threading.Event, Callable[[Gesto], None]], None] = espiar,
    ):
        self.mao, self.ler, self.pode, self.programa = mao, ler, pode, programa
        self.foto, self.recortar, self.espiar = foto, recortar, espiar
        self.contar: Callable[[list[Passo]], None] = lambda passos: None
        self.passos: list[Passo] = []
        self.fila: queue.Queue[Gesto] = queue.Queue()
        self.parar = threading.Event()
        self.janelas: dict[str, dict] = {}
        self.vistas: dict[str, Tela] = {}  # a última leitura de cada janela, feita antes do próximo gesto
        self.base: dict[str, dict[str, str]] = {}  # os valores que já foram contados
        self.tocados: dict[str, set[str]] = {}  # campos em que a pessoa entrou
        self.fotos: dict[str, object] = {}
        # (começou, acabou, janela, tela, foto). Ler demora, e o que ela faz no meio pode estar ou não na leitura.
        self.leituras: deque[tuple[float, float, dict, Tela, object]] = deque(maxlen=8)
        self.comecou_em: dict[str, float] = {}
        self.lida_em: dict[str, float] = {}  # a hora do que está em `vistas`
        self.contada_em: dict[str, float] = {}  # a hora do que está em `base`
        self.frente = ""
        self.escreveu = ""  # janela em que ela digitou desde o último passo
        self.escreveu_em = 0.0
        self.na_tabela = ""  # janela em que ela está mexendo numa tabela
        self.ultimo_clique = -10.0
        self.em_lista = False  # o último clique abriu uma lista: o seguinte escolhe nela
        self.perdidos = 0  # cliques que não deu para entender. A pessoa fica sabendo
        self.direito = self.menu_do_direito = False  # abriu um menu com o botão direito, e escolheu algo nele
        self.fios: list[threading.Thread] = []

    def comecar(self) -> None:
        if not self._reler():  # quem está na frente é a caixinha do Piko: começa pela janela de trás dela
            with contextlib.suppress(Exception):
                abertas = [j for j in self.mao.janelas() if j.get("title") and not j.get("minimized") and self.pode(j)]
                if abertas:
                    self._conhecer(abertas[0]["id"])
                    self.frente = abertas[0]["id"] if abertas[0]["id"] in self.vistas else ""
        for alvo, args in ((self.espiar, (self.parar, self.fila.put, True)), (self._olhar, ())):
            fio = threading.Thread(target=alvo, args=args, daemon=True, name="olheiro")
            fio.start()
            self.fios.append(fio)

    def terminar(self) -> list[Passo]:
        self.parar.set()
        for fio in self.fios:
            fio.join(8)
        self._reler()
        for id_ in list(self.vistas):
            self._juntar_campos(id_)
        self.fotos.clear()
        self.leituras.clear()
        return self.passos

    # --- por dentro ---

    def _olhar(self) -> None:
        while not self.parar.is_set() or not self.fila.empty():
            try:
                gesto = self.fila.get(timeout=PAUSA)
            except queue.Empty:
                self._reler()
                continue
            try:
                self._anotar(gesto)
            except Exception:  # uma janela que fechou no meio não pode acabar com a aula
                LOG.exception("aula: %s", gesto.tipo)

    def _reler(self) -> str:
        """Lê a janela da frente. Devolve o id dela, ou vazio se não puder olhar."""
        try:
            j = next((j for j in self.mao.janelas() if j.get("is_focused")), None)
            if not j or not self.pode(j):
                return ""
            comecou = time.monotonic()
            tela = self.ler(j["id"])
        except Exception:  # fechou, travou ou ainda está abrindo: a próxima leitura resolve
            return ""
        self.comecou_em[j["id"]], agora = comecou, time.monotonic()
        self.lida_em[j["id"]] = agora
        self.janelas[j["id"]], self.vistas[j["id"]], self.frente = j, tela, j["id"]
        if j["id"] not in self.base:
            self.base[j["id"]], self.contada_em[j["id"]] = _valores(tela), agora
        if tela.foco and any(normalizar(c.rotulo) == normalizar(tela.foco[1]) for c in tela.campos if c.rotulo):
            self._tocou(j["id"], tela.foco[1])
        if self.foto and len(tela.botoes) < 3:  # janela que não diz o que tem: guarda a aparência de antes do clique
            try:
                self.fotos[j["id"]] = self.foto(j)
            except Exception:
                self.fotos.pop(j["id"], None)
        self.leituras.append((comecou, agora, j, tela, self.fotos.get(j["id"])))
        LOG.debug("%.2f leu %s, com valor: %s", agora, j["id"], [c.rotulo for c in tela.campos if c.valor])
        return j["id"]

    def _voltar(self, hora: float) -> None:
        """A leitura que acabou depois do gesto já pode mostrar o efeito dele: vale a anterior."""
        for comecou, acabou, j, tela, foto in list(self.leituras):
            if acabou > hora:
                break
            id_ = self.frente = j["id"]
            self.janelas[id_], self.vistas[id_] = j, tela
            self.comecou_em[id_], self.lida_em[id_] = comecou, acabou
            if foto is not None:
                self.fotos[id_] = foto

    def _tocou(self, id_: str, chave: str) -> None:
        self.tocados.setdefault(id_, set()).add(normalizar(chave))

    def _anotar(self, g: Gesto) -> None:
        LOG.debug("%.2f %s em %s: %s %s%s", g.hora, g.tipo, g.janela, g.nome, g.papel, g.teclas)
        if g.tipo == "digitou":  # ela parou um instante depois de escrever: é a hora boa de ler o campo
            self._reler()
            self.escreveu, self.escreveu_em = g.janela, g.hora
            if g.janela == self.na_tabela and self.passos and self.passos[-1].alvo == NA_TABELA:
                self.passos[-1] = replace(self.passos[-1], alvo=ITENS)
                self.contar(self.passos)
            return
        if g.tipo == "direito":
            self.direito = True
            return
        self._voltar(g.hora)
        if g.tipo == "foco":
            if tela := self.vistas.get(g.janela):
                alvo = controle_em(tela, g.x, g.y)
                if isinstance(alvo, Campo):
                    self._tocou(g.janela, _chave(alvo))
            return
        do_menu = g.papel == "menuitem" and g.janela != self.frente
        if g.janela not in self.vistas and not do_menu:
            self._conhecer(g.janela)
        if g.tipo == "teclas":
            self._teclas(g)
        elif do_menu or g.janela not in self.vistas:
            self._clique_solto(g)
        else:
            self._clique(g)

    def _conhecer(self, id_: str) -> None:
        j = next((j for j in self.mao.janelas() if j["id"] == id_), None)
        if not j or not self.pode(j):
            return
        try:
            comecou = time.monotonic()
            tela = self.ler(id_)
        except Exception:  # fechou com o próprio clique. O nome que o Windows deu na hora ainda vale
            return
        self.janelas[id_], self.vistas[id_], self.lida_em[id_] = j, tela, time.monotonic()
        self.comecou_em[id_] = comecou
        if id_ not in self.base:
            self.base[id_], self.contada_em[id_] = _valores(tela), self.lida_em[id_]

    def _clique_solto(self, g: Gesto) -> None:
        """Menu e lista aberta são janelas soltas, que somem com o clique. O passo é da janela de onde saíram."""
        na_lista, self.em_lista = self.em_lista, False
        if not self.frente or na_lista or g.papel == "listitem":
            return  # o que foi escolhido na lista aparece no campo
        nome = _sem_atalho(g.nome) if g.papel in CLICAVEIS else ""
        if not nome and isinstance(alvo := controle_em(self.vistas[self.frente], g.x, g.y), Botao):
            nome = alvo.rotulo
        if normalizar(nome) in DE_TEXTO:
            self.escreveu, self.escreveu_em = self.frente, g.hora
            return
        if not nome:
            self.perdidos += 1
            return
        self.menu_do_direito, self.direito = self.menu_do_direito or self.direito, False
        self._juntar_campos(self.frente)
        self._somar(self.frente, Passo("clicar", nome, self.janelas[self.frente].get("title", "")))
        self._assentar(self.frente)

    def _teclas(self, g: Gesto) -> None:
        if g.teclas == "ctrl+v":
            self.escreveu, self.escreveu_em = g.janela, g.hora
        if g.teclas in SEM_INTERESSE or g.janela not in self.vistas:
            return
        self._juntar_campos(g.janela)
        if g.teclas in DA_TABELA and g.janela == self.na_tabela and self.passos and self.passos[-1].alvo == ITENS:
            return  # confirmou a célula. Já com a linha só escolhida, Enter costuma abrir o registro: é um passo
        self.na_tabela = ""
        tela, titulo = self.vistas[g.janela], self.janelas[g.janela].get("title", "")
        if g.teclas == "enter" and tela.foco and tela.foco[0] in ("button", "menuitem", "link") and tela.foco[1]:
            self._somar(g.janela, Passo("clicar", tela.foco[1], titulo))  # Enter num botão é um clique nele
        else:
            self._somar(g.janela, Passo("teclas", g.teclas, titulo))
        self._assentar(g.janela, saiu_do_campo=g.teclas == "enter")

    def _clique(self, g: Gesto) -> None:
        tela = self.vistas[g.janela]
        self._juntar_campos(g.janela)
        j, alvo = self.janelas[g.janela], controle_em(tela, g.x, g.y)
        na_lista, self.em_lista = self.em_lista, False
        if g.papel in ("cell", "listitem") or not isinstance(alvo, Botao) and tela.numa_tabela(g.x, g.y):
            if not na_lista or g.papel != "listitem":  # o que se escolhe numa lista aberta aparece no campo dela
                self._entrou_na_tabela(g.janela, g.nome, Lugar.de(g.x, g.y, j["bounds"]))
            self._assentar(g.janela)
            return
        self.na_tabela, self.em_lista = "", isinstance(alvo, Campo) and alvo.tipo == "lista"
        if isinstance(alvo, Campo):
            self._tocou(g.janela, _chave(alvo))
            self._assentar(g.janela, _chave(alvo), saiu_do_campo=True)
            return
        titulo, duplo = j.get("title", ""), g.hora - self.ultimo_clique < DOIS_CLIQUES
        self.ultimo_clique = g.hora
        nome = alvo.rotulo if alvo else _sem_atalho(g.nome) if g.papel in CLICAVEIS else ""
        lugar = None if nome and tela.botao(nome) else self._lugar(j, g)
        passo = Passo("clicar", nome, titulo, lugar=lugar)
        antes = self.passos[-1] if self.passos else None
        if duplo and antes and (antes.acao, antes.alvo, antes.janela) == ("clicar", nome, titulo):
            self.passos[-1] = replace(antes, duplo=True)
        else:
            self._somar(g.janela, passo)
        self._assentar(g.janela)

    def _entrou_na_tabela(self, id_: str, celula: str = "", lugar: Lugar | None = None) -> None:
        """De uma tabela não se guarda cada célula: vira um passo só, até ela sair dali."""
        titulo, ultimo = self.janelas[id_].get("title", ""), self.passos[-1] if self.passos else None
        if self.na_tabela != id_ or not ultimo or (ultimo.acao, ultimo.janela) != ("completar", titulo):
            self._somar(id_, Passo("completar", NA_TABELA, titulo, " ".join(celula.split())[:80], lugar=lugar))
        self.na_tabela = id_

    def _lugar(self, j: dict, g: Gesto) -> Lugar:
        figura, foto = "", self.fotos.get(j["id"])
        try:
            if foto is None and self.foto:
                foto = self.foto(j)
            if foto is not None:
                figura = self.recortar(foto, g.x - j["bounds"]["x"], g.y - j["bounds"]["y"])
        except Exception:  # a janela fechou com o clique: fica só a posição
            figura = ""
        return Lugar.de(g.x, g.y, j["bounds"], figura)

    def _o_que_escreveu(self, id_: str) -> dict[str, str]:
        """Quem digita rápido chega ao gesto seguinte antes de ele reler. Nos campos em que ela mexeu, a leitura de
        depois ainda serve: o que ela escreveu continua lá."""
        if self.escreveu != id_ or self.comecou_em[id_] >= self.escreveu_em:
            return {}
        tela = next((x[3] for x in self.leituras if x[2]["id"] == id_ and x[0] >= self.escreveu_em), None)
        if not tela:
            try:
                tela = self.ler(id_)
            except Exception:  # fechou com o gesto
                return {}
        tocados = self.tocados.get(id_, set())
        return {k: v for k, v in _valores(tela).items() if v and normalizar(k) in tocados}

    def _juntar_campos(self, id_: str) -> None:
        """O que mudou nos campos desde a última conta vira passo de escrever."""
        tela, base = self.vistas.get(id_), self.base.get(id_, {})
        if not tela:
            return
        escritos = self._o_que_escreveu(id_)
        quando = self.lida_em[id_], self.contada_em[id_], self.escreveu_em
        LOG.debug("conta %s %s, mexeu em %s, escreveu %s", id_, quando, self.tocados.get(id_), list(escritos))
        if self.lida_em[id_] < self.contada_em[id_] and not escritos:
            return
        tocados, sozinhos = self.tocados.get(id_, set()), []
        # Num programa instalado, campo que mudou sem a pessoa entrar nele foi o programa que calculou.
        exige, anotou = bool(tocados) and not tela.pagina, False
        for c in tela.campos:
            chave = _chave(c)
            valor = escritos.get(chave) or c.valor.strip()
            if c.travado or valor == base.get(chave, "") or not valor:
                continue
            if c.caixa and tela.numa_tabela(c.caixa.x + c.caixa.largura / 2, c.caixa.meio):
                self._entrou_na_tabela(id_)  # a caixinha que abre em cima da célula não é um campo da tela
                continue
            if exige and normalizar(chave) not in tocados:
                sozinhos.append(c.rotulo)
                continue
            j = self.janelas[id_]
            lugar = None if c.rotulo or not c.caixa else Lugar.de(c.caixa.x + 8, c.caixa.meio, j["bounds"])
            self._somar(id_, Passo("escrever", c.rotulo, j.get("title", ""), valor, lugar=lugar))
            anotou = True
        if anotou:
            self._calculou(id_, sozinhos)
        self.base[id_], self.contada_em[id_] = _valores(tela) | escritos, self.lida_em[id_]
        if self.escreveu != id_:
            return
        self.escreveu = ""
        if id_ == self.na_tabela:
            if self.passos and self.passos[-1].alvo == NA_TABELA:
                self.passos[-1] = replace(self.passos[-1], alvo=ITENS)
                self.contar(self.passos)
        elif not anotou:
            falta = Passo("completar", SENHA if tela.foco_secreto else SEM_CAMPO, self.janelas[id_].get("title", ""))
            if not self.passos or self.passos[-1] != replace(falta, programa=self.passos[-1].programa):
                self._somar(id_, falta)

    def _calculou(self, id_: str, nomes: list[str]) -> None:
        """Guarda, no último campo que ela escreveu, o que o programa preencheu em seguida: nome do cliente, total."""
        titulo = self.janelas[id_].get("title", "")
        i = len(self.passos) - 1
        while i >= 0 and (self.passos[i].acao, self.passos[i].alvo) == ("teclas", "enter"):
            i -= 1
        if i < 0 or self.passos[i].acao != "escrever" or self.passos[i].janela != titulo:
            return
        dela = {p.alvo for p in self.passos if p.acao == "escrever" and p.janela == titulo}
        novos = [n for n in nomes if n and n not in dela]
        self.passos[i] = replace(self.passos[i], calcula=tuple(dict.fromkeys((*self.passos[i].calcula, *novos)))[:6])

    def _assentar(self, id_: str, clicado: str = "", saiu_do_campo: bool = False) -> None:
        """Espera a tela reagir e recomeça a conta: o que o programa mudou sozinho não é passo da pessoa."""
        time.sleep(ASSENTA)
        antes, velha = self.base.get(id_, {}).get(clicado), self.vistas.get(id_)
        agora = self._reler()
        if saiu_do_campo and velha and agora == id_:
            valores = {c.rotulo: c.valor.strip() for c in velha.campos}
            campos = [c for c in self.vistas[id_].campos if c.tipo == "texto" and _chave(c) != clicado]
            self._calculou(id_, [c.rotulo for c in campos if c.valor.strip() not in ("", valores.get(c.rotulo, ""))])
        if agora:
            self.base[agora], self.contada_em[agora] = _valores(self.vistas[agora]), self.lida_em[agora]
            self.tocados[agora] = set()
        if clicado and agora == id_:  # caixa de marcar e lista mudam com o próprio clique: isso é da pessoa
            self._tocou(id_, clicado)
            if antes is not None:
                self.base[id_][clicado] = antes

    def _somar(self, id_: str, passo: Passo) -> None:
        """Voltar a um campo antes do próximo clique só corrige o valor."""
        passo = replace(passo, programa=self.programa(self.janelas[id_]))
        if passo.acao == "escrever":
            for i in range(len(self.passos) - 1, -1, -1):
                p = self.passos[i]
                if p.acao != "escrever":
                    break
                if (p.alvo, p.janela, p.lugar) == (passo.alvo, passo.janela, passo.lugar):
                    self.passos[i] = passo
                    self.contar(self.passos)
                    return
        self.passos.append(passo)
        self.contar(self.passos)


def _sem_atalho(nome: str) -> str:
    """O Windows junta o atalho ao nome do menu: “Salvar\\tCtrl+S”."""
    return " ".join(nome.split("\t")[0].replace("&", "").split())
