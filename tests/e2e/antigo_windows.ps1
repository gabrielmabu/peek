# ERP no estilo dos antigos, como os feitos em Delphi: menu nativo do Windows, janelas dentro da janela, campos sem nome
# para a acessibilidade, Enter passa para o seguinte, F10 grava e o programa ainda pergunta.
# Uso: powershell -STA -File antigo_windows.ps1 SAIDA.jsonl
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Gravar($dados) {
  [IO.File]::AppendAllText($Saida, ($dados | ConvertTo-Json -Compress -Depth 4) + "`n", (New-Object Text.UTF8Encoding $false))
}
$script:numero = 1000
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Sistema Comercial'; Width = 900; Height = 600; IsMdiContainer = $true; StartPosition = 'Manual'; Left = 80; Top = 60 }
$menu = New-Object Windows.Forms.MainMenu
function Item($nome) { New-Object Windows.Forms.MenuItem $nome }
$cadastros = Item '&Cadastros'; $movimento = Item '&Movimento'; $financeiro = Item '&Financeiro'
$pedido = Item '&Pedido de venda'; $baixar = Item "&Baixar t$([char]0xED)tulo"
[void]$cadastros.MenuItems.Add((Item '&Clientes')); [void]$cadastros.MenuItems.Add((Item '&Produtos'))
[void]$financeiro.MenuItems.Add($baixar); [void]$financeiro.MenuItems.Add((Item '&Estornar'))
[void]$movimento.MenuItems.Add($pedido); [void]$movimento.MenuItems.Add($financeiro)
[void]$movimento.MenuItems.Add((Item '-')); [void]$movimento.MenuItems.Add((Item '&Sair'))
[void]$menu.MenuItems.Add($cadastros); [void]$menu.MenuItems.Add($movimento)
$janela.Menu = $menu
$rodape = New-Object Windows.Forms.StatusBar -Property @{ Text = 'Pronto' }
$janela.Controls.Add($rodape)
$fonte = New-Object Drawing.Font 'Tahoma', 9

function Tela($titulo, $nomes, $evento, $alto) {
  $tela = New-Object Windows.Forms.Form -Property @{ Text = $titulo; Width = 520; Height = $alto; MdiParent = $janela; KeyPreview = $true; StartPosition = 'Manual'; Left = 30; Top = 20 }
  $campos = [ordered]@{}; $y = 20
  foreach ($nome in $nomes) {
    $c = New-Object Windows.Forms.TextBox -Property @{ Left = 130; Top = $y; Width = 300 }
    $tela.Controls.Add($c); $campos[$nome] = $c; $y += 34
  }
  # O nome do campo é só desenho, como o TLabel do Delphi: a acessibilidade não vê.
  $tela.Add_Paint({ param($quem, $e)
    $yy = 23; foreach ($n in $nomes) { $e.Graphics.DrawString($n, $fonte, [Drawing.Brushes]::Black, 20, $yy); $yy += 34 }
  }.GetNewClosure())
  $codigo = $campos[$nomes[0]]; $cliente = $campos[$nomes[1]]
  $codigo.Add_Leave({ if ($codigo.Text) { $cliente.Text = @{ '10' = 'Bar do Porto'; '20' = 'Padaria Sol' }[$codigo.Text] } }.GetNewClosure())
  $tela.Add_KeyDown({ param($quem, $e)
    if ($e.KeyCode -eq 'Enter') { $e.SuppressKeyPress = $true; [void]$tela.SelectNextControl($tela.ActiveControl, $true, $true, $true, $true) }
    if ($e.KeyCode -eq 'F10') {
      $e.SuppressKeyPress = $true
      if ([Windows.Forms.MessageBox]::Show($janela, "Confirma a grava$([char]0xE7)$([char]0xE3)o?", $titulo, 'YesNo', 'Question') -eq 'Yes') {
        $dados = [ordered]@{ evento = $evento }
        foreach ($n in $campos.Keys) { $dados[$n] = $campos[$n].Text }
        Gravar $dados; $script:numero++
        foreach ($n in $campos.Keys) { $campos[$n].Text = '' }
        $rodape.Text = "$titulo gravado"
        [void]$campos[$nomes[0]].Focus()
      }
    }
  }.GetNewClosure())
  $tela.Show()
  [void]$codigo.Focus()
}
$pedido.Add_Click({ Tela 'Pedido de venda' @("C$([char]0xF3)digo", 'Cliente', 'Produto', 'Quantidade', 'Entrega') 'pedido' 260 })
$baixar.Add_Click({ Tela "Baixar t$([char]0xED)tulo" @("C$([char]0xF3)digo", 'Cliente', "N$([char]0xFA)mero") 'baixa' 190 })
[void]$janela.ShowDialog()
