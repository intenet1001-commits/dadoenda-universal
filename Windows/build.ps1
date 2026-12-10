param([string]$OutputDirectory = (Join-Path $PSScriptRoot 'dist'))

$ErrorActionPreference = 'Stop'
$candidates = @(
    (Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET/Framework64/v4.0.30319/csc.exe')
    (Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET/Framework/v4.0.30319/csc.exe')
)
$compiler = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $compiler) { throw '.NET Framework 4.x C# compiler was not found.' }

$output = Join-Path ([IO.Path]::GetFullPath($OutputDirectory)) 'DadoendaUniversal.exe'
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $output) | Out-Null
$sources = 'Dashboard.cs', 'Devices.cs', 'Shortcuts.cs', 'ShortcutEditor.cs' | ForEach-Object {
    Join-Path $PSScriptRoot $_
}
& $compiler /nologo /target:winexe /platform:anycpu /optimize+ /warnaserror+ "/out:$output" '/reference:System.Windows.Forms.dll,System.Drawing.dll,System.Web.Extensions.dll' $sources
if ($LASTEXITCODE -ne 0) { throw "C# compilation failed with exit code $LASTEXITCODE." }
Get-Item -LiteralPath $output
