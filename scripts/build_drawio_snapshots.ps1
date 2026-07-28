param(
    [string]$DiagramDirectory = "docs/diagrams/concept1_huy"
)

$ErrorActionPreference = "Stop"

$resolvedDirectory = [System.IO.Path]::GetFullPath($DiagramDirectory)
$svgFiles = Get-ChildItem -LiteralPath $resolvedDirectory -Filter "*.svg" |
    Where-Object { $_.BaseName -match "^(01|02|03|04)_" } |
    Sort-Object Name

if ($svgFiles.Count -ne 4) {
    throw "Expected exactly four Concept 1 SVG files in $resolvedDirectory"
}

foreach ($svgFile in $svgFiles) {
    [xml]$svgXml = Get-Content -Raw -LiteralPath $svgFile.FullName
    $width = [int]$svgXml.svg.width
    $height = [int]$svgXml.svg.height
    if ($width -le 0 -or $height -le 0) {
        throw "Invalid SVG dimensions in $($svgFile.Name)"
    }

    $svgBytes = [System.IO.File]::ReadAllBytes($svgFile.FullName)
    $base64 = [Convert]::ToBase64String($svgBytes)
    $diagramName = $svgFile.BaseName
    $drawioPath = [System.IO.Path]::ChangeExtension($svgFile.FullName, ".drawio")

    $drawio = @"
<mxfile host="app.diagrams.net" agent="Codex" version="24.7.17" type="device">
  <diagram id="$diagramName" name="$diagramName">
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
</mxfile>
"@

    [System.IO.File]::WriteAllText(
        $drawioPath,
        $drawio,
        [System.Text.UTF8Encoding]::new($false)
    )
    Write-Output "SYNCED $([System.IO.Path]::GetFileName($drawioPath)) <- $($svgFile.Name)"
}
