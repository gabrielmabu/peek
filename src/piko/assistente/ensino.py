"""Ensinar e repetir: “me mostra onde está”, “faz pra eu ver” e a correção feita no cartão.

O que a pessoa ensina vira um arquivo (piko.licoes), e quem repete é este código. A IA só escolhe a lição e diz os
valores. As travas são as mesmas de sempre: gravar, enviar e apagar abrem o cartão, também dentro de uma lição.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import replace
from difflib import SequenceMatcher

from ..executor import NaoDeu
from ..licoes import ITENS, NA_TABELA, SEM_CAMPO, SENHA, Licao, Licoes, Lugar, Passo, generalizar, mesma_janela
from ..mao import ErroMao
from ..teclado import bloqueada, foco_em
from ..tela import Botao, Campo, Tela
from ..texto import normalizar, numeros
from .aprendiz import Olheiro, controle_em

ABRE = 10  # segundos para a janela do passo seguinte aparecer
CALCULA = 1.5  # segundos para o programa preencher sozinho o que depende do campo escrito
JUNTO = 0.5  # idem, quando ele já preencheu outro dos campos
# Verbos que num menu costumam ser o nome de uma tela. Salvar, excluir, enviar, sim e ok nunca dispensam o cartão.
NOME_DE_TELA = {
    "baixar", "emitir", "estornar", "transferir", "faturar", "lancar", "pagar", "agendar", "reservar", "processar",
}  # fmt: skip


# Campos que identificam o caso. Na dúvida, perguntar de novo é melhor do que repetir o cliente da aula.
DE_CADA_CASO = re.compile(
    r"\b(codigo|cod|numero|nro|pedido|nota|titulo|documento|boleto|cpf|cnpj|nome|razao social|telefone|celular|placa"
    r"|e mail|email|endereco|observacao|obs|historico|descricao)\b"
)


def esquemas(objeto, texto) -> list[dict]:
    def f(nome: str, descricao: str, /, **p) -> dict:
        return {"name": nome, "description": descricao, "input_schema": objeto(**p)}

    return [
        f(
            "pedir_para_mostrar",
            "Pede para a pessoa ensinar, e guarda para as próximas vezes. tipo onde: ela clica em cima do botão ou "
            "campo que você não achou ou errou; nada é apertado. tipo como: ela faz a tarefa uma vez, e você aprende "
            "os passos; ao voltar, a tarefa já está feita, não repita.",
            janela=texto("id da janela"),
            o_que=texto("o botão, campo ou tarefa, com as palavras da pessoa e sem os valores que mudam"),
            tipo={"type": "string", "enum": ["onde", "como"]},
        ),
        f(
            "seguir_licao",
            "Faz uma tarefa que a pessoa ensinou, com os passos dela. Em valores vai o que muda desta vez e o que ela "
            "pediu a mais, para eu dizer se cabe. Faltou algum que ela não disse? Pergunte antes. Se parar no meio, "
            "resolva o passo e continue do seguinte.",
            licao=texto("código, como l1"),
            valores={"type": "array", "items": objeto(campo=texto("nome do campo"), valor=texto("o que escrever"))},
            do_passo={"type": "integer", "description": "1 para começar do início"},
        ),
    ]


class Ensino:
    """Parte das Ferramentas que aprende com a pessoa."""

    def iniciar_ensino(self) -> None:
        self.licoes = Licoes()
        self.codigos: dict[str, Licao] = {}  # l1 -> lição, como a IA as conhece neste pedido
        self.ultimo_alvo: tuple[str, str] | None = None  # (apontar ou clicar, o que a pessoa disse)
        self.trocados: set[tuple[str, str]] = set()  # (campo, valor) já corrigido neste pedido
        # Quem tem janela liga estes três. Sem eles, não há como mostrar.
        self.falar: Callable[[str], None] = lambda texto: None
        self.mostrar_lugar: Callable[[str, list], tuple[float, float] | None] = lambda fala, alvos: None
        self.acompanhar: Callable[[str, Olheiro | None], bool] = lambda titulo, olheiro: False

    # --- o que a IA fica sabendo ---

    def tarefas_ensinadas(self, pedido: str) -> list[dict]:
        """As tarefas parecidas com o pedido, resumidas: o que muda e o que é sempre igual."""
        self.codigos = {f"l{i}": licao for i, licao in enumerate(self.licoes.tarefas(pedido), 1)}
        return [
            {
                "licao": codigo,
                "tarefa": licao.nome,
                "janela": licao.janela,
                "muda": [p.alvo for p in licao.passos if p.acao == "completar" or p.acao == "escrever" and p.muda],
                "sempre": {p.alvo: p.valor for p in licao.passos if p.acao == "escrever" and not p.muda},
                "passos": len(licao.passos),
            }
            for codigo, licao in self.codigos.items()
        ]

    def aprendido(self, j: dict, titulo: str) -> list[str]:
        """O que vai junto da leitura de uma janela."""
        programa = self._programa(j)
        achadas = (*self.licoes.lugares(programa, titulo), *self.licoes.valores(programa, titulo))
        return [x.descrever() for x in achadas][:20]

    # --- “me mostra onde está” ---

    def _janela_em_uso(self) -> dict:
        abertas = [j for j in self.mao.janelas() if j.get("title") and not j.get("minimized") and not self._nossa(j)]
        j = next((j for j in abertas if j.get("is_focused")), None) or (abertas[0] if abertas else None)
        if not j:
            raise NaoDeu("não há janela aberta")
        self._impedir(j)
        return j

    def _titulo_fixo(self, titulo: str, tela: Tela) -> str:
        """Sem o número e o nome do cliente que o programa põe no título: na próxima vez são outros."""
        return generalizar(titulo, (c.valor for c in tela.campos if len(c.valor.strip()) > 3))

    def ensinar_onde(self, nome: str, id_: str = "") -> Licao | None:
        """A pessoa clica em cima, e nada é apertado. None se ela desistir."""
        j = self._janela(id_) if id_ else self._janela_em_uso()
        self.mao.trazer_para_frente(j["id"])
        tela = self._ler(j["id"])
        alvos = [(c.caixa, c.rotulo) for c in (*tela.botoes, *tela.abas, *tela.campos) if c.caixa]
        ponto = self.mostrar_lugar(f"Me mostra onde fica “{nome}”? É só clicar em cima. Eu não aperto nada.", alvos)
        self.vez.terminei()
        if not ponto:
            return None
        b = j["bounds"]
        if not (b["x"] <= ponto[0] <= b["x"] + b["width"] and b["y"] <= ponto[1] <= b["y"] + b["height"]):
            j = self._janela_no_ponto(*ponto)
            tela = self._ler(j["id"])
        alvo = controle_em(tela, *ponto)
        rotulo = alvo.rotulo if alvo else ""
        acao = "escrever" if isinstance(alvo, Campo) else "clicar"
        unico = rotulo and (acao == "escrever" or tela.botao(rotulo))
        lugar = None if unico else self._lugar_de(j, *ponto)
        titulo = self._titulo_fixo(j.get("title", ""), tela)
        passo = Passo(acao, rotulo, titulo, lugar=lugar)
        return self.licoes.guardar(Licao("onde", (nome,), self._programa(j), titulo, (passo,)))

    def _pedir_para_mostrar(self, janela: str, o_que: str, tipo: str) -> dict:
        nome = " ".join(o_que.split())[:80]
        if not nome:
            raise NaoDeu("diga o que a pessoa deve mostrar")
        licao = self.ensinar_onde(nome, self._real(janela)) if tipo == "onde" else self.ensinar_como(nome, self.pedido)
        if not licao:
            raise NaoDeu("a pessoa não quis mostrar agora. Não insista: pergunte como ela prefere seguir")
        saida = {"aprendi": licao.descrever(), "guardado": True}
        if tipo == "como":
            return {**saida, "aviso": "a pessoa acabou de fazer a tarefa. Não faça de novo"}
        return {**saida, "proximo": f"use “{nome}” como nome em clicar ou apontar"}

    def _lugar_de(self, j: dict, x: float, y: float) -> Lugar:
        from .. import figura

        try:
            cinza = figura.da_janela(self.mao, j)
            pedaco = figura.recortar(cinza, x - j["bounds"]["x"], y - j["bounds"]["y"])
        except (ErroMao, OSError):
            pedaco = ""
        return Lugar.de(x, y, j["bounds"], pedaco)

    def _achar_ensinado(
        self, j: dict, tela: Tela, nome: str, exato: bool = False
    ) -> tuple[Passo, Botao | Campo | None] | None:
        """(o que foi ensinado para esse nome, o controle dele agora). O controle é None quando só há o lugar."""
        licao = self.licoes.onde(nome, self._programa(j), tela.titulo, exato)
        if not licao:
            return None
        passo = licao.alvo
        if passo.alvo and not passo.lugar:
            campo = next((c for c in tela.campos if normalizar(c.rotulo) == normalizar(passo.alvo)), None)
            achado = campo if passo.acao == "escrever" else tela.botao(passo.alvo)
            return (passo, achado) if achado else None
        return passo, None

    def _ponto_do_lugar(self, j: dict, lugar: Lugar) -> tuple[float, float]:
        """Onde o lugar está agora, conferido pela aparência."""
        x, y = lugar.na_tela(j["bounds"])
        if not lugar.figura:
            return x, y
        from .. import figura

        canto = j["bounds"]
        achado = figura.procurar(lugar.figura, figura.da_janela(self.mao, j), x - canto["x"], y - canto["y"])
        if not achado:
            raise NaoDeu("esse lugar não está mais como a pessoa mostrou. Use pedir_para_mostrar com tipo onde")
        return canto["x"] + achado[0], canto["y"] + achado[1]

    def _clicar_no_lugar(self, j: dict, passo: Passo, nome: str, pede: bool = False) -> dict:
        """Clica no que não tem nome. Sem aparência para conferir, ou se pode gravar, a pessoa autoriza."""
        self._preparar(j)
        x, y = self._ponto_do_lugar(j, passo.lugar)
        self.quadro.pulso(x, y)
        if pede or not passo.lugar.figura or self._grava(nome):
            onde = f"no ponto que você me mostrou para {nome}," if pede and not passo.alvo else f"em “{nome}”"
            self._pedir_para_gravar(j, f"Clicar {onde} em {j['title']}?", f"cliquei em {nome}")
            self.mao.trazer_para_frente(j["id"])
        tela, antes = self._ler(j["id"]), {k["id"] for k in self.mao.janelas()}
        self._clique(j, x, y, vezes=2 if passo.duplo else 1)
        self.vez.terminei()
        return self._depois(self._apelido(j["id"]), set(tela.textos), antes, tela, clicou=True)

    # --- “faz pra eu ver” ---

    def ensinar_como(self, nome: str, pedido: str = "") -> Licao | None:
        """A pessoa faz a tarefa uma vez. None se ela desistir ou não quiser guardar."""
        from .. import figura

        olheiro = Olheiro(
            self.mao,
            self._ler,
            lambda j: not self._nossa(j) and self._pode_olhar(j),
            self._programa,
            lambda j: figura.da_janela(self.mao, j),
            figura.recortar,
            self._escrito_na_foto,
        )
        terminou = self.acompanhar(f"Faz pra eu ver: {nome}", olheiro)
        self.vez.terminei()
        passos = [self._decidir_o_que_muda(p, pedido or nome) for p in olheiro.passos] if terminou else []
        if not passos:
            return None
        titulos = {p.janela: self._titulo_da_aula(p.janela, passos) for p in passos}
        passos = [replace(p, janela=titulos[p.janela]) for p in passos]
        passos = _marcar_o_que_abre(_juntar_enter(passos))
        nome = generalizar(nome, (p.valor for p in passos if p.muda))
        programa = Counter(p.programa for p in passos).most_common(1)[0][0]
        passos = [replace(p, programa="" if p.programa == programa else p.programa) for p in passos]
        linhas = [(f"{i}.", p.descrever()) for i, p in enumerate(passos, 1)]
        if len(linhas) > 13:  # o cartão precisa caber na tela
            linhas = [*linhas[:12], ("", f"… e mais {len(linhas) - 12} passos")]
        if olheiro.menu_do_direito:
            linhas.append(("Atenção", "o menu do botão direito eu ainda não abro sozinho. Nessa hora, vou pedir ajuda"))
        if olheiro.perdidos:
            linhas.append(("Atenção", "perdi um clique. Se faltar um passo, responda Não e faça de novo, mais devagar"))
        fixos = [p for p in passos if p.acao == "escrever" and not p.muda and p.valor not in ("sim", "não")]
        decisao = self.autorizar(f"Aprendi a {nome}. Guardo assim?", linhas, "perguntar" if fixos else "")
        if not decisao:
            return None
        if decisao == "sempre":  # o que parecia fixo muda também
            passos = [replace(p, muda=True) if p in fixos else p for p in passos]
        return self.licoes.guardar(Licao("como", (nome,), programa, passos[0].janela, tuple(passos)))

    @staticmethod
    def _titulo_da_aula(titulo: str, passos: list[Passo]) -> str:
        return generalizar(titulo, (p.valor for p in passos if p.acao == "escrever" and len(p.valor) > 3))

    def _pode_olhar(self, j: dict) -> bool:
        try:
            self._impedir(j)
        except NaoDeu:
            return False
        return True

    @staticmethod
    def _decidir_o_que_muda(passo: Passo, pedido: str) -> Passo:
        """Muda a cada vez: o que a pessoa citou, número, data e o que é próprio de cada lançamento."""
        from .ferramentas import AVISAR, IMPORTANTE, NUMERICO

        if passo.acao != "escrever" or passo.valor in ("sim", "não"):
            return passo
        nome, valor, dito = normalizar(passo.alvo), normalizar(passo.valor), normalizar(pedido)
        proprio = any(padrao.search(nome) for padrao in (IMPORTANTE, NUMERICO, AVISAR, DE_CADA_CASO))
        citado = valor and (f" {valor} " in f" {dito} " or numeros(passo.valor) & numeros(pedido))
        comprido = sum(c.isdigit() for c in valor) >= 4 or len(valor.split()) >= 4
        return replace(passo, muda=bool(proprio or citado or comprido))

    # --- repetir ---

    def _seguir_licao(self, licao: str, valores: list, do_passo: int = 1) -> dict:
        ensinada = self.codigos.get(licao.strip().lower())
        if not ensinada:
            raise NaoDeu("não conheço essa lição. As que servem para o pedido vêm em <licoes>")
        return self.repetir(ensinada, {normalizar(v["campo"]): str(v["valor"]) for v in valores}, int(do_passo))

    def repetir(self, licao: Licao, valores: dict[str, str], do_passo: int = 1) -> dict:
        passos, total = licao.passos, len(licao.passos)
        i = max(1, min(total, do_passo)) - 1
        valores, de_fora = _conferir_valores(passos, i, valores)
        saida: dict = {}
        devendo: dict[
            str, tuple[str, str]
        ] = {}  # o que o programa ainda não preencheu: a janela, e depois de qual campo
        while i < total:
            if self.parou():
                raise NaoDeu(f"parei antes do passo {i + 1} de {total}, a pedido da pessoa")
            passo, feitos = passos[i], 1
            if passo.acao != "escrever" and not passo.calcula:
                self._cobrar(devendo, f"parei antes do passo {i + 1} de {total} ({passo.descrever()})", i + 1)
            self.avisar(f"Passo {i + 1} de {total}: {passo.descrever()}")
            try:
                if passo.acao == "completar":
                    j, tela = self._janela_do_passo(licao, passo, lambda t: True)
                    falta = _o_que_falta(passo, self._por_o_cursor(j, tela, passo))
                    seguinte = f"Depois siga com do_passo {i + 2}" if i + 1 < total else "É o último passo"
                    # Vai a leitura da janela certa: a do passo anterior pode ser a que ficou atrás.
                    feito = {"passos_feitos": i, "de": total, "agora_e_com_voce": f"{falta}. {seguinte}"}
                    feito |= {"ainda_nao_escrevi": de_fora} if de_fora else {}
                    self.telas[self._apelido(j["id"])] = tela = self._ler(j["id"])
                    return {**feito, **self._descrever(tela)}
                if passo.acao == "escrever":
                    juntos = []
                    for p in passos[i:]:
                        if p.acao != "escrever" or p.janela != passo.janela:
                            break
                        juntos.append(p)
                        if p.depois or p.calcula:
                            break
                    devendo |= self._escrever_da_licao(licao, juntos, valores)
                    feitos = len(juntos)
                    for feito in self.lancamentos.values():
                        feito.avisada, feito.ensinado = not feito.palpites, True
                else:
                    saida = self._agir_da_licao(licao, i)
            except (NaoDeu, ErroMao) as erro:
                raise NaoDeu(
                    f"parei no passo {i + 1} de {total} ({passo.descrever()}): {erro}. Resolva esse passo e continue "
                    f"com do_passo {i + 2}, ou use pedir_para_mostrar se a tela mudou"
                ) from None
            i += feitos
        self._cobrar(devendo, "escrevi tudo, mas ainda falta conferir", total)
        return {**saida, "feito": True, "passos": total}

    def _janela_do_passo(self, licao: Licao, passo: Passo, serve: Callable[[Tela], bool]) -> tuple[dict, Tela]:
        """Espera a janela do passo aparecer, já com o que ele usa e sem outra por cima."""
        limite, vista, lidas, travada = time.monotonic() + ABRE, False, set(), ""
        while True:
            achadas = [
                j
                for j in self.mao.janelas()
                if self._programa(j) == (passo.programa or licao.programa)
                and not j.get("minimized")
                and mesma_janela(passo.janela, j.get("title", ""))
            ]
            achadas.sort(key=lambda j: (not j.get("is_focused"), len(j.get("title", ""))))
            for j in achadas:
                self._impedir(j)
                vista = True
                tela = self._ler(j["id"], de_novo=j["id"] in lidas)  # o nome desenhado pode ter escapado do leitor
                lidas.add(j["id"])
                if serve(tela):
                    if not bloqueada(j["id"]):
                        return j, tela
                    travada = j["id"]
            if time.monotonic() > limite or self.parou():
                break
            time.sleep(0.4)
        if travada:
            self._nada_por_cima(travada)  # diz qual está por cima
        if vista:
            raise NaoDeu(f"não achei {passo.alvo or 'esse ponto'} em {passo.janela}")
        raise NaoDeu(f"a janela “{passo.janela or passo.programa or licao.programa}” não está aberta")

    def _por_o_cursor(self, j: dict, tela: Tela, passo: Passo) -> str | None:
        """Nos itens, clica na célula em que a pessoa começou e diz o nome dela. None se não der para ter certeza."""
        if passo.alvo != ITENS:
            return None
        if not passo.lugar:  # ela chegou à tabela com o Enter do campo anterior, e agora também
            onde = foco_em() if j.get("is_focused") else None
            return "" if onde and tela.numa_tabela(*onde) else None
        x, y = passo.lugar.na_tela(j["bounds"])
        if not tela.numa_tabela(x, y):
            return None  # a janela mudou de tamanho, ou a tabela não se identifica: a IA procura pela imagem
        self._preparar(j)
        self.quadro.pulso(x, y)
        self._clique(j, x, y)
        self.vez.terminei()
        foco = self._ler(j["id"]).foco
        return foco[1] if foco else ""

    def _campo_do_passo(self, j: dict | None, tela: Tela, passo: Passo) -> Campo | None:
        if passo.alvo:
            igual = next((c for c in tela.campos if normalizar(c.rotulo) == normalizar(passo.alvo)), None)
            return igual or _quase_igual(tela, passo.alvo)
        if not j or not passo.lugar:
            return None
        achado = controle_em(tela, *passo.lugar.na_tela(j["bounds"]))
        return achado if isinstance(achado, Campo) else None

    def _escrever_da_licao(
        self, licao: Licao, passos: list[Passo], valores: dict[str, str]
    ) -> dict[str, tuple[str, str]]:
        """Devolve o que o programa devia preencher em seguida e ainda não preencheu."""
        com_nome = [p for p in passos if p.alvo]
        j, tela = self._janela_do_passo(
            licao, passos[0], lambda t: bool(t.campos) and all(self._campo_do_passo(None, t, p) for p in com_nome)
        )
        campos, apagados, trocam = [], set(), set()
        for p in passos:
            campo = self._campo_do_passo(j, tela, p)
            if not campo:
                raise NaoDeu(f"não achei o campo {p.alvo or 'sem nome'}")
            valor = valores.get(normalizar(p.alvo), p.valor) if p.alvo else p.valor
            campos.append({"campo": campo.id, "valor": valor})
            apagados |= set() if valor else {campo.rotulo}
            trocam |= {campo.rotulo} if p.alvo in p.calcula else set()
        self.telas[self._apelido(j["id"])] = tela
        feito = self._preencher(self._apelido(j["id"]), campos)
        if lancamento := self.lancamentos.get(j["id"]):  # o que foi em branco aparece no cartão
            lancamento.apagados |= apagados
        # Ao ensinar, o código virou o nome no próprio campo: ali outro texto é o certo, e a pessoa o vê no cartão.
        errados = [c for c in feito["campos"] if not c["conferido"] and not (c["ficou"] and c["nome"] in trocam)]
        if errados:
            raise NaoDeu("; ".join(f"{c['nome']}: {c['motivo']}" for c in errados))
        faltam, releu = self.pendentes.pop(j["id"], (set(), True))
        if faltam := faltam - trocam:
            self.pendentes[j["id"]] = faltam, releu
        parados = self._sair_do_campo(j["id"], passos, valores, {c.rotulo: c.valor.strip() for c in tela.campos})
        alvo = passos[-1].alvo
        if alvo in parados:
            valor = valores.get(normalizar(alvo), passos[-1].valor)
            raise NaoDeu(f"o programa não reconheceu “{valor}” em {alvo}. Pergunte à pessoa")
        return {nome: (j["id"], alvo) for nome in parados}

    def _sair_do_campo(
        self, id_: str, passos: list[Passo], valores: dict[str, str], antes: dict[str, str]
    ) -> list[str]:
        """Muito sistema só busca o cliente ou calcula o total quando se sai do campo. Então ele sai, como a pessoa."""
        ultimo, nomes = passos[-1], passos[-1].calcula
        if ultimo.depois:
            self._teclar_no_campo(id_, ultimo)
        proprio = {ultimo.alvo: valores.get(normalizar(ultimo.alvo), ultimo.valor)} if ultimo.alvo in nomes else {}
        if any(map(str.isalpha, "".join(proprio.values()))):  # só código tem de virar nome. Nome fica como está
            nomes, proprio = tuple(n for n in nomes if n != ultimo.alvo), {}
        parados = self._parados(id_, nomes, antes | proprio) if nomes else []
        if parados:  # escrever direto não bastou: digita, como ela digitou
            for p in passos:
                self._teclar_no_campo(id_, p, valores.get(normalizar(p.alvo), p.valor))
            parados = self._parados(id_, nomes, proprio)
        return parados

    def _parados(self, id_: str, nomes: Iterable[str], antes: dict[str, str]) -> list[str]:
        """Os campos que continuam vazios ou com o valor de antes, depois de dar um tempo ao programa. Se ele já
        preencheu algum, o resto não demora: ou veio junto, ou depende de um campo mais adiante."""
        comecou, veio = time.monotonic(), 0.0
        while True:
            agora = {c.rotulo: c.valor.strip() for c in self._ler(id_).campos}
            parados = [n for n in nomes if agora.get(n, "?") in ("", antes.get(n, ""))]
            veio = veio or (time.monotonic() if len(parados) < len(tuple(nomes)) else 0.0)
            limite = veio + JUNTO if veio else comecou + CALCULA
            if not parados or time.monotonic() > limite or self.parou():
                return parados
            time.sleep(0.2)

    def _cobrar(self, devendo: dict[str, tuple[str, str]], onde: str, passo: int) -> None:
        """Quem ensinou rápido fez o total aparecer antes de dar para ver de que campo ele veio. Por isso a cobrança é
        só aqui: acabou de escrever, e o programa já tinha de ter preenchido tudo."""
        for id_, alvo in dict.fromkeys(devendo.values()):
            nomes = [n for n, de_onde in devendo.items() if de_onde == (id_, alvo)]
            if parados := self._parados(id_, nomes, {}):
                raise NaoDeu(
                    f"{onde}: depois de {alvo}, o programa devia preencher {', '.join(parados)}, e não preencheu. O "
                    f"valor pode estar errado: pergunte à pessoa, corrija esse campo e continue com do_passo {passo}"
                )
        devendo.clear()

    def _teclar_no_campo(self, id_: str, passo: Passo, valor: str | None = None) -> None:
        """Entra no campo, digita se for para digitar e sai com a tecla que a pessoa usou."""
        j = self._preparar(self._janela(id_))
        campo = self._campo_do_passo(j, self._ler(id_), passo)
        if not campo:
            return
        if valor is not None and campo.tipo == "texto":
            self._teclar(j, campo, valor, passo.depois or "tab")
        else:
            self.mao.focar(campo.ref)
            self.mao.teclas(passo.depois or "tab", id_, trazer=False)
        self.vez.terminei()
        time.sleep(0.2)

    def _agir_da_licao(self, licao: Licao, i: int) -> dict:
        passo, anterior = licao.passos[i], licao.passos[i - 1] if i else None
        if passo.acao == "teclas" and passo.calcula:
            return self._enter_que_preenche(licao, passo)
        if passo.acao == "teclas":
            j, tela = self._janela_do_passo(licao, passo, lambda t: True)
            campo = self._campo_do_passo(j, tela, anterior) if _dentro_do_campo(anterior, passo) else None
            if campo:
                self._preparar(j)
                self.mao.focar(campo.ref)  # escrever não leva o cursor, e este Enter foi dado dentro do campo
                self.vez.terminei()
            return self._apertar_teclas(self._apelido(j["id"]), passo.alvo)
        pede = _pode_gravar(licao.passos, i)
        if passo.lugar:
            j, _ = self._janela_do_passo(licao, passo, lambda t: True)
            return self._clicar_no_lugar(j, passo, passo.alvo or licao.nome, pede)
        j, tela = self._janela_do_passo(licao, passo, lambda t: bool((b := t.botao(passo.alvo)) and not b.travado))
        if passo.duplo and (caixa := tela.botao(passo.alvo).caixa):
            self._preparar(j)
            if pede:
                self._pedir_para_gravar(j, f"Dois cliques em “{passo.alvo}” em {tela.titulo}?", "dei os dois cliques")
                self.mao.trazer_para_frente(j["id"])
            antes = {k["id"] for k in self.mao.janelas()}
            self._clique(j, caixa.x + caixa.largura / 2, caixa.meio, vezes=2)
            self.vez.terminei()
            return self._depois(self._apelido(j["id"]), set(tela.textos), antes, tela)
        return self._clicar(self._apelido(j["id"]), passo.alvo, so_abre=passo.abre, pede=pede)

    def _enter_que_preenche(self, licao: Licao, passo: Passo) -> dict:
        """Enter num campo vazio para o programa pôr ali o número do pedido. Não grava nada: ao ensinar, a pessoa
        continuou preenchendo a mesma tela. Mas com um número já escrito, Enter abriria aquele registro."""
        como = Passo("escrever", passo.calcula[0], passo.janela, programa=passo.programa)
        j, tela = self._janela_do_passo(licao, como, lambda t: self._campo_do_passo(None, t, como) is not None)
        if valor := self._campo_do_passo(None, tela, como).valor.strip():
            raise NaoDeu(f"{como.alvo} já está com {valor}, e ao ensinar estava vazio até o Enter")
        self._teclar_no_campo(j["id"], replace(como, depois=passo.alvo))
        if self._parados(j["id"], passo.calcula, {}):
            raise NaoDeu(f"apertei {passo.alvo} em {como.alvo}, e o programa não preencheu")
        return {}

    # --- a correção no cartão ---

    def corrigir_na_tela(self, j: dict, tela: Tela) -> list[Licao]:
        """A pessoa arruma os campos, e a diferença vira lição. Número e data são só daquele caso."""
        if not self.acompanhar("Arrume na tela, que eu aprendo. Toque em Pronto quando acabar.", None):
            raise NaoDeu("a pessoa desistiu de corrigir. Pergunte o que mudar")
        self.vez.terminei()
        depois = self._ler(j["id"])
        novos = {c.rotulo: c.valor.strip() for c in depois.campos if c.rotulo}
        titulo, licoes = self._titulo_fixo(tela.titulo, depois), []
        for c in tela.campos:
            de, para = c.valor.strip(), novos.get(c.rotulo, "")
            if not c.rotulo or not de or not para or normalizar(de) == normalizar(para):
                continue
            if c.tipo in ("marcar", "opcao") or not any(x.isalpha() for x in para) or _e_numero(de):
                continue
            licao = Licao("valor", (), self._programa(j), titulo, campo=c.rotulo, de=de, para=para)
            licoes.append(self.licoes.guardar(licao))
        return licoes

    def _como_ensinado(self, j: dict, titulo: str, campo: Campo, valor: str) -> str:
        """O valor certo, se a pessoa já corrigiu este. Insistir no mesmo pedido vale: ela pode querer o outro."""
        chave = (normalizar(campo.rotulo), normalizar(valor))
        if chave in self.trocados:
            return valor
        for x in self.licoes.valores(self._programa(j), titulo):
            if (normalizar(x.campo), normalizar(x.de)) == chave:
                self.trocados.add(chave)
                return x.para
        return valor


def _quase_igual(tela: Tela, nome: str) -> Campo | None:
    """Nome lido da imagem pode vir com uma letra trocada: “Cliente” num dia, “Cliehte” no outro."""
    nome = normalizar(nome)
    notas = [(SequenceMatcher(None, nome, normalizar(c.rotulo)).ratio(), i) for i, c in enumerate(tela.campos)]
    notas = sorted((n for n in notas if tela.campos[n[1]].origem == "imagem"), reverse=True)
    sozinho = len(notas) < 2 or notas[0][0] - notas[1][0] > 0.1
    return tela.campos[notas[0][1]] if len(nome) > 4 and notas and notas[0][0] >= 0.8 and sozinho else None


def _conferir_valores(passos: tuple[Passo, ...], do: int, valores: dict[str, str]) -> tuple[dict[str, str], dict]:
    """Antes de começar: nada faltando, nada em branco por descuido e nada do pedido perdido no caminho."""
    valores = {nome: v for nome, v in valores.items() if v.strip()}  # vazio é valor que faltou
    valores = {nome: "" if normalizar(v) == "em branco" else v for nome, v in valores.items()}
    faltam = [p.alvo for p in passos[do:] if p.acao == "escrever" and p.muda and normalizar(p.alvo) not in valores]
    if faltam:
        nomes = ", ".join(dict.fromkeys(nome or "um campo sem nome" for nome in faltam))
        raise NaoDeu(
            f"falta o valor de {nomes}. Pergunte à pessoa e mande em valores. Só se ela disser que fica vazio, mande "
            "“em branco”"
        )
    sabe = {normalizar(p.alvo): p.alvo for p in passos if p.acao == "escrever" and p.alvo}
    de_fora = {nome: v for nome, v in valores.items() if nome not in sabe}
    if de_fora and not any(p.acao == "completar" for p in passos):
        so = f"só em {', '.join(sabe.values())}" if sabe else "em campo nenhum"
        raise NaoDeu(
            f"não comecei: esta lição não escreve em {', '.join(de_fora)}, {so}, e gravaria sem isso. Se a pessoa "
            "pediu para escrever isso, faça a tarefa com preencher e clicar, na mesma ordem, ou pergunte se vai sem. "
            "Se ela só citou para identificar, mande de novo sem isso"
        )
    return valores, de_fora


def _o_que_falta(passo: Passo, cursor: str | None) -> str:
    """O que a IA faz num passo que muda a cada vez e não cabe num campo com nome."""
    if cursor is not None:
        onde = f", “{cursor}”" if cursor else ""
        return f"o cursor já está na célula em que a pessoa começou{onde}: escreva os itens com digitar_tabela"
    if passo.alvo == NA_TABELA:
        exemplo = f". Ao ensinar, a pessoa clicou em “{passo.valor}”" if passo.valor else ""
        return f"escolha na tabela o que a pessoa pediu{exemplo}"
    prontas = {
        ITENS: "escreva os itens na tabela: clique na primeira célula vazia e use digitar_tabela",
        SEM_CAMPO: "aqui a pessoa escreveu num lugar sem nome, onde o cursor já deve estar. Use digitar ou "
        "digitar_tabela com o que ela pediu e confira com olhar",
        SENHA: "a senha é com a pessoa: peça para ela digitar e avisar quando terminar",
    }
    return prontas.get(passo.alvo, passo.alvo)


def _pode_gravar(passos: tuple[Passo, ...], i: int) -> bool:
    """Depois de escrever, o clique que fecha a tarefa costuma gravar, mesmo que o nome do botão não diga. E de um ponto
    sem nome nunca se sabe. Se um cartão já passou depois do que foi escrito, fechar a janela não pede outro."""
    from .ferramentas import TECLAS_LIVRES
    from .mesa import GRAVAM, TECLAS_COM_LICENCA, TECLAS_F

    passo, escreve = passos[i], ("escrever", "completar")
    if passo.acao != "clicar" or passo.abre:
        return False
    if not passo.alvo:
        return any(p.acao in escreve for p in passos[:i])
    if i + 1 < len(passos):
        return False
    for p in reversed(passos[:i]):
        if p.acao in escreve:
            return True
        if p.acao == "teclas" and not p.calcula and p.alvo not in (TECLAS_LIVRES | TECLAS_COM_LICENCA) - TECLAS_F:
            return False
        if p.acao == "clicar" and not p.abre and (not p.alvo or set(normalizar(p.alvo).split()) & GRAVAM):
            return False
    return False


def _dentro_do_campo(anterior: Passo | None, passo: Passo) -> bool:
    """Este Enter foi dado com o cursor ainda no campo que ela acabou de escrever?"""
    if not anterior or anterior.acao != "escrever" or anterior.depois:
        return False
    return passo.alvo == "enter" and anterior.janela == passo.janela


def _juntar_enter(passos: list[Passo]) -> list[Passo]:
    """Enter que só passou para o campo seguinte faz parte do campo: não é um passo à parte, nem pede cartão.

    Se depois dele não veio outro campo nem o botão de gravar, foi ele que gravou, e continua como passo."""
    from .mesa import GRAVAM

    enter = ("teclas", "enter")
    saida, escritos = [], set()
    for i, p in enumerate(passos):
        if (p.acao, p.alvo) != enter:
            escritos |= {(p.janela, p.alvo)} if p.acao == "escrever" else set()
            saida.append(p)
            continue
        ultimo_da_fila = i + 1 == len(passos) or (passos[i + 1].acao, passos[i + 1].alvo) != enter
        q = next((q for q in passos[i + 1 :] if (q.acao, q.alvo) != enter), None)
        anda = bool(q) and q.janela == p.janela
        anda = anda and (
            q.acao == "completar"
            or q.acao == "escrever"
            and (q.janela, q.alvo) not in escritos
            or q.acao == "clicar"
            and bool(set(normalizar(q.alvo).split()) & GRAVAM)
        )
        antes = saida[-1] if saida else None
        anda = anda and not (antes and antes.alvo == NA_TABELA)  # Enter na linha escolhida costuma abrir o registro
        no_campo = antes is not None and antes.acao == "escrever" and antes.janela == p.janela and not antes.depois
        if p.calcula:
            saida.append(p if anda else replace(p, calcula=()))  # fez o programa pôr ali o número do pedido
        elif no_campo and (anda or not ultimo_da_fila):
            saida[-1] = replace(antes, depois="enter")
        elif not anda:
            saida.append(p)
    return saida


def _marcar_o_que_abre(passos: list[Passo]) -> list[Passo]:
    """“Baixar título” num menu só abre a tela, e pedir cartão ali seria à toa. A prova: logo depois a pessoa preencheu
    campos em outra janela, e nesta não tinha preenchido nada."""
    from .mesa import GRAVAM

    saida, escritas = [], set()
    for i, p in enumerate(passos):
        if p.acao in ("escrever", "completar"):
            escritas.add(p.janela)
        seguinte = passos[i + 1] if i + 1 < len(passos) else None
        abre = p.acao == "clicar" and bool(p.alvo) and p.janela not in escritas and seguinte is not None
        abre = abre and (seguinte.acao in ("escrever", "completar") or bool(seguinte.calcula))
        abre = abre and seguinte.janela != p.janela
        abre = abre and (set(normalizar(p.alvo).split()) & GRAVAM) <= NOME_DE_TELA
        saida.append(replace(p, abre=abre))
    return saida


def _e_numero(texto: str) -> bool:
    limpo = texto.replace("R$", "").strip()
    return bool(limpo) and all(c.isdigit() or c in ".,/-: " for c in limpo)
