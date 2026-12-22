# Janela de teste com grade de itens, como a de um ERP (Windows Forms, DataGridView).
# Uso: powershell -STA -File grade_windows.ps1 SAIDA.json
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Itens do Pedido'; Width = 620; Height = 420; Left = 60; Top = 60; StartPosition = 'Manual' }
$grade = New-Object Windows.Forms.DataGridView -Property @{ Left = 16; Top = 16; Width = 570; Height = 280; RowHeadersVisible = $false }
foreach ($nome in 'Produto', 'Quantidade', "Pre$([char]0xE7)o") { [void]$grade.Columns.Add($nome, $nome) }
$aviso = New-Object Windows.Forms.Label -Property @{ Text = 'Pronto'; Left = 160; Top = 316; Width = 400 }
$gravar = New-Object Windows.Forms.Button -Property @{ Text = 'Gravar itens'; Left = 16; Top = 310; Width = 120 }
$gravar.Add_Click({
  $linhas = @()
  foreach ($l in $grade.Rows) { if (-not $l.IsNewRow) { $linhas += ,@($l.Cells | ForEach-Object { [string]$_.Value }) } }
  [IO.File]::WriteAllText($Saida, (ConvertTo-Json @{ itens = $linhas } -Depth 4 -Compress), (New-Object Text.UTF8Encoding $false))
  $aviso.Text = "$($linhas.Count) itens gravados"
})
$excluir = New-Object Windows.Forms.Button -Property @{ Text = 'Excluir tudo'; Left = 16; Top = 340; Width = 120 }
$excluir.Add_Click({
  $r = [Windows.Forms.MessageBox]::Show("Excluir todos os itens?", 'Confirme', 'YesNo')
  if ($r -eq 'Yes') { $grade.Rows.Clear(); $aviso.Text = "Tudo exclu$([char]0xED)do" }
})
$janela.Controls.AddRange(@($grade, $gravar, $excluir, $aviso))
[void]$janela.ShowDialog()
