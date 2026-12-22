"""Conversa com o Piqui como o aplicativo do Claude faz: MCP pela entrada e saída padrão."""

import json
import os
import sys

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def principal():
    comando = os.environ.get("PIQUI_CONECTOR", "").split() or [sys.executable, "-m", "piqui", "conector"]
    p = StdioServerParameters(command=comando[0], args=comando[1:], env=dict(os.environ))
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        print([t.name for t in (await s.list_tools()).tools])
        r = await s.call_tool("listar_janelas", {})
        assert not r.is_error and "janelas" in json.loads(r.content[0].text)
        assert (await s.call_tool("ler_tela", {"janela": "j99"})).is_error
        pedido = {"titulo": "Teste", "colunas": ["Produto", "Valor"], "linhas": [["Água", "12,50"]]}
        r = await s.call_tool("criar_planilha", pedido)
        assert not r.is_error, r.content[0].text
        assert os.path.getsize(json.loads(r.content[0].text)["arquivo"]) > 1000
        print("CONECTOR OK")


anyio.run(principal)
