$ErrorActionPreference = 'Stop'
$reportRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$currentReport = Join-Path $reportRoot 'documentation\Fin_Lab_Detailed_Project_Report.docx'
$otherReport = Join-Path $reportRoot 'combine\Complete Project Report.docx'
$combinedReport = Join-Path $reportRoot 'combine\combines.docx'
$combinedPdf = Join-Path $PSScriptRoot 'combines.pdf'
if (Test-Path -LiteralPath $combinedReport) { throw 'The combined report already exists; refusing to overwrite it.' }
Copy-Item -LiteralPath $otherReport -Destination $combinedReport
$wordApp = $null
$combinedDoc = $null
try {
    $wordApp = New-Object -ComObject Word.Application
    $wordApp.Visible = $false
    $wordApp.DisplayAlerts = 0
    $wordApp.AutomationSecurity = 3
    $combinedDoc = $wordApp.Documents.Open($combinedReport, $false, $false)
    $endRange = $combinedDoc.Range($combinedDoc.Content.End - 1, $combinedDoc.Content.End - 1)
    $endRange.InsertBreak(2)
    $endRange = $combinedDoc.Range($combinedDoc.Content.End - 1, $combinedDoc.Content.End - 1)
    $endRange.InsertFile($currentReport)
    $combinedDoc.Repaginate()
    $combinedDoc.Save()
    $pageCount = $combinedDoc.ComputeStatistics(2)
    $combinedDoc.ExportAsFixedFormat($combinedPdf, 17)
    Write-Output "Combined document saved with $pageCount pages."
} finally {
    if ($null -ne $combinedDoc) { $combinedDoc.Close(0) }
    if ($null -ne $wordApp) { $wordApp.Quit() }
    if ($null -ne $combinedDoc) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($combinedDoc) }
    if ($null -ne $wordApp) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wordApp) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
