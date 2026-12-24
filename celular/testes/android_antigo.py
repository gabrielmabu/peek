"""O núcleo só usa o que existe no Android mais antigo em que o Piko roda? O lint não olha o núcleo, que é Kotlin puro.

Uso: python celular/testes/android_antigo.py api-versions.xml pasta-das-classes
"""

import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MINIMO = 30


def desde(classes, nome, membro):
    """O primeiro Android com esse método ou campo, da própria classe ou de quem ela herda. None se não consta."""
    classe = classes.get(nome)
    if classe is None:
        return None
    base = int(float(classe.get("since", "1")))
    for tipo in ("method", "field"):
        for m in classe.findall(tipo):
            if m.get("name") == membro:
                return max(base, int(float(m.get("since", base))))
    pais = [p.get("name") for tipo in ("extends", "implements") for p in classe.findall(tipo)]
    herdados = [v for v in (desde(classes, p, membro) for p in pais) if v]
    return max(base, min(herdados)) if herdados else None


def main():
    classes = {c.get("name"): c for c in ET.parse(sys.argv[1]).getroot().iter("class")}
    arquivos = list(map(str, Path(sys.argv[2]).rglob("*.class")))
    codigo = subprocess.run(["javap", "-c", "-p", *arquivos], capture_output=True, text=True, check=True).stdout
    chamadas = set(re.findall(r'(?:Method|Field) (javax?/[\w/$]+)\."?([\w<>$]+)"?:(\S+)', codigo))
    novas = []
    for classe, nome, tipo in sorted(chamadas):
        versao = desde(classes, classe, nome + tipo if tipo.startswith("(") else nome)
        if versao and versao > MINIMO:
            novas.append(f"{classe}.{nome} só existe do Android de API {versao} em diante")
    print("\n".join(novas) or f"Tudo certo: {len(chamadas)} chamadas, todas na API {MINIMO}.")
    return 1 if novas or not chamadas else 0


if __name__ == "__main__":
    sys.exit(main())
