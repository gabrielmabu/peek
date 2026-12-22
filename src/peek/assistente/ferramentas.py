"""O que o Claude pode fazer no computador, e o que só acontece com um "sim" da pessoa.

A autorização é decidida aqui, por código. O Claude pede a ação, mas não tem
ferramenta para se autorizar, e nada escrito numa tela muda essas regras.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

from ..cerebro import Item, SemIA, conferir_valor, ligar_colunas
from ..diario import Diario
from ..executor import NaoDeu, abrir, ler_janela, preencher, pronta
from ..formatos import ValorInvalido
from ..mao import ErroMao, Mao
from ..perfil import Perfil, PerfilInvalido, carregar, confiado, confiar, pasta_de_dados
from ..planilha import Planilha, PlanilhaInvalida, gravar_relatorio, lancar, ler_planilha
from ..relatorio import OPERACOES, abrir_arquivo, coluna, criar, resumir
from ..tela import Tela, TelaMudou
from ..texto import normalizar

# Só navegação. Qualquer outro botão pede autorização, até os que ninguém previu.
LIVRES = {
    "novo", "nova", "pesquisar", "buscar", "localizar", "procurar", "consultar", "filtrar", "atualizar",
    "proximo", "proxima", "anterior", "voltar", "avancar", "cadastros", "movimento", "pedidos", "clientes",
    "produtos", "estoque", "relatorios", "vendas", "compras", "financeiro", "arquivo", "editar", "exibir", "ajuda",
}  # fmt: skip
TECLAS_LIVRES = {"tab", "shift+tab", "up", "down", "left", "right", "pageup", "pagedown", "home", "end"}
PROGRAMAS = {
    "excel": "excel", "chrome": "chrome", "google chrome": "chrome", "edge": "msedge", "word": "winword",
    "bloco de notas": "notepad", "notepad": "notepad", "calculadora": "calc",
}  # fmt: skip


def _objeto(**propriedades) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(propriedades),
        "properties": propriedades,
    }


def _texto(descricao: str) -> dict:
    return {"type": "string", "description": descricao}


# ruff: noqa: E501
ESQUEMAS = [
    {
        "name": "listar_janelas",
        "description": "Lista as janelas abertas e os perfis de programas salvos. Use antes de ler uma tela.",
        "input_schema": _objeto(),
    },
    {
        "name": "abrir_programa",
        "description": "Abre um programa pelo nome (excel, chrome) ou um perfil salvo, que já chega na tela certa.",
        "input_schema": _objeto(nome=_texto("nome do programa ou do perfil")),
    },
    {
        "name": "ler_tela",
        "description": "Lê os campos, botões e textos de uma janela. Sempre leia antes de preencher ou clicar.",
        "input_schema": _objeto(janela=_texto("id da janela, como j1")),
    },
    {
        "name": "preencher",
        "description": (
            "Preenche campos da última leitura da janela e confere. Não salva. Mande todos os campos de uma vez. "
            "Datas em dd/mm/aaaa. Números sem separador de milhar e com vírgula decimal. Marcar: sim ou não."
        ),
        "input_schema": _objeto(
            janela=_texto("id da janela"),
            campos={
                "type": "array",
                "items": _objeto(campo=_texto("id do campo, como c1"), valor=_texto("o que escrever")),
            },
        ),
    },
    {
        "name": "clicar",
        "description": "Clica num botão, menu ou aba pelo nome. Salvar, enviar e excluir pedem autorização sozinhos.",
        "input_schema": _objeto(janela=_texto("id da janela"), botao=_texto("nome exato do botão")),
    },
    {
        "name": "apertar_teclas",
        "description": "Aperta um atalho na janela, como tab, ctrl+n ou f5.",
        "input_schema": _objeto(
            janela=_texto("id da janela"), teclas=_texto("atalho, com + entre as teclas")
        ),
    },
    {
        "name": "lancar_planilha",
        "description": "Lança uma planilha inteira num perfil salvo. A pessoa escolhe o arquivo numa janelinha.",
        "input_schema": _objeto(perfil=_texto("nome do perfil")),
    },
]
ESQUEMAS += [
    {
        "name": "ver_planilha",
        "description": "A pessoa escolhe um arquivo .xlsx ou .csv. Devolve id, colunas, número de linhas e exemplos.",
        "input_schema": _objeto(),
    },
    {
        "name": "resumir_planilha",
        "description": (
            "Cria um relatório novo no Excel a partir de uma planilha vista: agrupa e calcula todas as linhas. "
            "Use sempre que houver conta; não calcule de cabeça."
        ),
        "input_schema": _objeto(
            planilha=_texto("id devolvido por ver_planilha, como p1"),
            titulo=_texto("nome do relatório"),
            agrupar_por={
                "type": "array",
                "items": {"type": "string"},
                "description": "colunas; vazio = tudo junto",
            },
            calculos={
                "type": "array",
                "items": _objeto(
                    coluna=_texto("nome da coluna"), operacao={"type": "string", "enum": list(OPERACOES)}
                ),
            },
        ),
    },
    {
        "name": "criar_planilha",
        "description": (
            "Cria uma planilha nova no Excel com os valores informados pela pessoa ou lidos numa tela. "
            "Nunca invente dados para completar. Números com vírgula decimal."
        ),
        "input_schema": _objeto(
            titulo=_texto("nome do arquivo"),
            colunas={"type": "array", "items": {"type": "string"}},
            linhas={"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
        ),
    },
]
for _e in ESQUEMAS:
    _e["strict"] = True


class Ferramentas:
    def __init__(
        self,
        mao: Mao,
        autorizar: Callable[[str, list[tuple[str, str]]], bool],
        escolher_arquivo: Callable[[], str] = lambda: "",
        avisar: Callable[[str], None] = lambda _: None,
    ):
        self.mao, self.autorizar = mao, autorizar
        self.escolher_arquivo, self.avisar = escolher_arquivo, avisar
        self.apelidos: dict[str, str] = {}  # j1 -> id do sistema
        self.telas: dict[str, Tela] = {}
        self.planilhas: dict[str, Planilha] = {}

    def usar(self, nome: str, dados: dict) -> tuple[str, bool]:
        """Devolve (resposta em JSON, deu erro?)."""
        try:
            if nome not in {e["name"] for e in ESQUEMAS}:
                raise NaoDeu(f"não existe a ferramenta {nome}")
            saida = getattr(self, f"_{nome}")(**dados)
            return json.dumps(saida, ensure_ascii=False), False
        except (NaoDeu, ErroMao, TelaMudou, PerfilInvalido, PlanilhaInvalida, ValorInvalido) as erro:
            return json.dumps({"erro": str(erro)}, ensure_ascii=False), True
        except (TypeError, KeyError) as erro:
            return json.dumps({"erro": f"pedido malformado: {erro}"}, ensure_ascii=False), True

    # --- apoio ---

    def _apelido(self, id_: str) -> str:
        for apelido, real in self.apelidos.items():
            if real == id_:
                return apelido
        apelido = f"j{len(self.apelidos) + 1}"
        self.apelidos[apelido] = id_
        return apelido

    def _real(self, janela: str) -> str:
        if janela not in self.apelidos:
            raise NaoDeu(f"não conheço a janela {janela}. Use listar_janelas")
        return self.apelidos[janela]

    def _perfis(self) -> list[str]:
        return sorted(p.stem for p in (pasta_de_dados() / "perfis").glob("*.toml"))

    def _perfil_da(self, titulo: str) -> Perfil:
        for nome in self._perfis():
            try:
                perfil = carregar(nome)
            except PerfilInvalido:
                continue
            if normalizar(perfil.janela) in normalizar(titulo):
                return perfil
        return Perfil(nome="", janela=titulo or "?")

    def _ler(self, id_: str) -> Tela:
        titulo = next((j["title"] for j in self.mao.janelas() if j["id"] == id_), None)
        if titulo is None:
            raise NaoDeu("essa janela foi fechada")
        perfil = self._perfil_da(titulo)
        tela = ler_janela(self.mao, id_, perfil if perfil.nome else None)
        self.telas[self._apelido(id_)] = tela
        return tela

    def _descrever(self, tela: Tela) -> dict:
        campos = []
        for c in tela.campos:
            ficha = {"id": c.id, "nome": c.rotulo or "(sem nome)", "tipo": c.tipo, "valor": c.valor[:200]}
            if c.opcoes:
                ficha["opcoes"] = list(c.opcoes[:60])
            if c.travado:
                ficha["travado"] = True
            campos.append(ficha)
        return {
            "janela": self._apelido(tela.janela),
            "conteudo_da_tela": {
                "titulo": tela.titulo,
                "campos": campos[:150],
                "botoes": [b.rotulo for b in tela.botoes if not b.travado][:80],
                "textos": [t[:200] for t in dict.fromkeys(tela.textos)][:80],
            },
            "leitura_completa": tela.completa,
        }

    # --- ferramentas ---

    def _listar_janelas(self) -> dict:
        janelas = [
            {
                "id": self._apelido(j["id"]),
                "titulo": j["title"],
                "programa": j.get("app_name", ""),
                "em_uso": bool(j.get("is_focused")),
                "minimizada": bool(j.get("minimized")),
            }
            for j in self.mao.janelas()
            if j.get("title") and not j["title"].startswith("Peek")
        ]
        return {"janelas": janelas, "perfis": self._perfis()}

    def _abrir_programa(self, nome: str) -> dict:
        perfis = {normalizar(p): p for p in self._perfis()}
        if normalizar(nome) in perfis:
            perfil = carregar(perfis[normalizar(nome)])
            if not confiado(perfil):
                passos = [("abrir", " ".join((perfil.programa, *perfil.argumentos)))]
                passos += [next(iter(p.items())) for p in (*perfil.passos, *perfil.antes_de_cada)]
                if not self.autorizar(f"Usar o perfil “{perfil.nome}” pela primeira vez?", passos):
                    raise NaoDeu("a pessoa não autorizou o perfil")
                confiar(perfil)
            return self._descrever(self._ler(abrir(self.mao, perfil, self._perguntar)))
        programa = PROGRAMAS.get(normalizar(nome))
        if not programa:
            if not self.autorizar(f"Abrir o programa “{nome}”?", []):
                raise NaoDeu("a pessoa não autorizou abrir esse programa")
            programa = nome
        janela = self.mao.abrir(programa, [], 30).get("window")
        if not janela:
            return {"aberto": True, "aviso": "a janela ainda não apareceu. Use listar_janelas"}
        return {"aberto": True, "janela": self._apelido(janela["id"]), "titulo": janela.get("title", "")}

    def _ler_tela(self, janela: str) -> dict:
        return self._descrever(self._ler(self._real(janela)))

    def _preencher(self, janela: str, campos: list) -> dict:
        tela = pronta(self._tela_atual(janela))
        perfil = self._perfil_da(tela.titulo)
        por_id = {c.id: c for c in tela.campos if not c.travado}
        itens, recusados = [], []
        for pedido in campos:
            campo = por_id.get(str(pedido["campo"]).strip().lower())
            if not campo:
                recusados.append(f"{pedido['campo']}: não existe ou está travado")
                continue
            try:
                itens.append(Item(campo, *conferir_valor(campo, pedido["valor"], perfil)))
            except ValorInvalido as erro:
                recusados.append(f"{campo.rotulo or campo.id}: {erro}")
        if recusados:
            raise NaoDeu("não escrevi nada. " + "; ".join(recusados))
        self.avisar("Preenchendo " + ", ".join(i.campo.rotulo or i.campo.id for i in itens))
        depois, resultados = preencher(self.mao, tela, itens, perfil)
        self.telas[janela] = depois
        return {
            "campos": [
                {"nome": r.rotulo, "conferido": r.ok, "ficou": r.lido, "motivo": r.motivo} for r in resultados
            ],
            "salvo": False,
        }

    def _tela_atual(self, janela: str) -> Tela:
        """Relê antes de agir: o campo c3 de agora tem de ser o mesmo c3 que o Claude viu."""
        real = self._real(janela)
        vista = self.telas.get(janela)
        if not vista:
            raise NaoDeu("leia a tela antes")
        atual = self._ler(real)
        if [(c.tipo, c.rotulo) for c in atual.campos] != [(c.tipo, c.rotulo) for c in vista.campos]:
            raise NaoDeu("a tela mudou desde a última leitura. Leia de novo")
        return atual

    def _clicar(self, janela: str, botao: str) -> dict:
        tela = self._ler(self._real(janela))
        alvo = tela.botao(botao)
        if not alvo or alvo.travado:
            raise NaoDeu(f"não há um único botão ativo chamado “{botao}”")
        if normalizar(alvo.rotulo) not in LIVRES:
            # O que aparece no cartão vem da tela agora, não do que o Claude contou.
            detalhes = [(c.rotulo or c.id, c.valor) for c in tela.campos if c.valor and c.valor != "não"]
            if not self.autorizar(f"Clicar em “{alvo.rotulo}” em {tela.titulo}?", detalhes[:14]):
                raise NaoDeu("a pessoa não autorizou. Não tente de novo sem ela pedir")
            if self._ler(self._real(janela)).campos != tela.campos:
                tela_nova = self.telas[janela]
                if [(c.rotulo, c.valor) for c in tela_nova.campos] != [
                    (c.rotulo, c.valor) for c in tela.campos
                ]:
                    raise NaoDeu("os campos mudaram depois da autorização. Nada foi clicado")
            alvo = self.telas[janela].botao(botao)
            if not alvo:
                raise NaoDeu("o botão sumiu antes do clique")
        antes = set(tela.textos)
        ids = {j["id"] for j in self.mao.janelas()}
        self.mao.clicar(alvo.ref)
        return self._depois(janela, antes, ids)

    def _apertar_teclas(self, janela: str, teclas: str) -> dict:
        real = self._real(janela)
        tela = self._ler(real)
        teclas = teclas.lower().replace(" ", "")
        if teclas not in TECLAS_LIVRES and not self.autorizar(f"Apertar {teclas} em {tela.titulo}?", []):
            raise NaoDeu("a pessoa não autorizou essas teclas")
        ids = {j["id"] for j in self.mao.janelas()}
        self.mao.teclas(teclas, real)
        return self._depois(janela, set(tela.textos), ids)

    def _depois(self, janela: str, antes: set[str], ids: set[str]) -> dict:
        """O que mudou na tela, para o Claude não precisar pedir outra leitura."""
        time.sleep(0.4)
        abertas = self.mao.janelas()
        novas = [
            {"id": self._apelido(j["id"]), "titulo": j.get("title", "")}
            for j in abertas
            if j["id"] not in ids
        ]
        if self._real(janela) not in {j["id"] for j in abertas}:
            return {"feito": True, "janela_fechou": True, "janelas_novas": novas}
        tela = self._ler(self._real(janela))
        return {
            "feito": True,
            "textos_novos": [t for t in tela.textos if t not in antes][:20],
            "janelas_novas": novas,
            "tela": self._descrever(tela),
        }

    def _ver_planilha(self) -> dict:
        arquivo = self.escolher_arquivo()
        if not arquivo:
            raise NaoDeu("nenhum arquivo foi escolhido")
        planilha = ler_planilha(arquivo)
        id_ = f"p{len(self.planilhas) + 1}"
        self.planilhas[id_] = planilha
        exemplos = [
            {k: str(v)[:80] for k, v in linha.items() if v is not None} for linha in planilha.linhas[:3]
        ]
        return {
            "planilha": id_,
            "arquivo": Path(arquivo).name,
            "linhas": len(planilha.linhas),
            "conteudo_da_tela": {"colunas": planilha.colunas, "exemplos": exemplos},
        }

    def _resumir_planilha(self, planilha: str, titulo: str, agrupar_por: list, calculos: list) -> dict:
        if planilha not in self.planilhas:
            raise NaoDeu("use ver_planilha antes")
        dados = self.planilhas[planilha]
        for nome in agrupar_por:
            coluna(dados, nome)
        titulos, linhas, avisos = resumir(dados, agrupar_por, calculos)
        saida = self._entregar(criar(titulo, titulos, linhas, total=len(linhas) > 1))
        return {
            **saida,
            "linhas_lidas": len(dados.linhas),
            "colunas": titulos,
            "primeiras": [[str(v) for v in linha] for linha in linhas[:10]],
            "avisos": avisos,
        }

    def _criar_planilha(self, titulo: str, colunas: list, linhas: list) -> dict:
        return self._entregar(criar(titulo, colunas, linhas, converter=True))

    def _entregar(self, arquivo: Path) -> dict:
        self.avisar(f"Salvei {arquivo.name} em {arquivo.parent.name}")
        return {"arquivo": str(arquivo), "aberto_no_excel": abrir_arquivo(arquivo)}

    def _perguntar(self, texto: str) -> str:
        return (
            "s"
            if self.autorizar(texto.replace("[s/N]", "").replace("[s/n, Enter pula]", "").strip(), [])
            else ""
        )

    def _lancar_planilha(self, perfil: str) -> dict:
        dados = carregar(perfil)
        arquivo = self.escolher_arquivo()
        if not arquivo:
            raise NaoDeu("nenhum arquivo foi escolhido")
        planilha = ler_planilha(arquivo)
        self._abrir_programa(perfil)
        tela = pronta(ler_janela(self.mao, abrir(self.mao, dados, self._perguntar), dados))
        ligacoes = ligar_colunas(SemIA(), planilha.colunas, tela.campos, dados)
        if not ligacoes:
            raise NaoDeu("nenhum título de coluna é igual a um campo da tela. Use apelidos no perfil")
        pares = [(c, ligacoes[c].rotulo if c in ligacoes else "(fica de fora)") for c in planilha.colunas]
        if not self.autorizar(f"Lançar {len(planilha.linhas)} linhas com estas colunas?", pares):
            raise NaoDeu("a pessoa não autorizou")
        diario = Diario(pasta_de_dados() / "diarios" / f"{dados.nome}.jsonl")
        nome = Path(arquivo).name
        resumo = lancar(self.mao, dados, planilha, ligacoes, tela, diario, nome, self._perguntar, self.avisar)
        relatorio = gravar_relatorio(resumo, pasta_de_dados() / f"{Path(arquivo).stem}-resultado.csv")
        return {
            "salvas": resumo.salvas,
            "puladas": resumo.puladas,
            "com_problema": resumo.com_problema,
            "parou": resumo.parou,
            "relatorio": str(relatorio),
        }
