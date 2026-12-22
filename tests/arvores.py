"""Árvores no formato que o agent-desktop devolve, montadas à mão para os testes."""


def no(papel, nome="", x=0, y=0, largura=100, altura=24, **extra):
    saida = {"role": papel, "bounds": {"x": x, "y": y, "width": largura, "height": altura}}
    if nome:
        saida["name"] = nome
    saida.update(extra)
    return saida


def texto(nome, x, y, largura=80):
    return no("statictext", nome, x, y, largura)


def campo(nome, x, y, ref, valor="", largura=200, papel="textfield", **extra):
    if valor:
        extra["value"] = valor
    return no(papel, nome, x, y, largura, ref_id=ref, **extra)


def arvore(*filhos, titulo="Pedido", completa=True):
    return {
        "complete": completa,
        "window": {"id": "w-1", "title": titulo},
        "tree": no("window", titulo, 0, 0, 800, 600, children=list(filhos)),
    }
