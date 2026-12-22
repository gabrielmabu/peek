"""Servidor que responde no formato de streaming da API do Claude, seguindo um roteiro."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def servir(roteiro):
    """`roteiro` recebe (número do turno, corpo do pedido) e devolve a lista de blocos, ou o texto de uma recusa."""
    pedidos = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
            pedidos.append(corpo)
            blocos = roteiro(len(pedidos), corpo)
            if isinstance(blocos, str):
                erro = {"type": "error", "error": {"type": "invalid_request_error", "message": blocos}}
                self.send_response(400)
                self.send_header("content-type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(erro).encode())
                return
            motivo = "tool_use" if any(b["type"] == "tool_use" for b in blocos) else "end_turn"
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.end_headers()

            def manda(tipo, **dados):
                self.wfile.write(f"event: {tipo}\ndata: {json.dumps({'type': tipo, **dados})}\n\n".encode())

            uso = {"input_tokens": 100, "output_tokens": 1}
            base = {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "content": [],
                "model": corpo["model"],
            }
            manda("message_start", message={**base, "stop_reason": None, "stop_sequence": None, "usage": uso})
            for i, b in enumerate(blocos):
                if b["type"] == "text":
                    manda("content_block_start", index=i, content_block={"type": "text", "text": ""})
                    for n in range(0, len(b["text"]), 12):
                        delta = {"type": "text_delta", "text": b["text"][n : n + 12]}
                        manda("content_block_delta", index=i, delta=delta)
                else:
                    inicio = {
                        "type": "tool_use",
                        "id": f"toolu_{len(pedidos)}_{i}",
                        "name": b["name"],
                        "input": {},
                    }
                    manda("content_block_start", index=i, content_block=inicio)
                    delta = {"type": "input_json_delta", "partial_json": json.dumps(b["input"])}
                    manda("content_block_delta", index=i, delta=delta)
                manda("content_block_stop", index=i)
            manda(
                "message_delta",
                delta={"stop_reason": motivo, "stop_sequence": None},
                usage={"output_tokens": 20},
            )
            manda("message_stop")

    servidor = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{servidor.server_port}", pedidos
