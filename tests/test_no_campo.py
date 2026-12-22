"""Na aula, o que a pessoa escreveu não se confunde com o que o programa preencheu sozinho."""

import pytest

from piko.teclado import NoCampo


class Mesa:
    """Um campo de mentira e um relógio que anda de 8 em 8 milésimos, como a volta de quem espia."""

    def __init__(self, texto="", lista=False):
        self.textos, self.gestos, self.agora = {1: texto, 2: ""}, [], 100.0
        self.ocupado = False
        self.campo = NoCampo(self.gestos.append, lambda c, prazo: None if self.ocupado else self.textos.get(c))
        self.campo.entrar(self.agora, "w-1", 1, 200, 40, lista)

    def passa(self, segundos):
        fim = self.agora + segundos
        while self.agora < fim:
            self.agora += 0.008
            self.campo.olhar(self.agora)

    def digita(self, texto, entre=0.12):
        """Cada letra avisa duas vezes: quando a tecla desce e quando sobe."""
        for letra in texto:
            self.textos[1] += letra
            self.campo.escreveu(self.agora)
            self.passa(entre / 2)
            self.campo.escreveu(self.agora)
            self.passa(entre / 2)

    def aperta(self, programa=None):
        """Enter, F10 ou um clique em outro lugar. O programa costuma reagir antes de dar tempo de olhar."""
        if programa is not None:
            self.textos[1] = programa
        self.campo.contar(self.agora)

    def sai(self):
        self.campo.contar(self.agora, agiu=False)
        self.campo.conferir(self.agora)
        self.campo.entrar(self.agora, "w-1", 2, 200, 80)

    @property
    def contados(self):
        return [(g.tipo, g.texto) for g in self.gestos]


def test_vale_o_codigo_e_nao_o_nome_que_o_programa_poe_no_lugar():
    for demora in (0, 0.02, 0.5):  # o cursor pode já estar no campo seguinte na mesma volta
        m = Mesa()
        m.digita("3")
        m.aperta(programa="3 - Ana Lima")
        m.passa(demora)
        m.sai()
        assert m.contados == [("campo", "3"), ("preenchido", "3 - Ana Lima")]


@pytest.mark.parametrize("demora", [0.0, 0.03, 1.5])
def test_numero_que_o_programa_gera_nao_e_dela(demora):
    m = Mesa()
    m.passa(1)
    m.aperta()  # Enter com o campo vazio, ou um clique em “Novo”
    m.passa(demora)
    m.textos[1] = "1001"
    m.passa(0.5 if demora else 0)
    m.sai()
    assert m.contados == [("preenchido", "1001")]


def test_ela_troca_o_numero_que_o_programa_gerou():
    m = Mesa()
    m.aperta(programa="1001")
    m.passa(1)
    m.textos[1] = ""
    m.digita("55")
    m.sai()
    assert m.contados == [("preenchido", "1001"), ("campo", "55")]


def test_valor_que_ja_vem_no_campo_nao_e_dela():
    m = Mesa()
    m.passa(0.05)
    m.textos[1] = "22/12/2026"  # o programa preenche assim que ela chega
    m.passa(1)
    m.aperta()
    m.sai()
    assert m.contados == []


def test_uma_letra_so_mesmo_com_o_aviso_atrasado():
    """Quem trabalha rápido aperta a tecla seguinte antes de soltar o Enter, e o aviso só chega quando ela sobe."""
    m = Mesa()
    m.passa(0.05)
    m.textos[1] = "S"
    m.passa(0.09)
    m.campo.escreveu(m.agora)
    m.passa(0.05)
    m.aperta()
    m.sai()
    assert m.contados == [("campo", "S")]


def test_campo_de_uma_letra_que_pula_sozinho():
    m = Mesa()
    m.passa(0.5)
    m.textos[1] = "S"
    m.campo.escreveu(m.agora)  # na mesma volta em que o cursor já está no campo seguinte
    m.sai()
    assert m.contados == [("campo", "S")]


def test_leitor_de_codigo_de_barras():
    m = Mesa()
    m.passa(0.5)
    for letra in "7891234567890":
        m.textos[1] += letra
        m.campo.escreveu(m.agora)
        m.passa(0.003)
    m.aperta()
    m.sai()
    assert m.contados == [("campo", "7891234567890")]


def test_sugestao_que_o_programa_completa_antes_do_enter():
    m = Mesa()
    m.digita("mar")
    m.passa(0.6)
    m.textos[1] = "MARIA SILVA"
    m.passa(0.4)
    m.aperta()
    m.sai()
    assert m.contados == [("campo", "MARIA SILVA")]


def test_sugestao_escolhida_com_o_mouse():
    m = Mesa()
    m.digita("mar")
    m.aperta()
    m.campo.escreveu(m.agora)  # o clique foi numa sugestão
    m.passa(0.05)
    m.textos[1] = "MARIA SILVA"
    m.passa(0.3)
    m.sai()
    assert m.contados == [("campo", "mar"), ("campo", "MARIA SILVA")]


def test_lista_em_que_a_escolha_so_aparece_depois_do_enter():
    m = Mesa(texto="Dinheiro", lista=True)
    m.campo.seta = m.agora
    m.passa(0.4)
    m.aperta(programa="Boleto")
    m.sai()
    assert m.contados == [("campo", "Boleto")]


def test_seta_que_so_passa_para_o_campo_seguinte():
    m = Mesa()
    m.digita("3")
    m.campo.seta = m.agora
    m.textos[1] = "3 - Ana Lima"
    m.sai()
    assert m.contados == [("campo", "3")]


def test_programa_que_limpa_os_campos_ao_gravar_e_programa_ocupado():
    m = Mesa()
    m.digita("Ana")
    m.aperta(programa="")
    m.passa(1)
    m.sai()
    assert m.contados == [("campo", "Ana")]
    m = Mesa()
    m.digita("Ana")
    m.ocupado = True
    m.passa(0.5)
    m.aperta()
    assert m.contados == [("campo", "Ana")]


def test_o_que_nao_e_campo_e_a_senha_ficam_de_fora():
    m = Mesa()
    m.campo.entrar(m.agora, "w-1", 9, 10, 10)  # ler devolve None
    m.campo.escreveu(m.agora)
    m.passa(0.5)
    m.aperta()
    assert m.contados == [] and m.campo.papel == ""


def test_celula_da_grade_que_so_vira_campo_quando_ela_digita():
    """O “5” abriu a caixinha e já veio dentro dela: não houve campo vazio antes."""
    m = Mesa("5")
    m.campo.abriu(m.agora)
    m.passa(0.4)
    m.aperta()
    m.sai()
    assert m.contados == [("campo", "5")]
