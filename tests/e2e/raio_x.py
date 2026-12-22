"""Mostra a árvore crua da página de teste no navegador. Só para investigar."""
import json, subprocess, sys, tempfile, time
from pathlib import Path
AQUI = Path(__file__).parent
sys.path.insert(0, str(AQUI.parent.parent / "src"))
from peek.mao import Mao
mao = Mao()
p = subprocess.Popen([sys.argv[1], f"--user-data-dir={tempfile.mkdtemp()}", "--no-first-run", "--no-default-browser-check", "--start-maximized", (AQUI / "pagina.html").as_uri()])
j = None
while not j:
    time.sleep(1); j = next((x for x in mao.janelas() if "Peek Teste" in x.get("title", "")), None)
time.sleep(4); mao.arvore(j["id"]); time.sleep(1)
t = time.perf_counter(); d = mao.arvore(j["id"]); print("leitura", round(time.perf_counter() - t, 2))
def v(n, p=0):
    extra = {k: n[k] for k in ("subrole", "native_id", "states", "available_actions", "value", "class_name", "ref_id") if n.get(k) and (n.get("role") in ("textfield", "combobox", "webarea", "document", "table", "cell", "tab") )}
    if n.get("name") or n.get("role") in ("webarea", "document", "table"):
        print(" " * p + n.get("role", "?"), repr(n.get("name", ""))[:60], json.dumps(extra, ensure_ascii=False)[:400])
    for f in n.get("children") or []: v(f, p + 1)
v(d["tree"])
p.kill()
