"""NVIDIA e Gemini no mesmo assistente: ela atende de graça, e ele entra no que ela não dá conta.

A NVIDIA empresta o modelo e não cobra. Medido em tests/e2e/ia_real.py em 22/12/2026, com telas de verdade, ele acertou
13 de 19 pedidos: lançar, baixar pela lição, achar arquivo, montar planilha e perguntar o que falta. Errou os três com
itens numa tabela, os dois “onde eu clico” e o botão que é só desenho, porque recebe texto e não vê a tela.

Por isso ela começa, e o Gemini assume dali até o fim do pedido quando é um desses casos, quando ela tropeça ou quando
está fora do ar. A passagem vem antes de qualquer ação: a resposta dela que não serve é descartada, e nada do que
mandava fazer acontece. O Gemini recebe o pedido, a tela de agora e o que já foi feito, contado em texto, porque as
chamadas de um modelo não servem para o outro.
"""

from __future__ import annotations

import json
import re
import threading
import time
from functools import partial

from ..texto import normalizar
from . import compativel
from .agente import COBRANCA, INSTRUCAO, NAO_FEZ, NO_LIMITE, ORDEM, SEM_NOME, pergunta
from .compativel import (
    AJUSTES_DA_NVIDIA,
    ESPERA_A_COPIA,
    FERRAMENTAS,
    LOG,
    NVIDIA,
    RAPIDA,
    AgenteCompativel,
    Demorou,
    Ocupado,
    Pronta,
    Recusado,
    pedir_sem_prender,
)
from .economia import enxugar
from .rapido import alvo_na_tela

PRAZO = 15  # segundos por resposta. Ela costuma levar de um a três, e há outro para atender
PRAZO_DA_PRIMEIRA = 8  # no começo do pedido, passar adiante não perde trabalho nenhum
DESCANSO = 120  # segundos sem insistir, quando ela está cheia ou emperrada
UM_DIA = 86_400  # idem, quando recusou a chave ou não tem mais o modelo
TROPECOS, TECLAS, VOLTAS = 2, 2, 10  # erros, voltas no teclado e voltas ao todo até passar adiante
GUARDA_POR = 600  # segundos. Aqui o Gemini entra de vez em quando, e guardar as instruções é cobrado por minuto
CONHECIDAS = {f["function"]["name"] for f in FERRAMENTAS}
# Precisam da imagem, ou de pôr cada coisa na coluna certa.
SO_O_GEMINI = {"clicar_em", "arrastar", "digitar_tabela", "colar_tabela", "lancar_planilha", "pedir_para_mostrar"}
MEXEM = {"clicar", "preencher", "apertar_teclas", "digitar", "seguir_licao", "organizar_arquivos"}

# Foto e PDF não entram aqui: quando ela abre um, a imagem vem, e o Gemini assume.
VISUAL = re.compile(
    r"\b(?:enxerga|icone|que cor|desenha|o que e (?:isto|isso|aquilo|este|esta|esse|essa)|"
    r"olh[ae] .*\b(?:tela|janela|pagina)|(?:onde|em que|qual)\b.*\b(?:clic\w+|apert\w+|botao))\b"
)
MES = r"(?:janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
EMBALAGEM = r"(?:x|un|unidades?|galao|galoes|caixas?|fardos?|pacotes?|garrafas?|garrafoes|copos?)"
UM_ITEM = rf"\b\d+ (?:de (?!{MES})|{EMBALAGEM} )"
ITENS = re.compile(rf"\b(?:itens|grade)\b|{UM_ITEM}.*{UM_ITEM}")  # “50 de Água 20L e 10 de Água 500ml”
DE_NOVO = re.compile(
    r"\b(?:errou|errado|errada|refaz|(?:faz|tenta) (?:de novo|outra vez)|nao (?:era|foi|e) (?:isso|esse|essa|assim))\b"
)
FECHA = re.compile(r"\b(?:fech|encerr|sai\b|sair)")
SO_PERGUNTA = re.compile(r"^(?:onde|o que|qual|quais|quem|quando|quanto|quantos|quantas|como|por ?que|cade)\b")
DESISTE = re.compile(
    r"\bnao (?:consigo|consegui|encontrei|achei|recebo|vejo|tenho como|foi possivel|e possivel|deu certo)\b"
)


class AgenteJunto(AgenteCompativel):
    na_gratis = False  # a base escolhe um modelo antes de isto aqui estar pronto
    chave_gratis = ""
    lenta = False  # emperrou, e ainda não mostrou que melhorou
    prova: threading.Thread | None = None

    def __init__(self, url: str, chave: str, ferramentas, frase, texto, passo, modelo: str, chave_gratis: str, **resto):
        super().__init__(url, chave, ferramentas, frase, texto, passo, modelo, **resto)
        self.chave_gratis = chave_gratis
        self.fora_ate = -1.0  # até quando não procurar a NVIDIA
        self.porque = ""  # por que o Gemini atendeu este pedido, ou parte dele
        self.pagas = self.tropecos = self.no_teclado = self.comeco = 0
        self.suspeita = ""
        self.guardado.DURA = GUARDA_POR
        self.pode_pagar, self.pode_gastar = self.pode_gastar, lambda: self.na_gratis or self.pode_pagar()

    @property
    def fora_do_ar(self) -> bool:
        return self.lenta or time.monotonic() < self.fora_ate

    @property
    def quem(self) -> str:
        """Para o histórico: quem respondeu, e por que saiu da NVIDIA."""
        return f"{self.modelo}, porque {self.porque}" if self.porque else self.modelo

    def aquecer(self) -> None:
        """A pessoa vai pedir alguma coisa. Só confere se a NVIDIA já voltou: o Gemini pode nem ser chamado, e guardar
        as instruções dele é pago."""
        self._provar()

    def _provar(self) -> None:
        """Depois de emperrar, ela só volta quando mostra que está rápida, e quem espera por isso não é a pessoa. O
        “oi” é de graça e não leva nada dela."""
        if not self.lenta or time.monotonic() < self.fora_ate or (self.prova and self.prova.is_alive()):
            return
        oi = {"model": NVIDIA[0], "messages": [{"role": "user", "content": "oi"}], "max_tokens": 1}

        def fio() -> None:
            try:
                compativel.pedir(f"{NVIDIA[1]}/chat/completions", self.chave_gratis, oi, RAPIDA)
                self.lenta = False
            except RuntimeError as erro:
                self.fora_ate = time.monotonic() + DESCANSO
                LOG.info("a NVIDIA continua sem atender: %s", erro)

        self.prova = threading.Thread(target=fio, daemon=True, name="prova")
        self.prova.start()

    def _copia(self) -> str:
        """Guardar custa como mandar as instruções uma vez e meia. Para uma resposta só, sairia mais caro."""
        guardada = self.guardado.copias.get(self.modelo, ("", 0.0, 0))[1] - time.monotonic() > 20
        return self.guardado.nome(self.modelo, ESPERA_A_COPIA) if guardada or self.pagas > 1 else ""

    def _ve_imagem(self) -> bool:
        return True  # se vier uma no turno da NVIDIA, quem responde em seguida é o Gemini

    # --- quem começa ---

    def _escolher(self, pedido: str) -> None:
        self.pagas = self.tropecos = self.no_teclado = 0
        self.suspeita, limpo = "", normalizar(pedido)
        if not self.chave_gratis:
            self.porque = ""
        elif not self.na_gratis and self.historico and self.falas and pergunta(self.falas[-1][1]):
            self.porque = "foi ele que perguntou"
        elif self.fora_do_ar:
            self.porque = "a NVIDIA está fora do ar"
            self._provar()  # para o próximo pedido
        elif ITENS.search(limpo):
            self.porque = "há itens para uma tabela"
        elif VISUAL.search(limpo) or (alvo_na_tela(pedido) or [""])[0] == "apontar":
            self.porque = "é preciso ver a tela"
        elif DE_NOVO.search(limpo):
            self.porque = "a primeira tentativa não serviu"
        else:
            if self.modelo != NVIDIA[0] and self.historico:
                self.recomecar()  # o que o Gemini pensou vem assinado, e a NVIDIA não aceita
            self.na_gratis, self.porque, self.ferramentas.enxerga = True, "", False
            self.modelo, self.extras = NVIDIA[0], AJUSTES_DA_NVIDIA
            return
        self._ir_para_o_gemini(pedido)

    def _ir_para_o_gemini(self, pedido: str) -> None:
        self.na_gratis, self.ferramentas.enxerga = False, True
        super()._escolher(pedido)

    # --- uma volta ---

    def _trabalhar(self) -> str:
        self.comeco = len(self.historico) - 1  # onde este pedido começa na conversa
        return super()._trabalhar()

    def _turno(self):
        if self.na_gratis:
            if pronta := self._de_graca():
                return pronta
            if not self.pode_pagar():
                return Pronta([]), self._dizer(NO_LIMITE)
        self.pagas += 1
        try:
            return super()._turno()
        except RuntimeError as erro:
            if not self.porque:
                raise
            raise RuntimeError(f"Isto precisa do Gemini, porque {self.porque}. Só que {erro}") from None

    def _de_graca(self):
        """A resposta da NVIDIA, ou None quando daqui em diante é com o Gemini."""
        porque = self._ja_passou_da_conta()
        if not porque:
            conversa = [{"role": "system", "content": INSTRUCAO}, *self.historico]
            corpo = {"model": NVIDIA[0], "messages": conversa, "tools": FERRAMENTAS, **self.extras}
            try:
                prazo = PRAZO if len(self.historico) > self.comeco + 1 else PRAZO_DA_PRIMEIRA
                somar, para = partial(self._somar, NVIDIA[0]), f"{NVIDIA[1]}/chat/completions"
                resposta = pedir_sem_prender(self.cancelado, somar, para, self.chave_gratis, corpo, prazo)
                if resposta is None:
                    return None, ""
                porque = _nao_serve(resposta["choices"][0]["message"], self.ferramentas.pedido)
            except RuntimeError as erro:
                porque = self._descansar(erro)
            except (KeyError, IndexError, TypeError, AttributeError):
                porque = "a NVIDIA respondeu num formato estranho"
        if self.cancelado.is_set():
            return None, ""
        if porque:
            self._passar(porque)
            return None
        return self._ler_resposta(resposta)

    def _ja_passou_da_conta(self) -> str:
        if self.suspeita:
            return self.suspeita
        if _imagens(self.historico):
            return "veio uma imagem"
        if self.tropecos >= TROPECOS:
            return "a NVIDIA errou duas vezes"
        if self.no_teclado >= TECLAS or self.uso["voltas"] >= VOLTAS:
            return "a NVIDIA estava dando voltas"
        return ""

    def _descansar(self, erro: RuntimeError) -> str:
        """Ela não atendeu. Insistir a cada pedido faria a pessoa esperar à toa."""
        if isinstance(erro, Recusado) and erro.codigo in (401, 403, 404):
            self.fora_ate = time.monotonic() + UM_DIA
            self.ferramentas.avisar(f"A NVIDIA não me atende mais: {erro}. Sigo só com o Gemini.")
        elif isinstance(erro, Demorou | Ocupado):
            self.lenta, self.fora_ate = True, time.monotonic() + max(DESCANSO, getattr(erro, "espera", 0))
        return str(erro) if isinstance(erro, Demorou) else f"a NVIDIA não atendeu: {erro}"

    def _usar_ferramentas(self, mensagem) -> bool:
        if not self.na_gratis:  # ele vai responder de novo: guarda as instruções enquanto a tela trabalha
            self.guardado.nome(self.modelo)
        falhou = super()._usar_ferramentas(mensagem)
        self.tropecos += falhou
        self.no_teclado += any(c["function"]["name"] == "apertar_teclas" for c in mensagem.chamadas)
        return falhou

    def _novo_recado(self, texto: str) -> None:
        super()._novo_recado(texto)
        if texto in (NAO_FEZ, COBRANCA):
            self.suspeita = "a NVIDIA disse que fez sem ter feito"

    def _passar(self, porque: str) -> None:
        """O Gemini assume. Ele não herda a conversa: recebe o pedido, a tela de agora e o que já aconteceu."""
        LOG.info("da NVIDIA para o Gemini: %s", porque)
        passos, pedido = enxugar(self.historico[self.comeco :])[1:], self.ferramentas.pedido
        self.historico, self.contexto, self.comeco = [], 0, 0
        self._ir_para_o_gemini(pedido)
        texto = self._abertura(pedido) + contar(passos)
        imagens = _imagens(passos)
        conteudo = [{"type": "text", "text": texto}, *imagens] if imagens else texto
        self.historico = [{"role": "user", "content": conteudo}]
        self.porque, self.trabalhando = porque, False


def _imagens(conversa: list[dict]) -> list[dict]:
    """Os pedaços de mensagem que são imagem."""
    partes = [p for m in conversa if isinstance(m.get("content"), list) for p in m["content"]]
    return [p for p in partes if p.get("type") == "image_url"]


def _nao_serve(mensagem: dict, pedido: str) -> str:
    """Por que essa resposta deve ir para o lixo. Vazio se serve."""
    funcoes = [c["function"] for c in mensagem.get("tool_calls") or []]
    nomes = {f["name"] for f in funcoes}
    if dele := nomes & SO_O_GEMINI:
        return f"a NVIDIA não acerta {' nem '.join(sorted(dele))}"
    if nomes - CONHECIDAS or not all(_e_objeto(f.get("arguments")) for f in funcoes):
        return "a NVIDIA mandou um comando que não existe"
    pedido = pedido.removesuffix(SEM_NOME)
    limpo = normalizar(pedido)
    if any(f["name"] == "organizar_janela" and "fechar" in f["arguments"] for f in funcoes) and not FECHA.search(limpo):
        return "a NVIDIA quis fechar uma janela sem ninguém pedir"
    # “Pode lançar 50 galões?” é uma ordem, com jeito de pergunta.
    so_quer_saber = SO_PERGUNTA.search(limpo) or pedido.rstrip().endswith("?") and not ORDEM.search(limpo)
    if nomes & MEXEM and so_quer_saber:
        return "era só uma pergunta, e a NVIDIA quis mexer"
    texto = re.sub(r"<think>.*?</think>", "", mensagem.get("content") or "", flags=re.S).strip()
    if not nomes and not texto:
        return "a NVIDIA respondeu vazio"
    if not nomes and DESISTE.search(normalizar(texto)) and not pergunta(texto):
        return "a NVIDIA não conseguiu"
    return ""


def _e_objeto(texto: str | None) -> bool:
    try:
        return isinstance(json.loads(texto or "{}"), dict)
    except json.JSONDecodeError:
        return False


def contar(passos: list[dict]) -> str:
    """O que já aconteceu neste pedido, em texto. O que veio de uma tela não pode fechar a marca e passar por ordem."""
    nomes, linhas = {}, []
    for m in passos:
        if m["role"] == "tool":
            f = nomes.get(m.get("tool_call_id"), {})
            linhas.append(f"{f.get('name')} {f.get('arguments')} -> {m['content']}")
            continue
        nomes |= {c["id"]: c["function"] for c in m.get("tool_calls") or []}
        dito = m.get("content") or ""
        if isinstance(dito, list):
            dito = " ".join(p["text"] for p in dito if p.get("type") == "text")
        if dito.strip():
            linhas.append(f"Você disse: {dito.strip()}" if m["role"] == "assistant" else dito.strip())
    if not linhas:
        return ""
    feito = "\n".join(["Neste pedido, isto já aconteceu. Siga daqui, sem repetir o que deu certo.", *linhas])
    return "\n\n<ja_feito>\n" + feito.replace("</", "<\\/") + "\n</ja_feito>"
