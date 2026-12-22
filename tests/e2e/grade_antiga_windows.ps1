# Pedido com itens numa grade como a do Delphi. Para o Windows é uma janela de classe TDBGrid, sem linhas nem colunas que
# se possam perguntar: o texto é desenho, e escrever abre uma caixinha em cima da célula. F10 grava.
# Uso: powershell -STA -File grade_antiga_windows.ps1 SAIDA.jsonl
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

public class Celula : TextBox {
  protected override bool IsInputKey(Keys tecla) { return true; }
}

public class Grade : Control {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
  struct Classe {
    public int tamanho, estilo; public IntPtr proc; public int extra1, extra2;
    public IntPtr modulo, icone, cursor, fundo; public string menu, nome; public IntPtr icone2;
  }
  [DllImport("user32", CharSet = CharSet.Unicode)] static extern ushort RegisterClassExW(ref Classe c);
  [DllImport("kernel32", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandleW(string nome);
  [DllImport("kernel32", CharSet = CharSet.Ansi)] static extern IntPtr GetProcAddress(IntPtr modulo, string nome);

  public static readonly string[] Colunas = { "Produto", "Quantidade", "Pre\u00e7o" };
  static readonly int[] Largura = { 220, 100, 100 };
  const int Alto = 22;
  public string[,] Valores = new string[7, 3];
  public int Linha, Coluna;
  Celula celula = new Celula { Visible = false, BorderStyle = BorderStyle.None };

  static Grade() {
    var c = new Classe { estilo = 0x4008, nome = "TDBGrid" };
    c.tamanho = Marshal.SizeOf(typeof(Classe));
    c.proc = GetProcAddress(GetModuleHandleW("user32.dll"), "DefWindowProcW");
    c.modulo = GetModuleHandleW(null);
    if (RegisterClassExW(ref c) == 0) throw new Exception("TDBGrid: " + Marshal.GetLastWin32Error());
  }

  public Grade() {
    SetStyle(ControlStyles.Selectable | ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint, true);
    BackColor = Color.White;
    Controls.Add(celula);
    celula.KeyDown += (quem, e) => {
      if (e.KeyCode == Keys.Tab || e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; Fechar(); Andar(); }
    };
  }

  protected override CreateParams CreateParams { get { var p = base.CreateParams; p.ClassName = "TDBGrid"; return p; } }
  protected override bool IsInputKey(Keys tecla) { return true; }

  Rectangle Onde(int linha, int coluna) {
    int x = 0;
    for (int i = 0; i < coluna; i++) x += Largura[i];
    return new Rectangle(x, Alto * (linha + 1), Largura[coluna], Alto);
  }

  public void Fechar() {
    if (!celula.Visible) return;
    Valores[Linha, Coluna] = celula.Text;
    Focus();
    celula.Visible = false;
    Invalidate();
  }

  void Andar() {
    if (++Coluna == 3) { Coluna = 0; Linha++; }
    Invalidate();
  }

  protected override void OnKeyDown(KeyEventArgs e) {
    base.OnKeyDown(e);
    if (e.KeyCode == Keys.Tab || e.KeyCode == Keys.Enter) { e.SuppressKeyPress = true; Andar(); }
  }

  protected override void OnKeyPress(KeyPressEventArgs e) {
    base.OnKeyPress(e);
    if (e.KeyChar < ' ') return;
    var onde = Onde(Linha, Coluna);
    celula.Bounds = new Rectangle(onde.X + 2, onde.Y + 3, onde.Width - 4, Alto - 4);
    celula.Text = e.KeyChar.ToString();
    celula.Visible = true;
    celula.Focus();
    celula.SelectionStart = 1;
    celula.SelectionLength = 0;
  }

  protected override void OnMouseDown(MouseEventArgs e) {
    base.OnMouseDown(e);
    Fechar();
    Linha = Math.Max(0, e.Y / Alto - 1);
    Coluna = e.X < 220 ? 0 : e.X < 320 ? 1 : 2;
    Focus();
    Invalidate();
  }

  protected override void OnPaint(PaintEventArgs e) {
    for (int c = 0; c < 3; c++) {
      var titulo = Onde(-1, c);
      e.Graphics.FillRectangle(Brushes.Gainsboro, titulo);
      e.Graphics.DrawString(Colunas[c], Font, Brushes.Black, titulo.X + 3, 4);
      for (int l = 0; l < 7; l++) {
        var onde = Onde(l, c);
        if (l == Linha && c == Coluna) e.Graphics.FillRectangle(Brushes.LightSkyBlue, onde);
        e.Graphics.DrawRectangle(Pens.Silver, onde);
        e.Graphics.DrawString(Valores[l, c] ?? "", Font, Brushes.Black, onde.X + 3, onde.Y + 4);
      }
    }
  }
}
'@
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Pedido com Itens'; Width = 520; Height = 360; KeyPreview = $true; StartPosition = 'Manual'; Left = 120; Top = 90 }
$fonte = New-Object Drawing.Font 'Tahoma', 9
$nomes = "C$([char]0xF3)digo", 'Cliente'
$codigo = New-Object Windows.Forms.TextBox -Property @{ Left = 90; Top = 16; Width = 80 }
$cliente = New-Object Windows.Forms.TextBox -Property @{ Left = 90; Top = 46; Width = 300; TabStop = $false }
$grade = New-Object Grade -Property @{ Left = 16; Top = 84; Width = 422; Height = 178; Font = $fonte }
$janela.Controls.AddRange(@($codigo, $cliente, $grade))
$janela.Add_Paint({ param($quem, $e)
  $e.Graphics.DrawString($nomes[0], $fonte, [Drawing.Brushes]::Black, 20, 19)
  $e.Graphics.DrawString($nomes[1], $fonte, [Drawing.Brushes]::Black, 20, 49)
})
$codigo.Add_KeyDown({ param($quem, $e)
  if ($e.KeyCode -ne 'Enter') { return }
  $e.SuppressKeyPress = $true
  $cliente.Text = @{ '10' = 'Bar do Porto'; '20' = 'Padaria Sol' }[$codigo.Text]
  [void]$grade.Focus()
})
$janela.Add_KeyDown({ param($quem, $e)
  if ($e.KeyCode -ne 'F10') { return }
  $e.SuppressKeyPress = $true
  $grade.Fechar()
  $itens = @(0..6 | Where-Object { $grade.Valores[$_, 0] } | ForEach-Object { , @($grade.Valores[$_, 0], $grade.Valores[$_, 1], $grade.Valores[$_, 2]) })
  $dados = @{ codigo = $codigo.Text; cliente = $cliente.Text; itens = $itens } | ConvertTo-Json -Compress -Depth 4
  [IO.File]::AppendAllText($Saida, $dados + "`n", (New-Object Text.UTF8Encoding $false))
  $codigo.Text = ''; $cliente.Text = ''; $grade.Valores = New-Object 'string[,]' 7, 3
  $grade.Linha = 0; $grade.Coluna = 0; $grade.Invalidate()
  [void]$codigo.Focus()
})
[void]$janela.ShowDialog()
