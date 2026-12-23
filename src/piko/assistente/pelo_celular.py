"""A parte do Assistente que atende pelo celular: o QR code, os pedidos que chegam e o que aparece na página.

Para o Piko, quem fala pelo celular é a pessoa: o botão de lá vale como o clique de cá. A página só vê o que já está na
tela do computador: a conversa, o cartão aberto e a lista dos passos.
"""

from __future__ import annotations

import contextlib
from collections import deque

from PySide6.QtCore import QBuffer, QIODevice, QTimer

from ..licoes import etapas
from ..texto import normalizar
from .atencao import PARAR, resposta, tirar_nome
from .celular import Celular, enderecos, nova_chave
from .config import apagar_chave, guardar_chave, ler_chave
from .janelas import LigarCelular

GUARDA = 14  # falas que ficam na página
MAIOR_FALA = 2000


class PeloCelular:
    def _preparar_celular(self) -> None:
        self.celular: Celular | None = None
        self.fio: deque = deque(maxlen=GUARDA)  # [voce ou piko, o que foi dito]
        self.do_celular.connect(self._do_celular)
        self.contador = QTimer(self)
        self.contador.timeout.connect(self._contar_ao_celular)

    # --- ligar e desligar ---

    def ligar_celular(self) -> bool:
        if self.celular:
            return True
        chave = ler_chave("celular") or nova_chave()
        novo = Celular(chave, self.do_celular.emit, self._icone_da_pagina())
        try:
            novo.ligar()
        except OSError as erro:
            self.registro.exception("celular")
            self.balao.mostrar("", f"Não consegui abrir a porta para o celular: {erro}.", 12)
            return False
        with contextlib.suppress(Exception):  # sem cofre, a chave vale até fechar o Piko
            guardar_chave(chave, "celular")
        self.celular = novo
        self.config.celular = True
        self.config.salvar()
        self.contador.start(200)
        return True

    def desligar_celular(self) -> None:
        """Esquece a chave: o endereço que ficou no celular deixa de valer."""
        self.contador.stop()
        if self.celular:
            self.celular.desligar()
            self.celular = None
        apagar_chave("celular")
        self.config.celular = False
        if self.config.escuta == "celular":
            self.config.escuta = ""  # no próximo toque, pergunta de novo por onde ouvir
        self.config.salvar()

    def _ouvir_pelo_celular(self) -> None:
        """Quem ouve é o celular: o microfone daqui fica fechado, e um toque no mascote mostra o QR code."""
        if self.celular and self.celular.presente:
            aqui = f" Para escrever aqui, aperte {self.atalho}." if self.atalho else ""
            self.balao.mostrar("", f"Pode falar pelo celular.{aqui}", 6)
        else:
            self.abrir_celular()

    def abrir_celular(self) -> None:
        if not self.ligar_celular():
            return
        links = [self.celular.link(e) for e in enderecos()]
        if not links:
            self.desligar_celular()
            self.balao.mostrar("", "Este computador está sem rede. Ligue o Wi-Fi ou o cabo e tente de novo.", 10)
            return
        janela = LigarCelular(links, lambda: bool(self.celular and self.celular.presente))
        janela.exec()
        if janela.desligar:
            self.desligar_celular()
            self.balao.mostrar("", "Celular desligado. O endereço que ficou nele não funciona mais.", 6)

    def _icone_da_pagina(self) -> bytes:
        from .app import icone  # quem desenha é o app, que importa este arquivo

        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        icone().pixmap(240, 240).toImage().save(buffer, "PNG")
        return bytes(buffer.data())

    # --- o que chega ---

    def _do_celular(self, dito: dict) -> None:
        o_que, texto = dito.get("o"), str(dito.get("texto") or "").strip()[:4000]
        texto = tirar_nome(texto) or texto  # quem dita também chama: “Piko, abre o Excel”
        if o_que == "parar":
            self.interromper()
        elif o_que == "responder" and texto in ("sim", "nao", "sempre"):
            self._tocou_no_celular(texto, dito.get("qual"))
        elif o_que == "pedir" and texto:
            self._pediu_no_celular(texto)
        self._contar_ao_celular()

    def _tocou_no_celular(self, botao: str, qual: str) -> None:
        """Só vale para o que estava na página quando ela tocou: um cartão novo não herda o “sim” do anterior."""
        if self.balao.perguntando:
            existe = botao != "sempre" or self.balao.sempre.isVisibleTo(self.balao)
            if qual == self.balao.qual and existe:
                self.balao.respondido.emit(botao)
        elif self.painel.modo and qual == self.painel.qual:
            self._no_painel(botao)

    def _pediu_no_celular(self, texto: str) -> None:
        if self.ensinando or self.revisao:
            self._no_fio("voce", texto)
            self._na_aula(texto)
            return
        if self.balao.perguntando:
            decisao = resposta(texto, para_enviar=self._voz_vale == "enviar")
            if decisao is not None:
                self._no_fio("voce", texto)
                if decisao and self._voz_vale == "nada":
                    self._no_fio("piko", "Para isto, toque no botão.")
                else:
                    self.decidir("sim" if decisao else "nao")
                return
        if self.ocupado and normalizar(texto) in PARAR:
            self.interromper()
            return
        self.escrever.hide()  # a caixa que esperava a resposta no computador
        self._enviou(texto)

    # --- o que ele conta ---

    def _no_fio(self, quem: str, texto: str) -> None:
        texto = texto.strip()
        if len(texto) > MAIOR_FALA:
            texto = f"{texto[: MAIOR_FALA - 1]}…"
        if texto:
            self.fio.append([quem, texto])

    def _ao_alcance(self) -> bool:
        """Dá para falar com ele agora, por aqui ou pelo celular?"""
        return self.conector or self._acordado() or bool(self.celular and self.celular.presente)

    def _contar_ao_celular(self) -> None:
        if self.celular and self.celular.presente:
            self.celular.publicar(self._retrato())
        parado = "repouso" if self._ao_alcance() else "dormindo"
        if self.avatar.estado != parado and self.avatar.estado in ("repouso", "dormindo"):
            self.avatar.mudar(parado)  # abre os olhos quando o celular chega, e fecha quando ele vai embora

    def _retrato(self) -> dict:
        balao = self.balao
        agora = balao.texto.text() if balao.isVisible() and not balao.perguntando else ""
        if any(agora == texto for _, texto in list(self.fio)[-3:]):
            agora = ""  # já está na conversa
        return {
            "fio": [list(f) for f in self.fio],
            "agora": agora,
            "ocupado": self.ocupado,
            "cartao": balao.cartao(),
            "lista": self._lista_dos_passos(),
        }

    def _lista_dos_passos(self) -> dict | None:
        p = self.painel
        if not p.modo:
            return None
        estados = [numero.property("estado") or "" for numero, _ in p.numeros]
        passos = [[nome, estado] for (nome, _), estado in zip(etapas(p.passos), estados, strict=False)]
        if p.vai_ser:
            passos.append([p.vai_ser, "agora"])
        botoes = [[valor, b.text()] for valor, b in (("nao", p.nao), ("sim", p.sim)) if b.text()]
        return {
            "qual": p.qual,
            "titulo": p.cabeca.text(),
            "nome": p.nome.toolTip(),
            "passos": passos,
            "recado": p.recado.text() if p.modo != "conferindo" else "",
            # Enquanto ele repete, para parar já existe o botão da página.
            "botoes": botoes if p.modo != "repetindo" or p.sim.text() else [],
        }
