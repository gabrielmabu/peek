"""A mesma conversa com outro modelo: Ollama no próprio computador, Gemini ou qualquer API compatível."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from .agente import INSTRUCAO, Agente, separar_frases
from .ferramentas import ESQUEMAS

FERRAMENTAS = [
    {
        "type": "function",
        "function": {"name": e["name"], "description": e["description"], "parameters": e["input_schema"]},
    }
    for e in ESQUEMAS
]


class Pronta:
    """O mínimo que o Agente precisa saber de uma resposta."""

    def __init__(self, chamadas: list):
        self.stop_reason = "tool_use" if chamadas else "end_turn"
        self.chamadas = chamadas


class AgenteCompativel(Agente):
    def __init__(self, url: str, chave: str, ferramentas, frase, texto, passo, modelo: str):
        super().__init__(None, ferramentas, frase, texto, passo, modelo)
        endereco = re.match(r"(https?)://([^/:]+)", url)
        if not endereco or (endereco[1] == "http" and endereco[2] not in ("localhost", "127.0.0.1")):
            raise RuntimeError("O endereço do modelo precisa ser https, ou http só neste computador.")
        self.url, self.chave = url.rstrip("/") + "/chat/completions", chave

    def _turno(self):
        corpo = {
            "model": self.modelo,
            "messages": [{"role": "system", "content": INSTRUCAO}, *self.historico],
            "tools": FERRAMENTAS,
        }
        pedido = urllib.request.Request(
            self.url, json.dumps(corpo).encode(), {"content-type": "application/json", "user-agent": "peek"}
        )
        if self.chave:
            pedido.add_header("authorization", f"Bearer {self.chave}")
        try:
            with urllib.request.urlopen(pedido, timeout=180) as r:
                mensagem = json.load(r)["choices"][0]["message"]
        except urllib.error.HTTPError as erro:
            motivo = {
                401: "a chave não foi aceita",
                404: "não achei esse modelo",
                429: "o limite de uso acabou",
            }
            raise RuntimeError(motivo.get(erro.code, f"o modelo respondeu com erro {erro.code}")) from None
        except (OSError, KeyError, IndexError, json.JSONDecodeError):
            raise RuntimeError("não consegui falar com o modelo. Ele está ligado?") from None
        if self.cancelado.is_set():
            return None, ""
        self.historico.append({k: v for k, v in mensagem.items() if v is not None})
        # Alguns modelos abertos escrevem o raciocínio junto da resposta.
        texto = re.sub(r"<think>.*?</think>", "", mensagem.get("content") or "", flags=re.S).strip()
        if texto:
            self.texto(texto)
            prontas, resto = separar_frases(texto)
            for f in [*prontas, resto]:
                if f.strip():
                    self.frase(f.strip())
        return Pronta(mensagem.get("tool_calls") or []), texto

    def _usar_ferramentas(self, mensagem) -> None:
        for chamada in mensagem.chamadas:
            nome = chamada["function"]["name"]
            try:
                dados = json.loads(chamada["function"].get("arguments") or "{}")
            except json.JSONDecodeError:
                dados = None
            if self.cancelado.is_set():
                saida = "a pessoa interrompeu antes desta ação"
            elif not isinstance(dados, dict):
                saida = "pedido malformado"
            else:
                self.passo(nome)
                saida, _ = self.ferramentas.usar(nome, dados)
            self.historico.append({"role": "tool", "tool_call_id": chamada.get("id", nome), "content": saida})
