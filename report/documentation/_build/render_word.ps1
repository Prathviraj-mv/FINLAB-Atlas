$ErrorActionPreference = 'Stop'
$reportPath = Join-Path (Split-Path -Parent $PSScriptRoot) 'Fin_Lab_Complete_Project_Report.docx'
$reportPdf = Join-Path $PSScriptRoot 'Fin_Lab_Complete_Project_Report.pdf'
$wordApp = $null
$reportDoc = $null
try {
    $wordApp = New-Object -ComObject Word.Application
    $wordApp.Visible = $false
    $wordApp.DisplayAlerts = 0
    $wordApp.AutomationSecurity = 3
    $reportDoc = $wordApp.Documents.Open($reportPath, $false, $false)
    $reportDoc.Repaginate()
    foreach ($tocEntry in $reportDoc.TablesOfContents) { $tocEntry.Update() }
    $reportDoc.Fields.Update() | Out-Null
    $reportDoc.Repaginate()
    foreach ($tocEntry in $reportDoc.TablesOfContents) { $tocEntry.UpdatePageNumbers() }
    $reportDoc.Save()
    $pageCount = $reportDoc.ComputeStatistics(2)
    $reportDoc.ExportAsFixedFormat($reportPdf, 17)
    Write-Output "Word rendered $pageCount pages."
} finally {
    if ($null -ne $reportDoc) { $reportDoc.Close(0) }
    if ($null -ne $wordApp) { $wordApp.Quit() }
    if ($null -ne $reportDoc) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($reportDoc) }
    if ($null -ne $wordApp) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wordApp) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
