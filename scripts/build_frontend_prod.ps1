param(
    [Parameter(Mandatory = $true)]
    [string]$ApiBaseUrl
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$FrontendDir = Join-Path $RepoRoot "frontend"

$CleanUrl = $ApiBaseUrl.Trim().TrimEnd('/')
if (-not ($CleanUrl -match '^https?://')) {
    throw "ApiBaseUrl must start with http:// or https:// (got: $CleanUrl)"
}

Write-Host "Building DeliverIQ React SPA with VITE_API_BASE_URL=$CleanUrl ..."
Push-Location $FrontendDir
try {
    $env:VITE_API_BASE_URL = $CleanUrl
    if (-not $env:VITE_MAP_STYLE_URL) {
        $env:VITE_MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/positron"
    }
    if (-not $env:VITE_MAP_ATTRIBUTION) {
        $env:VITE_MAP_ATTRIBUTION = "© OpenStreetMap contributors · OpenFreeMap"
    }
    npm run build
    if ($LASTEXITCODE -ne 0) {
        throw "Frontend build failed with exit code $LASTEXITCODE"
    }
} finally {
    Remove-Item Env:VITE_API_BASE_URL -ErrorAction SilentlyContinue
    Pop-Location
}

$DistIndex = Join-Path $FrontendDir "dist\index.html"
if (-not (Test-Path $DistIndex)) {
    throw "Expected production bundle missing at $DistIndex"
}

Write-Host "Production bundle ready at $FrontendDir\dist"
Write-Host "Next deploy options (100% free, no billing card):"
Write-Host "  Firebase Hosting Spark: cd `"$RepoRoot`" ; npx --yes firebase-tools deploy --only hosting --project deliveriq-517801"
Write-Host "  Vercel CLI:             cd `"$FrontendDir`" ; npx --yes vercel --prod"
