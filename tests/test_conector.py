"""A conversa com o aplicativo do Claude, linha por linha."""

import io
import json

from piko.assistente.conector import em_utf8, servir


def conversar(*pedidos, codigo="utf-8"):
    texto = "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pedidos)
    entrada, saida, usadas = io.TextIOWrapper(io.BytesIO(texto.encode()), encoding=codigo), io.StringIO(), []

    def usar(nome, dados):
        usadas.append((nome, dados))
        return "ok", False, ""

    servir(em_utf8(entrada), saida, usar)
    return usadas, [json.loads(linha) for linha in saida.getvalue().splitlines()]


def test_acento_chega_inteiro_no_windows():
    dados = {"intervalo": "ultimas", "aba": "DE PARA LIQUIDAÇÃO"}
    pedido = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "excel_ler", "arguments": dados}}
    for codigo in ("cp1252", "cp850", "utf-8"):
        usadas, respostas = conversar(pedido, codigo=codigo)
        assert usadas == [("excel_ler", dados)] and respostas[0]["result"]["isError"] is False, codigo


def test_pedido_desconhecido_responde_e_aviso_nao():
    usadas, respostas = conversar({"id": 1, "method": "nada"}, {"method": "notifications/initialized"})
    assert not usadas and len(respostas) == 1 and respostas[0]["error"]["code"] == -32601
    ferramentas = conversar({"id": 2, "method": "tools/list"})[1][0]["result"]["tools"]
    assert {"excel_achar", "excel_copiar", "excel_salvar"} <= {f["name"] for f in ferramentas}
