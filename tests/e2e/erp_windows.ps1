# ERP de mentira para o teste de ensinar: menu, janela que abre, lista, F10 e um botão desenhado, sem nome.
# Uso: powershell -STA -File erp_windows.ps1 SAIDA.jsonl
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
function Gravar($dados) {
  [IO.File]::AppendAllText($Saida, ($dados | ConvertTo-Json -Compress -Depth 4) + "`n", (New-Object Text.UTF8Encoding $false))
}
$titulo = "t$([char]0xED)tulo"
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Contas a Receber'; Width = 760; Height = 460; StartPosition = 'Manual'; Left = 120; Top = 90 }
$menu = New-Object Windows.Forms.MenuStrip
$movimento = New-Object Windows.Forms.ToolStripMenuItem 'Movimento'
$baixar = New-Object Windows.Forms.ToolStripMenuItem "Baixar $titulo"
$incluir = New-Object Windows.Forms.ToolStripMenuItem 'Incluir'
[void]$movimento.DropDownItems.Add($incluir); [void]$movimento.DropDownItems.Add($baixar); [void]$movimento.DropDownItems.Add('Excluir')
[void]$menu.Items.Add($movimento); [void]$menu.Items.Add((New-Object Windows.Forms.ToolStripMenuItem 'Cadastros'))
$janela.MainMenuStrip = $menu; $janela.Controls.Add($menu)
$aviso = New-Object Windows.Forms.Label -Property @{ Text = 'Pronto'; Left = 20; Top = 380; Width = 600 }
$janela.Controls.Add($aviso)

# Um botão que a acessibilidade não vê: é só desenho.
$figura = New-Object Drawing.Bitmap 420, 120
$g = [Drawing.Graphics]::FromImage($figura); $g.Clear([Drawing.Color]::WhiteSmoke)
$fonte = New-Object Drawing.Font 'Segoe UI', 11
$i = 0
foreach ($nome in 'Imprimir', 'Gerar remessa', 'Fechar dia') {
  $g.FillRectangle([Drawing.Brushes]::LightSteelBlue, 10 + 136 * $i, 40, 126, 36)
  $g.DrawString($nome, $fonte, [Drawing.Brushes]::Black, 18 + 136 * $i, 48); $i++
}
$desenho = New-Object Windows.Forms.PictureBox -Property @{ Image = $figura; Left = 20; Top = 60; Width = 420; Height = 120 }
$desenho.Add_MouseClick({
  param($quem, $e)
  $qual = @('Imprimir', 'Gerar remessa', 'Fechar dia')[[Math]::Min(2, [Math]::Floor(($e.X - 10) / 136))]
  Gravar ([ordered]@{ evento = 'desenho'; botao = $qual }); $aviso.Text = "$qual acionado"
})
$janela.Controls.Add($desenho)

# Pedido com grade de itens.
$incluir.Add_Click({
  $tela = New-Object Windows.Forms.Form -Property @{ Text = 'Pedido'; Width = 520; Height = 360; StartPosition = 'Manual'; Left = 260; Top = 180 }
  # A ordem importa: o Windows Forms dá a cada campo o nome do rótulo que veio logo antes.
  $um = New-Object Windows.Forms.Label -Property @{ Text = "C$([char]0xF3)digo"; Left = 16; Top = 19; Width = 55 }
  $codigo = New-Object Windows.Forms.TextBox -Property @{ Left = 74; Top = 16; Width = 60 }
  $dois = New-Object Windows.Forms.Label -Property @{ Text = 'Cliente'; Left = 150; Top = 19; Width = 50 }
  $cliente = New-Object Windows.Forms.TextBox -Property @{ Left = 204; Top = 16; Width = 266; TabStop = $false }
  # Como em muito ERP: o nome só aparece quando se sai do campo, e Enter passa para o seguinte.
  $codigo.Add_Leave({ if ($codigo.Text) { $cliente.Text = @{ '10' = 'Bar do Porto'; '20' = 'Padaria Sol' }[$codigo.Text] } })
  $codigo.Add_KeyDown({ param($quem, $e) if ($e.KeyCode -eq 'Enter') { $e.SuppressKeyPress = $true; [void]$tela.SelectNextControl($codigo, $true, $true, $true, $true) } })
  $grade = New-Object Windows.Forms.DataGridView -Property @{ Left = 16; Top = 52; Width = 470; Height = 200; RowHeadersVisible = $false }
  foreach ($nome in 'Produto', 'Quantidade') { [void]$grade.Columns.Add($nome, $nome) }
  $gravar = New-Object Windows.Forms.Button -Property @{ Text = 'Gravar pedido'; Left = 16; Top = 266; Width = 130 }
  $gravar.Add_Click({
    $linhas = @()
    foreach ($l in $grade.Rows) { if (-not $l.IsNewRow) { $linhas += ,@($l.Cells | ForEach-Object { [string]$_.Value }) } }
    Gravar ([ordered]@{ evento = 'pedido'; Cliente = $cliente.Text; itens = $linhas }); $aviso.Text = 'Pedido gravado'; $tela.Close()
  })
  $tela.Controls.AddRange(@($um, $codigo, $dois, $cliente, $grade, $gravar))
  [void]$tela.ShowDialog($janela)
})

$baixar.Add_Click({
  $tela = New-Object Windows.Forms.Form -Property @{ Text = "Baixar $titulo"; Width = 480; Height = 300; KeyPreview = $true; StartPosition = 'Manual'; Left = 240; Top = 200 }
  $campos = [ordered]@{}; $y = 20
  foreach ($nome in "N$([char]0xFA)mero", 'Vendedor', 'Total') {
    $tela.Controls.Add((New-Object Windows.Forms.Label -Property @{ Text = $nome; Left = 16; Top = $y + 3; Width = 90 }))
    if ($nome -eq 'Vendedor') {
      $c = New-Object Windows.Forms.ComboBox -Property @{ DropDownStyle = 'DropDownList' }
      [void]$c.Items.AddRange(@('Ana', 'Bruno', 'Carla'))
    } else { $c = New-Object Windows.Forms.TextBox }
    $c.Left = 120; $c.Top = $y; $c.Width = 300; $tela.Controls.Add($c); $campos[$nome] = $c; $y += 38
  }
  $juros = New-Object Windows.Forms.CheckBox -Property @{ Text = 'Com juros'; Left = 120; Top = $y; Width = 200 }
  $tela.Controls.Add($juros)
  # O total o programa calcula sozinho.
  $campos["N$([char]0xFA)mero"].Add_TextChanged({ $campos['Total'].Text = if ($campos["N$([char]0xFA)mero"].Text) { '120,00' } else { '' } })
  $confirmar = New-Object Windows.Forms.Button -Property @{ Text = 'Confirmar'; Left = 120; Top = $y + 40; Width = 120 }
  $confirmar.Add_Click({
    $dados = [ordered]@{ evento = 'baixa' }
    foreach ($n in $campos.Keys) { $dados[$n] = $campos[$n].Text }
    $dados['Com juros'] = $juros.Checked
    Gravar $dados; $aviso.Text = "$titulo baixado"; $tela.Close()
  })
  $tela.Controls.Add($confirmar)
  [void]$tela.ShowDialog($janela)
})
[void]$janela.ShowDialog()
