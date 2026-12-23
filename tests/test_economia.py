"""O que vai para a IA em cada passo: a tela de agora inteira, e das velhas só o que não se repete."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_agente import mensagem, nada, servir_compativel
from test_assistente import preparar

from piko.assistente import compativel, economia
from piko.assistente.compativel import AgenteCompativel
from piko.assistente.economia import enxugar


def leitura(janela="j1", valor="", textos=(), botoes=("Salvar",), **resto):
    campos = [{"id": "c1", "nome": "Cliente", "tipo": "texto", "valor": valor}]
    partes = {"titulo": f"Tela de {janela}", "campos": campos, "botoes": list(botoes), "textos": list(textos)}
    return {"janela": janela, "conteudo_da_tela": partes, **resto}


def conversa(*resultados):
    """Cada resultado é (nome da ferramenta, argumentos, o que ela devolveu)."""
    historico = [{"role": "user", "content": "[terça] exporta o relatório"}]
    for i, (nome, dados, volta) in enumerate(resultados):
        chamada = {"id": f"x{i}", "type": "function", "function": {"name": nome, "arguments": json.dumps(dados)}}
        chamada["extra_content"] = {"google": {"thought_signature": f"assinatura {i}"}}
        historico.append({"role": "assistant", "content": None, "tool_calls": [chamada]})
        historico.append({"role": "tool", "tool_call_id": f"x{i}", "name": nome, "content": json.dumps(volta)})
    return historico


def lidos(historico):
    return [json.loads(m["content"]) for m in historico if m["role"] == "tool"]


def test_a_leitura_mais_nova_vai_inteira_e_a_velha_so_com_o_que_sumiu_da_tela():
    antiga = leitura(valor="Padaria Sol", textos=["Menu", "Total 350,00"])
    nova = leitura(valor="Bar do Porto", textos=["Menu", "Total 90,00"])
    historico = conversa(("ler_tela", {"janela": "j1"}, antiga), ("ler_tela", {"janela": "j1"}, nova))
    guardado = json.dumps(historico)
    velha, atual = lidos(enxugar(historico))
    assert atual == nova
    assert velha["conteudo_da_tela"]["textos"] == ["Total 350,00"]  # “Menu” continua na tela
    assert velha["conteudo_da_tela"]["campos"] == ["Cliente: Padaria Sol"] and "botoes" not in velha["conteudo_da_tela"]
    assert json.dumps(historico) == guardado  # é uma cópia: se o modelo recusar, dá para mandar inteira


def test_as_chamadas_da_ia_vao_como_vieram():
    historico = conversa(*[("ler_tela", {"janela": "j1"}, leitura(textos=[str(i)])) for i in range(4)])
    da_ia = lambda h: [m for m in h if m["role"] == "assistant"]  # noqa: E731
    assert da_ia(enxugar(historico)) == da_ia(historico) and len(enxugar(historico)) == len(historico)


def test_cada_janela_tem_a_sua_leitura_mais_nova():
    pedido, cadastro = leitura("j1", textos=["Pedido 7"]), leitura("j2", textos=["Pedido 7"])
    clique = {"feito": True, "janelas_novas": [{"id": "j3"}], "janela_nova": leitura("j3", textos=["Confirma?"])}
    historico = conversa(("ler_tela", {"janela": "j1"}, pedido), ("ler_tela", {"janela": "j2"}, cadastro))
    historico += conversa(("clicar", {"janela": "j2"}, clique))[1:]
    assert lidos(enxugar(historico)) == [pedido, cadastro, clique]


def test_tela_que_so_mudou_um_pouco_continua_inteira():
    """Depois de um clique que não troca de tela, a resposta traz só a diferença: a leitura de antes ainda vale."""
    cheia = leitura(textos=["Menu", "Total 0,00"])
    pouco = {"feito": True, "conteudo_da_tela": {"textos_novos": ["Total 90,00"], "campos_alterados": []}}
    historico = conversa(("ler_tela", {"janela": "j1"}, cheia), ("clicar", {"janela": "j1"}, pouco))
    assert lidos(enxugar(historico)) == [cheia, pouco]


def test_arquivo_e_planilha_lidos_nao_sao_cortados():
    recibo = {"arquivo": "recibo.pdf", "conteudo_da_tela": {"texto": "Recibo 1: 350,00 " * 200}}
    historico = conversa(*[("ler_arquivo", {"arquivo": f"a{i}"}, recibo) for i in range(5)])
    assert enxugar(historico) == historico


def test_so_as_ultimas_imagens_vao():
    foto = lambda n: {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,foto{n}"}}  # noqa: E731
    historico = conversa()
    for n in range(4):
        historico.append({"role": "user", "content": [{"type": "text", "text": "Imagem"}, foto(n)]})
    texto = json.dumps(enxugar(historico))
    assert "foto3" in texto and "foto2" in texto and "foto1" not in texto and "foto0" not in texto


def test_pedido_comprido_demais_corta_as_velhas_e_avisa(monkeypatch):
    monkeypatch.setattr(economia, "MUITO", 9000)
    paginas = [leitura(textos=[f"Pedido {p}-{i} de um cliente qualquer" for i in range(60)]) for p in range(6)]
    historico = conversa(*[("ler_tela", {"janela": "j1"}, p) for p in paginas])
    curto = enxugar(historico)
    assert lidos(curto)[-1] == paginas[-1]
    assert "leia a janela de novo" in lidos(curto)[0]["leitura_antiga"] and "Pedido 0-0" in curto[2]["content"]
    assert sum(len(m["content"]) for m in curto if m["role"] == "tool") < 12_000


def test_modelo_que_recusa_a_conversa_curta_recebe_a_inteira():
    ler = lambda i: mensagem(None, (f"x{i}", "ler_tela", {"janela": "j1", "procurar": ""}))  # noqa: E731
    recusa = (400, {"error": {"message": "Invalid conversation"}})
    url, recebidos = servir_compativel([ler(1), ler(2), recusa, mensagem("Pronto.")])
    _, f, _ = preparar()
    f.usar("listar_janelas", {})
    a = AgenteCompativel(url, "", f, nada, nada, nada, "m")
    a.economiza = True
    assert a.conversar("o que tem na tela?") == "Pronto." and not a.enxuga
    curta, inteira = json.dumps(recebidos[2]["messages"]), json.dumps(recebidos[3]["messages"])
    assert "leitura_antiga" in curta and "leitura_antiga" not in inteira and len(inteira) > len(curta)


def test_pedido_novo_no_gemini_nao_carrega_a_tela_do_anterior():
    _, f, _ = preparar()
    gemini = AgenteCompativel("https://generativelanguage.googleapis.com/v1beta/openai", "k", f, nada, nada, nada, "x")
    local = AgenteCompativel("http://localhost:1", "k", f, nada, nada, nada, "x")
    assert gemini.economiza and gemini.max_contexto == compativel.MAX_CONTEXTO < 20_000
    assert not local.economiza and local.max_contexto > 50_000


def test_leitura_que_foi_junto_do_pedido_tambem_envelhece():
    junto, nova = leitura(textos=["Menu", "Total 0,00"]), leitura(textos=["Menu", "Total 90,00"])
    historico = conversa(("ler_tela", {"janela": "j1"}, nova))
    pedido = "[terça] lança o pedido\n\n<situacao>{}</situacao>\n\n<leitura>%s</leitura>"
    historico[0]["content"] = pedido % json.dumps(junto, ensure_ascii=False)
    curto = enxugar(historico)[0]["content"]
    assert curto.startswith("[terça] lança o pedido") and "Total 0,00" in curto and "Menu" not in curto
    assert enxugar(historico[:1])[0]["content"].count("Menu") == 1  # sem outra leitura, ela é a que vale


def test_lista_comprida_vai_resumida_e_o_erro_mostra_as_parecidas():
    from piko.cerebro import ValorInvalido, conferir_valor
    from piko.perfil import Perfil
    from piko.tela import Campo, Tela

    clientes = tuple(f"Cliente {i:03d}" for i in range(300)) + ("Padaria São João", "Bar São João")
    campo = Campo("c1", "Cliente", "lista", "", "@r", opcoes=clientes)
    _, f, _ = preparar()
    f.usar("listar_janelas", {})
    ficha = f._descrever(Tela("w-1", "Pedido", True, (campo,)))["conteudo_da_tela"]["campos"][0]
    assert len(ficha["opcoes"]) == 12 and "302" in ficha["mais_opcoes"]
    perfil = Perfil(nome="", janela="x")
    assert conferir_valor(campo, "padaria sao joao", perfil)[0] == "Padaria São João"  # a lista toda continua valendo
    try:
        conferir_valor(campo, "São João", perfil)
    except ValorInvalido as erro:
        assert "na lista: Padaria São João, Bar São João" in str(erro)
