"""O botão sem nome é reconhecido pela aparência, perto de onde a pessoa mostrou."""

import time

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402

from piko.figura import procurar, recortar  # noqa: E402


def janela(x=300, y=200, texto="Baixar", fundo=235, largura=800):
    imagem = Image.new("L", (largura, 600), 250)
    d = ImageDraw.Draw(imagem)
    for i, nome in enumerate(("Novo", "Abrir", "Imprimir")):
        d.rectangle([20 + 120 * i, 20, 120 + 120 * i, 50], fill=230)
        d.text((40 + 120 * i, 28), nome, fill=20)
    d.rectangle([x, y, x + 90, y + 30], fill=fundo)
    d.text((x + 20, y + 9), texto, fill=20)
    return np.asarray(imagem, dtype=np.float32)


def test_acha_mesmo_que_ande_um_pouco_ou_mude_de_cor():
    figura = recortar(janela(), 345, 215)
    assert figura
    inicio = time.perf_counter()
    x, y = procurar(figura, janela(x=325, y=190, fundo=215), 345, 215)  # com o mouse em cima, o botão escurece
    assert (x, y) == pytest.approx((370, 205), abs=2)
    assert time.perf_counter() - inicio < 2


def test_nao_clica_no_que_mudou():
    figura = recortar(janela(), 345, 215)
    assert procurar(figura, janela(texto="Excluir tudo"), 345, 215) is None
    assert procurar(figura, janela(x=600, y=500), 345, 215) is None  # foi para longe


def test_lugar_liso_nao_vira_figura():
    assert recortar(janela(), 700, 400) == ""


def test_beirada_da_janela():
    cinza = janela(x=705, y=565)
    figura = recortar(cinza, 750, 580)
    assert figura and procurar(figura, cinza, 750, 580) == (750, 580)
