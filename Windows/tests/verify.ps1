$ErrorActionPreference = 'Stop'
$windowsDirectory = Split-Path -Parent $PSScriptRoot
$compiler = @(
    (Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET/Framework64/v4.0.30319/csc.exe')
    (Join-Path ([Environment]::GetFolderPath('Windows')) 'Microsoft.NET/Framework/v4.0.30319/csc.exe')
) | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $compiler) { throw '.NET Framework 4.x C# compiler was not found.' }

$testDirectory = Join-Path ([IO.Path]::GetTempPath()) ('dadoenda-verify-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $testDirectory | Out-Null
$executable = Join-Path $testDirectory 'WindowsVerification.exe'
try {
    & $compiler /nologo /target:exe /warnaserror+ "/out:$executable" /main:WindowsVerification '/reference:System.Windows.Forms.dll,System.Drawing.dll,System.Web.Extensions.dll' (Join-Path $windowsDirectory 'Dashboard.cs') (Join-Path $windowsDirectory 'Devices.cs') (Join-Path $windowsDirectory 'Shortcuts.cs') (Join-Path $windowsDirectory 'ShortcutEditor.cs') (Join-Path $PSScriptRoot 'WindowsVerification.cs')
    if ($LASTEXITCODE -ne 0) { throw 'Windows verification compilation failed.' }
    & $executable
    if ($LASTEXITCODE -ne 0) { throw 'Windows verification failed.' }
} finally {
    if (Test-Path -LiteralPath $executable) { Remove-Item -LiteralPath $executable }
    Remove-Item -LiteralPath $testDirectory
}
