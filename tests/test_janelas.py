"""As janelas de conversa mostram o texto inteiro."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
try:
    from PySide6.QtWidgets import QApplication, QLabel, QLineEdit

    from piqui.assistente import janelas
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
