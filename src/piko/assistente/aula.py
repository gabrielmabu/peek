"""A aula na tela: a lista dos passos, o que a pessoa diz enquanto ensina e a conferência antes de guardar.

É a parte do Assistente que fala com o painel. Quem ensina fica com a mão no programa: por isso dá para fazer tudo sem
tocar na lista, e ela só serve para acompanhar e corrigir.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from PySide6.QtCore import QTimer

from ..licoes import Licao, Passo, etapas
from ..texto import normalizar
from .atencao import resposta
from .ensino import pode_mudar, trocar_o_que_muda
from .rapido import passo_dito

PRONTO = {"pronto", "acabei", "terminei", "ja acabei", "ja terminei", "e isso", "e so isso", "so isso", "pronto acabei"}
GUARDA = PRONTO | {
    "guarda",
    "guardar",
    "pode guardar",
    "salva",
    "pode salvar",
    "guarda assim",
    "esta certo",
    "ta certo",
}
LARGA_ISSO = {"cancela", "cancelar", "esquece", "deixa pra la", "desisto"}
NA_TELA = 7000  # milissegundos que a lista ainda fica depois de tudo pronto
ESPERA_ELA = 300_000  # e depois de parar no meio, para ela arrumar o que falta e tocar em Continuar


class Aula:
    """`olheiro`: quem está anotando os passos. `revisao`: [nome, passos], enquanto ela confere."""

    def _preparar_aula(self) -> None:
        self.ensinando = False
        self.olheiro = None
        self.revisao: list | None = None
        self.nomeando: int | None = None  # a etapa que está ganhando outro nome. -1: a tarefa
        self.painel.respondeu.connect(self._no_painel)
        self.painel.pediu_passo.connect(lambda: self._pedir_ao_olheiro("novo", ""))
        self.painel.apagou.connect(self._apagar_passos)
        self.painel.nomeou.connect(self._nomear)
        self.painel.trocou.connect(self._trocar_o_que_muda)
        self.avatar.mudou_de_lugar.connect(self.painel.acompanhar)
        self.pede_aula.connect(self._abrir_aula)
        self.pede_conferir.connect(self._abrir_conferencia)
        self.passos_vistos.connect(self._ver_passos)
        self.licao_andou.connect(self._ver_andamento)
        self.some_painel = QTimer(self, singleShot=True)
        self.some_painel.timeout.connect(self._fechar_painel)

    # --- enquanto ela faz ---

    def acompanhar(self, titulo: str, olheiro) -> bool:
        """A pessoa mexe no programa até tocar em Pronto. Falso se ela desistir."""
        self._sim = False
        self._decidiu.clear()
        self.ensinando, self.olheiro = True, olheiro
        if self.observador:
            self.observador.desligar()  # os dois olhariam os mesmos cliques
        self.pede_aula.emit(titulo, bool(olheiro))
        try:
            if olheiro:
                olheiro.contar = lambda passos: self.passos_vistos.emit((list(passos), olheiro.titulo_novo))
                self._falar("Estou olhando. Faz do seu jeito, e no fim toque em Pronto.")
                olheiro.comecar()
            else:
                self._falar(titulo)
            self._esperar_a_pessoa()
        finally:
            if olheiro:
                if not olheiro.fila.empty():  # num computador lento, a pessoa acaba antes de ele entender tudo
                    self._falar("Um instante, estou anotando os passos.")
                olheiro.terminar()
            self.ensinando, self.olheiro = False, None
            if self.observador and self.config.observar:
                self.observador.ligar()
        return bool(self._sim)

    def _abrir_aula(self, titulo: str, com_passos: bool) -> None:
        self._ao_decidir = None  # uma oferta aberta sai da frente
        self.avatar.mudar("ouvindo")
        if not com_passos:
            dica = "Ou diga “pronto”" if self.ouvido and self.ouvido.vivo and not self.nuvem else ""
            self.balao.perguntar(titulo, [], "", dica, ("Cancelar", "Pronto"))
            return
        self.balao.hide()
        self.some_painel.stop()
        self.painel.acompanhar(self.avatar)
        ouvindo = self.ouvido and (self.ouvido.vivo or self.conversa) or self.celular and self.celular.presente
        self.painel.ensinar(titulo, bool(ouvindo))

    def _ver_passos(self, visto: tuple[list[Passo], str | None]) -> None:
        if self.ensinando and self.painel.modo == "ensinando":
            self.painel.atualizar(*visto)

    def _no_painel(self, resposta_dela: str) -> None:
        if self.painel.modo == "fazendo":
            self._esconder_atividade()
            return
        if self.painel.modo == "repetindo":
            if self.ocupado:
                self.interromper()
            elif resposta_dela == "sim":
                self.pedir("continua")
            else:
                self._fechar_painel()
            return
        if self.painel.modo == "ensinando":
            if resposta_dela == "sim":
                self.painel.dizer("Um instante, estou terminando de anotar…")
            else:
                self._fechar_painel()
        self.decidir(resposta_dela)

    def _fechar_painel(self) -> None:
        self.some_painel.stop()
        self.painel.fechar()
        self._mostrar_atividade()  # a aula ou a lição só tinha tomado o lugar dela

    # --- mexer na lista ---

    def _pedir_ao_olheiro(self, *ordem) -> None:
        if self.olheiro:
            self.olheiro.pedir(*ordem)

    def _apagar_passos(self, quais: list[int]) -> None:
        if self.revisao:
            nome, passos = self.revisao
            self.revisao[1] = _sem(passos, quais)
            self.painel.atualizar(self.revisao[1], None)
            return
        for i in sorted(quais, reverse=True):
            if i < len(self.painel.passos):
                self._pedir_ao_olheiro("apagar", i, self.painel.passos[i])

    def _trocar_o_que_muda(self, i: int) -> None:
        if self.revisao and pode_mudar(p := self.revisao[1][i]):
            self.revisao[1][i] = trocar_o_que_muda(p)
            self.painel.atualizar(self.revisao[1], None)

    def _nomear(self, etapa: int) -> None:
        """Ela tocou no nome: abre a caixa de escrever com ele dentro."""
        juntos = etapas(self.painel.passos)
        atual = self.painel.nome.toolTip() if etapa < 0 else juntos[etapa][0] if etapa < len(juntos) else ""
        self.nomeando = etapa
        self.escrever.abrir(self.avatar, False, "O nome da tarefa" if etapa < 0 else "O nome deste passo", focar=True)
        self.escrever.linha.setText(atual)
        self.escrever.linha.selectAll()
        self.painel.folga = self.escrever.height() + 6
        self.painel.acompanhar()

    def _escreveu_nome(self, texto: str) -> None:
        etapa, self.nomeando = self.nomeando, None
        self._dar_nome(etapa, " ".join(texto.split())[:80])

    def _dar_nome(self, etapa: int, nome: str) -> None:
        if not nome:
            return
        if etapa < 0:
            self.painel.chamar(nome)
            if self.revisao:
                self.revisao[0] = nome
            elif self.olheiro:
                self.nome_da_aula = nome
            elif self.atividade:
                self.atividade.nome = nome
            return
        juntos = etapas(self.painel.passos)
        if etapa >= len(juntos):
            return
        i = juntos[etapa][1][0]
        if self.revisao:
            self.revisao[1][i] = replace(self.revisao[1][i], etapa=nome)
            self.painel.atualizar(self.revisao[1], None)
        else:
            self._pedir_ao_olheiro("nome", i, nome)

    def _na_aula(self, texto: str) -> None:
        """O que ela diz enquanto ensina: “segundo passo, abrir o Saibweb”, “apaga esse passo” ou “pronto”."""
        dito = normalizar(texto)
        if self.revisao:
            decisao = resposta(texto)
            if dito in GUARDA or decisao is not None:
                self.decidir("nao" if decisao is False and dito not in GUARDA else "sim")
            return
        if dito in PRONTO or dito in LARGA_ISSO:
            self._no_painel("sim" if dito in PRONTO else "nao") if self.olheiro else self.decidir(
                "sim" if dito in PRONTO else "nao"
            )
            return
        if not self.olheiro or not (passo := passo_dito(texto)):
            return
        o_que, numero, nome = passo
        juntos = etapas(self.painel.passos)
        if o_que == "apagar":
            if juntos:
                self._apagar_passos(juntos[-1][1])
        elif 0 < numero <= len(juntos):
            self._dar_nome(numero - 1, nome)  # ela fez, e depois contou o que era
        else:
            self._pedir_ao_olheiro("novo", nome)

    # --- conferir ---

    def conferir_aula(self, nome: str, passos: list[Passo], avisos: list[str]) -> tuple[str, list[Passo]] | None:
        """Antes de guardar, ela vê o que ele entendeu: apaga, troca nomes e diz o que muda a cada vez."""
        self.revisao = [self.nome_da_aula or nome, list(passos)]
        self.nome_da_aula = ""
        self._sim = False
        self._decidiu.clear()
        self.pede_conferir.emit(avisos)
        self._falar("Aprendi assim. Posso guardar?")
        try:
            self._esperar_a_pessoa()
        finally:
            (nome, passos), self.revisao = self.revisao, None
        return (nome, passos) if self._sim else None

    def _abrir_conferencia(self, avisos: list[str]) -> None:
        if self.revisao:
            self.avatar.mudar("ouvindo")
            self.painel.conferir(*self.revisao, avisos)

    # --- enquanto ele repete ---

    def _ver_andamento(self, licao: Licao, i: int, estado: str) -> None:
        self.some_painel.stop()
        if estado == "espera":  # a vez é dela, e a lista poderia estar bem em cima do botão de entrar
            self.painel.hide()
            return
        parada = self.painel.sim.text() and estado == "agora"
        if self.painel.modo != "repetindo" or self.painel.passos != list(licao.passos) or parada:
            self.painel.acompanhar(self.avatar)
            self.painel.repetir(licao.nome, licao.passos)
        self.painel.show()
        self.painel.andar(i, estado)
        if estado == "agora":
            self.painel.dizer(f"{i + 1} de {len(licao.passos)}: {licao.passos[i].descrever()}")
        elif estado == "pronto":
            self.painel.dizer("Tudo feito.")
            self.some_painel.start(NA_TELA)

    def _acabou_a_licao(self, texto: str = "") -> None:
        """O pedido terminou. Se ele parou no meio, a lista fica, para ela ver onde foi."""
        if self.painel.modo == "repetindo" and not self.some_painel.isActive():
            if self.ferramentas and self.ferramentas.parada:
                self.painel.parar(texto)
            else:  # a IA fez o resto do jeito dela
                self.painel.dizer(texto)
                self.painel.nao.setText("Fechar")
            self.some_painel.start(ESPERA_ELA)


def _sem(passos: Sequence[Passo], quais: list[int]) -> list[Passo]:
    """Sem esses passos. O nome da etapa fica com o primeiro que sobrou dela."""
    fica = []
    for _, posicoes in etapas(passos):
        titulo = passos[posicoes[0]].etapa
        sobraram = [passos[i] for i in posicoes if i not in quais]
        if sobraram:
            fica += [replace(sobraram[0], etapa=titulo), *sobraram[1:]]
    return fica
