"""O voltar-sozinho.cmd num Windows de verdade, com um celular de mentira no lugar do cabo. Só roda no Windows."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ARQUIVO = Path(__file__).parent.parent / "voltar-sozinho.cmd"
COMPILADOR = Path(os.environ.get("WINDIR", "C:/Windows"), "Microsoft.NET/Framework64/v4.0.30319/csc.exe")
# Anota o que pediram e responde como o adb responderia. PROBLEMA diz qual comando o celular recusa.
CELULAR = """
using System; using System.IO;
class Adb {
    static int Main(string[] partes) {
        string pedido = string.Join(" ", partes), problema = Environment.GetEnvironmentVariable("PROBLEMA");
        File.AppendAllText(Environment.GetEnvironmentVariable("PEDIDOS"), pedido + "\\n");
        if (string.IsNullOrEmpty(problema) || !pedido.Contains(problema)) return 0;
        Console.Error.WriteLine("java.lang.SecurityException: grantRuntimePermission");
        return 255;
    }
}
"""


@unittest.skipUnless(sys.platform == "win32", "só no Windows")
class Cabo(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.temp, ignore_errors=True)

    def abrir(self, problema="", segundos=60, programa=("cmd", "/c", str(ARQUIVO))):
        ambiente = os.environ | {
            "TEMP": str(self.temp),
            "PEDIDOS": str(self.temp / "pedidos.txt"),
            "PROBLEMA": problema,
        }
        feito = subprocess.run(programa, env=ambiente, input=b"\r\n", capture_output=True, timeout=segundos)
        texto = (feito.stdout + feito.stderr).decode("utf-8", "replace")
        print(texto)
        pedidos = self.temp / "pedidos.txt"
        return texto, pedidos.read_text().splitlines() if pedidos.exists() else []

    def fingir(self):
        pasta = self.temp / "piko-celular" / "platform-tools"
        pasta.mkdir(parents=True)
        (self.temp / "adb.cs").write_text(CELULAR, encoding="utf-8")
        subprocess.run([COMPILADOR, "/nologo", f"/out:{pasta / 'adb.exe'}", str(self.temp / "adb.cs")], check=True)

    def test_libera(self):
        self.fingir()
        texto, pedidos = self.abrir()
        self.assertIn("Pronto! Quando você abrir o banco, o Piko se desliga.", texto)
        self.assertIn("desligue a depuração USB", texto)
        piko = "io.github.gabrielmabu.piko"
        self.assertIn(f"-d shell pm grant {piko} android.permission.WRITE_SECURE_SETTINGS", pedidos)
        self.assertIn(f"-d shell appops set {piko} GET_USAGE_STATS allow", pedidos)
        self.assertEqual(pedidos[-1], "kill-server")

    def test_a_linha_de_colar(self):
        """A linha do LEIA-ME, no Prompt de Comando e no PowerShell. A internet vira uma pasta com espaço no nome."""
        linha = re.search(r'^cmd /c ".*"$', (ARQUIVO.parent / "README.md").read_text(encoding="utf-8"), re.MULTILINE)[0]
        linha, trocas = re.subn(r"https://\S+", ARQUIVO.resolve().as_uri(), linha)
        self.assertEqual(trocas, 1)
        self.temp /= "com espaço"
        self.temp.mkdir()
        self.fingir()
        for programa in (linha, ["powershell", "-NoProfile", "-Command", linha]):
            texto, pedidos = self.abrir(programa=programa)
            self.assertIn("Pronto! Quando você abrir o banco, o Piko se desliga.", texto)
            self.assertEqual(pedidos[-1], "kill-server")
            (self.temp / "pedidos.txt").unlink()

    def test_o_celular_recusa(self):
        self.fingir()
        texto, pedidos = self.abrir("pm grant")
        self.assertIn("Depuração USB (Configurações de segurança)", texto)
        self.assertIn("SecurityException", texto)
        self.assertNotIn("Pronto!", texto)
        self.assertFalse([p for p in pedidos if "appops" in p])

    def test_sem_o_piko(self):
        self.fingir()
        texto, _ = self.abrir("pm path")
        self.assertIn("Não achei o Piko neste celular", texto)

    def test_baixa_o_programa_do_google(self):
        """Sem celular no cabo ele espera para sempre, então o teste o fecha depois de ver que o programa chegou."""
        ambiente = os.environ | {"TEMP": str(self.temp)}
        aberto = subprocess.Popen(["cmd", "/c", str(ARQUIVO)], env=ambiente, stdout=subprocess.PIPE)
        try:
            for linha in aberto.stdout:
                print(linha.decode("utf-8", "replace"), end="")
                self.assertNotIn("Não consegui".encode(), linha)
                if b"Esperando o celular" in linha:
                    break
            adb = self.temp / "piko-celular" / "platform-tools" / "adb.exe"
            versao = subprocess.run([adb, "version"], capture_output=True, text=True).stdout
            self.assertIn("Android Debug Bridge", versao)
        finally:
            subprocess.run(["taskkill", "/f", "/t", "/pid", str(aberto.pid)], capture_output=True)
            subprocess.run(
                [self.temp / "piko-celular" / "platform-tools" / "adb.exe", "kill-server"], capture_output=True
            )


if __name__ == "__main__":
    unittest.main()
