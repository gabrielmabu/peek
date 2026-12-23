"""A conversa que vai para a IA, sem pagar de novo pelo que ela não precisa mais.

Cada passo manda a conversa inteira outra vez. No Gemini, só as instruções guardadas têm desconto: uma tela lida há dez
passos era cobrada de novo em cada um deles. Aqui, a leitura mais nova de cada janela vai inteira. Das velhas, vai só o
que não se repete: os valores e os textos que já não estão na tela. Arquivo e planilha lidos não mudam sozinhos, e vão
sempre inteiros.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

IMAGENS = 2  # as últimas. A posição de um clique só vale na mais nova
MUITO = 120_000  # letras em leituras. Acima disso, as velhas vão cortadas, e a IA sabe que foram
LISTAS = ("textos", "textos_novos", "celulas_de_tabela", "lido_da_imagem")
CORTADA = "cortada para caber. Se precisar, leia a janela de novo"
JUNTO = re.compile(r"(?<=<leitura>).*(?=</leitura>)", re.S)  # a que foi com o pedido


def compacto(dados) -> str:
    """JSON sem os espaços, que também são cobrados."""
    return json.dumps(dados, ensure_ascii=False, separators=(",", ":"))


def enxugar(historico: list[dict]) -> list[dict]:
    """Uma cópia mais curta. O histórico guardado não muda, e as chamadas da IA vão como vieram, com a assinatura."""
    onde = {}
    for m in historico:
        for chamada in m.get("tool_calls") or []:
            onde[chamada["id"]] = _janela_da(chamada)
    inteiras: set[str] = set()  # janelas que já tiveram a leitura mais nova
    vistos: dict[str, set[str]] = defaultdict(set)  # janela -> textos que aparecem mais adiante na conversa
    imagens, prontas = 0, []
    for m in reversed(historico):
        if m["role"] == "tool":
            m = _mais_curta(m, onde.get(m.get("tool_call_id"), ""), inteiras, vistos)
        elif isinstance(m.get("content"), list):
            partes = []
            for p in reversed(m["content"]):
                if p.get("type") == "image_url":
                    imagens += 1
                    if imagens > IMAGENS:
                        p = {"type": "text", "text": "(imagem antiga, que não vale mais)"}
                partes.append(p)
            m = {**m, "content": partes[::-1]}
        elif m["role"] == "user" and (achada := JUNTO.search(m["content"])):
            curta = _mais_curta({"content": achada[0]}, "", inteiras, vistos)["content"]
            m = {**m, "content": m["content"].replace(achada[0], curta)}
        prontas.append(m)
    return _caber_no_limite(prontas[::-1])


def _janela_da(chamada: dict) -> str:
    try:
        return str(json.loads(chamada["function"].get("arguments") or "{}").get("janela", ""))
    except (json.JSONDecodeError, AttributeError):
        return ""


def _mais_curta(m: dict, janela: str, inteiras: set[str], vistos: dict[str, set[str]]) -> dict:
    try:
        dados = json.loads(m["content"])
    except (json.JSONDecodeError, TypeError):
        return m
    if not isinstance(dados, dict):
        return m
    novo = dict(dados)
    # A janela que abriu veio depois da que foi clicada, e a leitura dela também.
    for chave in ("janela_nova", "tela"):
        if isinstance(novo.get(chave), dict):
            novo[chave] = _leitura(novo[chave], inteiras, vistos)
    if "campos" in (novo.get("conteudo_da_tela") or {}):
        novo = _leitura(novo, inteiras, vistos)
    elif isinstance(partes := novo.get("conteudo_da_tela"), dict) and "textos_novos" in partes:
        novo["conteudo_da_tela"] = _sem_repetir(partes, vistos[janela])
    if "janelas" in novo and "perfis" in novo:  # a lista das janelas abertas: só a última interessa
        if "lista" in inteiras:
            novo = {"antiga": "veja a lista mais nova", **{k: novo[k] for k in ("janela_nova",) if k in novo}}
        inteiras.add("lista")
    return m if novo == dados else {**m, "content": compacto(novo)}


def _leitura(dados: dict, inteiras: set[str], vistos: dict[str, set[str]]) -> dict:
    janela, partes = str(dados.get("janela", "")), dados.get("conteudo_da_tela") or {}
    if janela not in inteiras:
        inteiras.add(janela)
        _sem_repetir(partes, vistos[janela])  # só para anotar o que ela mostra
        vistos[janela] |= {f"{c.get('nome')}: {c.get('valor')}" for c in partes.get("campos", [])}
        return dados
    # A tela já é outra. Botões e códigos dela não servem para mais nada, mas um valor lido pode servir.
    valores = [f"{c.get('nome')}: {c['valor']}" for c in partes.get("campos", []) if c.get("valor")]
    unicos = [v for v in valores if v not in vistos[janela]]
    vistos[janela] |= set(unicos)
    velha = {"titulo": partes.get("titulo", ""), **({"campos": unicos} if unicos else {})}
    velha |= {k: v for k, v in _sem_repetir({k: partes[k] for k in LISTAS if k in partes}, vistos[janela]).items() if v}
    return {"janela": janela, "leitura_antiga": "a tela já mudou", "conteudo_da_tela": velha}


def _sem_repetir(partes: dict, vistos: set[str]) -> dict:
    """Tira o que aparece mais adiante na conversa, e anota o que ficou."""
    saida = dict(partes)
    for chave in LISTAS:
        if isinstance(partes.get(chave), list):
            saida[chave] = [t for t in partes[chave] if t not in vistos]
    for chave in LISTAS:
        vistos |= set(map(str, saida.get(chave) or []))
    return saida


def _caber_no_limite(historico: list[dict]) -> list[dict]:
    """Num pedido comprido demais, as leituras mais velhas perdem o miolo primeiro."""
    letras = sum(len(m["content"]) for m in historico if m["role"] == "tool" and isinstance(m["content"], str))
    prontas = []
    for m in historico:
        if letras > MUITO and m["role"] == "tool" and '"leitura_antiga"' in m["content"]:
            curta = compacto({"leitura_antiga": CORTADA, "comeco": m["content"][:600]})
            if len(curta) < len(m["content"]):
                letras -= len(m["content"]) - len(curta)
                m = {**m, "content": curta}
        prontas.append(m)
    return prontas
