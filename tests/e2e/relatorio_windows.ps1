# Um programa que exporta: demora a responder e abre o "Salvar como" do Windows. Grava em SAIDA o nome escolhido.
# Uso: powershell -STA -File relatorio_windows.ps1 SAIDA.json PASTA
param([string]$Saida, [string]$Pasta)
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$janela = New-Object Windows.Forms.Form -Property @{ Text = 'Vendas do dia'; ClientSize = '700,420'; StartPosition = 'CenterScreen' }
$botao = New-Object Windows.Forms.Button -Property @{ Text = 'Exportar'; Location = '20,20'; Size = '140,40' }
$aviso = New-Object Windows.Forms.Label -Property @{ Location = '20,360'; Size = '600,24' }
$relogio = New-Object Windows.Forms.Timer -Property @{ Interval = 1500 }
$relogio.Add_Tick({
  $relogio.Stop()
  $escolha = New-Object Windows.Forms.SaveFileDialog -Property @{ FileName = 'relatorio'; InitialDirectory = $Pasta }
  $escolha.Filter = 'Planilha CSV (*.csv)|*.csv'
  if ($escolha.ShowDialog($janela) -eq 'OK') {
    [IO.File]::WriteAllText($escolha.FileName, "cliente;valor`r`n")
    [IO.File]::WriteAllText($Saida, (@{ nome = [IO.Path]::GetFileName($escolha.FileName) } | ConvertTo-Json -Compress))
    $aviso.Text = 'Arquivo salvo'
  }
})
$botao.Add_Click({ $relogio.Start() })
$janela.Controls.AddRange(@($botao, $aviso))
[void]$janela.ShowDialog()
