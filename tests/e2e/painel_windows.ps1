# Um painel desenhado como imagem: a acessibilidade não vê botão nenhum. Grava onde cada um ficou na tela.
# Uso: powershell -STA -File painel_windows.ps1 SAIDA.json
param([string]$Saida)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Painel de Vendas'; ClientSize = '900,560'; StartPosition = 'CenterScreen' }
$figura = New-Object Drawing.Bitmap 900, 560
$g = [Drawing.Graphics]::FromImage($figura)
$g.Clear([Drawing.Color]::White)
$fonte = New-Object Drawing.Font 'Segoe UI', 11
$cinza = New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(228, 232, 238))
$botoes = [ordered]@{ Atualizar = @(24, 20, 110, 34); Filtrar = @(146, 20, 100, 34); Imprimir = @(258, 20, 104, 34)
  Exportar = @(766, 500, 110, 36); Fechar = @(644, 500, 110, 36) }
foreach ($nome in $botoes.Keys) {
  $b = $botoes[$nome]
  $g.FillRectangle($cinza, $b[0], $b[1], $b[2], $b[3])
  $g.DrawString($nome, $fonte, [Drawing.Brushes]::Black, $b[0] + 16, $b[1] + 7)
}
foreach ($i in 0..5) {
  $altura = 60 + 45 * $i
  $g.FillRectangle([Drawing.Brushes]::SteelBlue, 90 + 120 * $i, 460 - $altura, 70, $altura)
}
$quadro = New-Object Windows.Forms.PictureBox -Property @{ Image = $figura; Dock = 'Fill' }
$janela.Controls.Add($quadro)
$janela.Add_Shown({
  $canto = $quadro.PointToScreen((New-Object Drawing.Point 0, 0))
  $onde = @{}
  foreach ($nome in $botoes.Keys) { $b = $botoes[$nome]; $onde[$nome] = @(($b[0] + $canto.X), ($b[1] + $canto.Y), $b[2], $b[3]) }
  [IO.File]::WriteAllText($Saida, ($onde | ConvertTo-Json -Compress))
})
[void]$janela.ShowDialog()
