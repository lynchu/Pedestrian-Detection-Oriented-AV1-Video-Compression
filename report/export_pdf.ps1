# Open the report in Word, update the table of contents and fields, save, and export a PDF next to it.
param([Parameter(Mandatory = $true)][string]$Docx)   # e.g. deliverables/<report>.docx
$Docx = (Resolve-Path $Docx).Path
$Pdf = [System.IO.Path]::ChangeExtension($Docx, ".pdf")
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx)
    foreach ($id in -20, -21) {          # wdStyleTOC1, wdStyleTOC2: compact so the TOC fits one page
        $s = $doc.Styles.Item($id)
        $s.ParagraphFormat.SpaceBefore = 0
        $s.ParagraphFormat.SpaceAfter = 1
        $s.Font.Size = 10
        $s.ParagraphFormat.LineSpacingRule = 0   # single
    }
    foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
    $doc.Fields.Update() | Out-Null
    $doc.Save()
    $doc.ExportAsFixedFormat($Pdf, 17)   # 17 = wdExportFormatPDF
    $doc.Close()
    Write-Output "wrote $Pdf"
} finally {
    $word.Quit()
}
