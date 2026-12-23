"""As janelas de conversa mostram o texto inteiro."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton

    from piko.assistente import janelas
except ImportError as erro:  # sem as bibliotecas de vídeo do Linux
    pytest.skip(f"sem tela: {erro}", allow_module_level=True)


@pytest.fixture(scope="module")
def app():
    yield QApplication.instance() or QApplication([])


@pytest.mark.parametrize("linhas", [1, 4, 9])
def test_texto_comprido_nao_sai_cortado(app, linhas):
    texto = "\n".join(["Com dados da empresa, use uma chave com cobrança ativada e confira antes de enviar."] * linhas)
    janela = janelas._Conversa(texto, "Guardar", "Cancelar", QLineEdit())
    janela.show()
    app.processEvents()
    rotulo = janela.findChild(QLabel)
    assert rotulo.height() >= rotulo.heightForWidth(rotulo.width())
    janela.close()


@pytest.mark.parametrize("qual", [janelas.BoasVindas, janelas.Escuta])
def test_janela_de_escolha(app, qual):
    janela = qual()
    janela.show()
    app.processEvents()
    for rotulo in janela.findChildren(QLabel):
        if rotulo.text():
            assert rotulo.height() >= rotulo.heightForWidth(rotulo.width()), rotulo.text()
    janela.botoes[1].click()
    assert janela.escolha == "gemini" and janela.result() == 1


def test_sem_microfone_so_o_celular_serve(app):
    janela = janelas.Escuta(ha_microfone=False)
    assert len(janela.botoes) == 1 and any("Não achei microfone" in r.text() for r in janela.findChildren(QLabel))
    janela.botoes[0].click()
    assert janela.escolha == "celular"


@pytest.mark.parametrize(
    ("segredo", "botao", "devolve"),
    [(True, "Guardar", "abc-123"), (False, "Continuar", "abc-123"), (True, "Cancelar", "")],
)
def test_devolve_o_que_a_pessoa_escreveu(app, segredo, botao, devolve):
    """Aconteceu num computador de verdade: a janela se desfazia antes da leitura, e a chave se perdia sem aviso."""

    def responder():
        janela = app.activeModalWidget()
        janela.findChild(QLineEdit).setText(" abc-123 ")
        next(b for b in janela.findChildren(QPushButton) if b.text() == botao).click()

    QTimer.singleShot(50, responder)
    assert janelas.pedir_texto("Cole sua chave.", segredo=segredo) == devolve


def test_da_para_apagar_o_que_foi_contado(app):
    janela = janelas.Ajustes("", ["nota"], ["Função: Vendas", "Tarefa que repete: só essas por enquanto"])
    janela.contado.setCurrentRow(1)
    janela._apagar()
    assert janela.esquecidas == ["Tarefa que repete: só essas por enquanto"] and janela.contado.count() == 1
    assert janela.resultado() == ("", ["nota"])
