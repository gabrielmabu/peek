# Janela de teste que imita uma tela de ERP (Windows Forms).
# Uso: powershell -STA -File formulario_windows.ps1 SAIDA.jsonl
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$script:numero = 1000
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Pedido de Venda'; Width = 560; Height = 360 }
$campos = [ordered]@{}
$y = 16
foreach ($nome in 'Cliente', 'CNPJ', 'Produto', 'Quantidade', 'Data de entrega') {
  $rotulo = New-Object Windows.Forms.Label -Property @{ Text = $nome; Left = 16; Top = $y + 3; Width = 120 }
  if ($nome -eq 'Produto') {
    $campo = New-Object Windows.Forms.ComboBox -Property @{ DropDownStyle = 'DropDownList' }
    [void]$campo.Items.AddRange(@("$([char]0xC1)gua 20L", "$([char]0xC1)gua 500ml"))
  } else { $campo = New-Object Windows.Forms.TextBox }
  $campo.Name = "campo$($campos.Count)"; $campo.Left = 150; $campo.Top = $y; $campo.Width = 360
  $janela.Controls.Add($rotulo); $janela.Controls.Add($campo)
  $campos[$nome] = $campo
  $y += 36
}
$aviso = New-Object Windows.Forms.Label -Property @{ Text = 'Pronto'; Left = 16; Top = $y + 50; Width = 480 }
$salvar = New-Object Windows.Forms.Button -Property @{ Text = 'Salvar'; Left = 150; Top = $y + 8 }
$salvar.Add_Click({
  if (-not $campos['Cliente'].Text) { $aviso.Text = 'Erro: informe o cliente'; return }
  $script:numero++
  $dados = [ordered]@{ evento = 'salvo'; numero = $script:numero }
  foreach ($n in $campos.Keys) { $dados[$n] = $campos[$n].Text }
  $linha = ($dados | ConvertTo-Json -Compress) + "`n"
  [IO.File]::AppendAllText($Saida, $linha, (New-Object Text.UTF8Encoding $false))
  foreach ($c in $campos.Values) { if ($c -is [Windows.Forms.ComboBox]) { $c.SelectedIndex = -1 } else { $c.Text = '' } }
  $aviso.Text = "Pedido $($script:numero) salvo com sucesso"
})
# Programa lento: demora a ver o botão do mouse subir. Se nessa hora algo tapa o Salvar, o clique não vale.
$salvar.Add_MouseDown({ Start-Sleep -Milliseconds 250 })
$janela.Controls.Add($salvar); $janela.Controls.Add($aviso)
[void]$janela.ShowDialog()
