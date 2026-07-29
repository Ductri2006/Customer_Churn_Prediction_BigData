param(
    [string]$RepositoryOutput = "docs/diagrams/concept1_full/Concept_1_Customer_Churn_Corrected.drawio",
    [string]$DesktopOutput = "D:\Concept_1_Customer_Churn_Corrected.drawio"
)

$ErrorActionPreference = "Stop"

$pages = @(
    @{ Name = "01 - Tổng quan Concept 1"; Svg = "docs/diagrams/concept1_full/01_concept1_end_to_end_overview.svg" },
    @{ Name = "02 - HDFS Data Flow"; Svg = "docs/diagrams/concept1_full/02_hdfs_data_flow.svg" },
    @{ Name = "03 - Module A chi tiết"; Svg = "docs/diagrams/concept1_full/03_module_a_data_preparation.svg" },
    @{ Name = "04 - Module B chi tiết"; Svg = "docs/diagrams/concept1_huy/01_module_b_training_pipeline_detail.svg" },
    @{ Name = "05 - Module C - JT-C1"; Svg = "docs/diagrams/concept1_huy/02_jt_c1_batch_scoring_detail.svg" },
    @{ Name = "06 - Module C - JT-C2"; Svg = "docs/diagrams/concept1_huy/03_jt_c2_classify_risk_detail.svg" },
    @{ Name = "07 - Module C - JT-C3"; Svg = "docs/diagrams/concept1_huy/04_jt_c3_run_summary_publish_detail.svg" },
    @{ Name = "08 - Module D chi tiết"; Svg = "docs/diagrams/concept1_full/08_module_d_reporting.svg" }
)

$repositoryRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot ".."))
$diagramFragments = [System.Collections.Generic.List[string]]::new()
$pageNumber = 0

foreach ($page in $pages) {
    $pageNumber++
    $svgPath = [System.IO.Path]::GetFullPath((Join-Path $repositoryRoot $page.Svg))
    if (-not (Test-Path -LiteralPath $svgPath)) {
        throw "Missing SVG page: $svgPath"
    }

    [xml]$svgXml = Get-Content -Raw -LiteralPath $svgPath
    $width = [int]$svgXml.svg.width
    $height = [int]$svgXml.svg.height
    if ($width -le 0 -or $height -le 0) {
        throw "Invalid SVG dimensions in $svgPath"
    }

    $svgBytes = [System.IO.File]::ReadAllBytes($svgPath)
    $base64 = [Convert]::ToBase64String($svgBytes)
    $safePageName = [System.Security.SecurityElement]::Escape($page.Name)
    $diagramId = "concept1-page-$pageNumber"

    $diagramFragments.Add(@"
  <diagram id="$diagramId" name="$safePageName">
    <mxGraphModel dx="$width" dy="$height" grid="0" gridSize="10" guides="0" tooltips="1" connect="0" arrows="0" fold="0" page="1" pageScale="1" pageWidth="$width" pageHeight="$height" background="#FFFFFF" math="0" shadow="0">
      <root>
        <mxCell id="0"/>
        <mxCell id="1" parent="0"/>
        <mxCell id="visual" value="" style="shape=image;html=1;imageAspect=0;aspect=fixed;editable=0;movable=0;resizable=0;rotatable=0;deletable=0;image=data:image/svg+xml;base64,$base64;" vertex="1" parent="1">
          <mxGeometry x="0" y="0" width="$width" height="$height" as="geometry"/>
        </mxCell>
      </root>
    </mxGraphModel>
  </diagram>
"@)
}

$drawio = @"
<mxfile host="app.diagrams.net" agent="Codex" version="24.7.17" type="device">
$($diagramFragments -join [Environment]::NewLine)
</mxfile>
"@

$repositoryOutputPath = [System.IO.Path]::GetFullPath((Join-Path $repositoryRoot $RepositoryOutput))
$repositoryOutputDirectory = [System.IO.Path]::GetDirectoryName($repositoryOutputPath)
[System.IO.Directory]::CreateDirectory($repositoryOutputDirectory) | Out-Null
[System.IO.File]::WriteAllText($repositoryOutputPath, $drawio, [System.Text.UTF8Encoding]::new($false))

$desktopOutputPath = [System.IO.Path]::GetFullPath($DesktopOutput)
[System.IO.File]::WriteAllText($desktopOutputPath, $drawio, [System.Text.UTF8Encoding]::new($false))

Write-Output "BUILT $repositoryOutputPath"
Write-Output "BUILT $desktopOutputPath"
Write-Output "PAGES $($pages.Count)"
