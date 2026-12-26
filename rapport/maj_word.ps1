# Met à jour les tables et renvois dans Word, puis exporte un PDF de contrôle.
param([string]$Pdf)
$f = Join-Path $PSScriptRoot 'Rapport_PFA_UrbanFlow.docx'
$w = New-Object -ComObject Word.Application; $w.Visible = $false; $w.DisplayAlerts = 0
try {
  $d = $w.Documents.Open($f)
  $d.Fields.Update() | Out-Null; $d.Repaginate()
  foreach ($t in $d.TablesOfContents) { $t.Update() }
  foreach ($t in $d.TablesOfFigures) { $t.Update() }
  $d.Save()
  if ($Pdf) { $d.ExportAsFixedFormat($Pdf, 17) }
  "pages: " + $d.ComputeStatistics(2)
  $d.Close($false)
} finally { $w.Quit() }
