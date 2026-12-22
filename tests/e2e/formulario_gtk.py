"""Janela de teste que imita uma tela de pedido de ERP (GTK 3, Linux).

Uso: python3 formulario_gtk.py SAIDA.jsonl [--sem-rotulo] [--demora SEGUNDOS]

Cada pedido salvo vira uma linha em SAIDA.jsonl. O teste compara esse arquivo
com o que mandou digitar: é a prova de que o programa recebeu os dados, e não
só de que o campo mostrou o texto.
"""

import json
import sys
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

SAIDA = sys.argv[1]
SEM_ROTULO = "--sem-rotulo" in sys.argv
DEMORA = float(sys.argv[sys.argv.index("--demora") + 1]) if "--demora" in sys.argv else 0


class Pedido(Gtk.Window):
    def __init__(self):
        super().__init__(title="Pedido de Venda")
        self.set_default_size(640, 460)
        self.set_border_width(16)
        self.numero = 1000

        grade = Gtk.Grid(column_spacing=12, row_spacing=10)
        self.add(grade)

        self.campos = {}
        linhas = [
            ("Cliente", "texto"),
            ("CNPJ", "texto"),
            ("Produto", "lista"),
            ("Quantidade", "texto"),
            ("Valor unitário", "texto"),
            ("Data de entrega", "texto"),
            ("Observação", "texto"),
        ]
        for i, (nome, tipo) in enumerate(linhas):
            rotulo = Gtk.Label(label=nome, xalign=0)
            grade.attach(rotulo, 0, i, 1, 1)
            if tipo == "lista":
                campo = Gtk.ComboBoxText()
                for item in ("Água 20L", "Água 500ml", "Água com gás 500ml"):
                    campo.append_text(item)
            else:
                campo = Gtk.Entry(hexpand=True)
            if not SEM_ROTULO:
                rotulo.set_mnemonic_widget(campo)
                campo.get_accessible().set_name(nome)
            grade.attach(campo, 1, i, 1, 1)
            self.campos[nome] = campo

        self.urgente = Gtk.CheckButton(label="Entrega urgente")
        grade.attach(self.urgente, 1, len(linhas), 1, 1)

        senha = Gtk.Entry(visibility=False)
        senha.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        senha.get_accessible().set_name("Senha do supervisor")
        grade.attach(Gtk.Label(label="Senha do supervisor", xalign=0), 0, len(linhas) + 1, 1, 1)
        grade.attach(senha, 1, len(linhas) + 1, 1, 1)

        botoes = Gtk.Box(spacing=8)
        for nome, acao in (("Salvar", self.salvar), ("Limpar", self.limpar), ("Excluir", self.excluir)):
            botao = Gtk.Button(label=nome)
            botao.connect("clicked", acao)
            botoes.pack_start(botao, False, False, 0)
        grade.attach(botoes, 1, len(linhas) + 2, 1, 1)

        self.aviso = Gtk.Label(label="Pronto", xalign=0)
        grade.attach(self.aviso, 0, len(linhas) + 3, 2, 1)
        self.connect("destroy", Gtk.main_quit)

    def valor(self, campo):
        if isinstance(campo, Gtk.ComboBoxText):
            return campo.get_active_text() or ""
        return campo.get_text()

    def gravar(self, registro):
        with open(SAIDA, "a", encoding="utf-8") as f:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")

    def salvar(self, _):
        dados = {nome: self.valor(c) for nome, c in self.campos.items()}
        dados["Entrega urgente"] = self.urgente.get_active()
        if not dados["Cliente"]:
            self.aviso.set_text("Erro: informe o cliente")
            return
        self.numero += 1
        self.gravar({"evento": "salvo", "numero": self.numero, **dados})
        self.limpar(None)
        self.aviso.set_text(f"Pedido {self.numero} salvo com sucesso")

    def limpar(self, _):
        for campo in self.campos.values():
            if isinstance(campo, Gtk.ComboBoxText):
                campo.set_active(-1)
            else:
                campo.set_text("")
        self.urgente.set_active(False)
        self.aviso.set_text("Pronto")

    def excluir(self, _):
        self.gravar({"evento": "excluido"})


if __name__ == "__main__":
    if DEMORA:
        time.sleep(DEMORA)
    janela = Pedido()
    janela.show_all()
    GLib.idle_add(lambda: print("aberto", flush=True) or False)
    Gtk.main()
