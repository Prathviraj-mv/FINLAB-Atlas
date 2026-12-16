$ErrorActionPreference = 'Stop'
$reportRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$sourceFile = Join-Path $reportRoot 'combine\Complete Project Report.docx'
$insertFile = Join-Path $PSScriptRoot 'fin_merge_source.docx'
$outputFile = Join-Path $reportRoot 'combine\combines.docx'
$pdfFile = Join-Path $PSScriptRoot 'combines.pdf'
Copy-Item -LiteralPath $sourceFile -Destination $outputFile -Force
$wordApp = $null
$combinedDoc = $null
try {
    $wordApp = New-Object -ComObject Word.Application
    $wordApp.Visible = $false
    $wordApp.DisplayAlerts = 0
    $wordApp.AutomationSecurity = 3
    $combinedDoc = $wordApp.Documents.Open($outputFile, $false, $false)
    $endRange = $combinedDoc.Range($combinedDoc.Content.End - 1, $combinedDoc.Content.End - 1)
    $endRange.InsertBreak(2)
    $endRange = $combinedDoc.Range($combinedDoc.Content.End - 1, $combinedDoc.Content.End - 1)
    $endRange.InsertFile($insertFile)
    $appendLayout = $combinedDoc.Sections.Item(2).PageSetup
    $appendLayout.PageWidth = 612
    $appendLayout.PageHeight = 792
    $appendLayout.TopMargin = 72
    $appendLayout.BottomMargin = 72
    $appendLayout.LeftMargin = 72
    $appendLayout.RightMargin = 72
    $appendLayout.HeaderDistance = 32.4
    $appendLayout.FooterDistance = 32.4
    $combinedDoc.Repaginate()
    foreach ($entry in $combinedDoc.TablesOfContents) { $entry.UpdatePageNumbers() }
    $combinedDoc.Save()
    $pageCount = $combinedDoc.ComputeStatistics(2)
    $combinedDoc.ExportAsFixedFormat($pdfFile, 17)
    Write-Output "Combined document saved with independent formatting: $pageCount pages."
} finally {
    if ($null -ne $combinedDoc) { $combinedDoc.Close(0) }
    if ($null -ne $wordApp) { $wordApp.Quit() }
    if ($null -ne $combinedDoc) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($combinedDoc) }
    if ($null -ne $wordApp) { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($wordApp) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
