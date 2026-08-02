param(
    [Parameter(Mandatory = $true)][string]$InputCsv,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [Parameter(Mandatory = $true)][string]$IngestId,
    [string]$ModelArtifact
)

$arguments = @(
    '-m', 'src.ingestion.orchestrator',
    '--input', $InputCsv,
    '--output-root', $OutputRoot,
    '--ingest-id', $IngestId
)
if ($ModelArtifact) {
    $arguments += @('--model', $ModelArtifact)
}
python @arguments
