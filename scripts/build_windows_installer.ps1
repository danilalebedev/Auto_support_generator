param([switch]$UpdateTrackedInstaller)

$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$setupScript = Join-Path $root "Setup Auto SI Generator.ps1"

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host "Local .venv was not found. Running setup first..."
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $setupScript -NoPause
    if ($LASTEXITCODE -ne 0) {
        throw "Environment setup failed with exit code $LASTEXITCODE."
    }
}
if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "Python virtual environment was not created. Run Setup Auto SI Generator.bat manually and try again."
}

Write-Host "Installing build and MCP dependencies..."
& $venvPython -m pip install --prefer-binary ("${root}[agent,build]")
if ($LASTEXITCODE -ne 0) {
    throw "Build or MCP dependency installation failed with exit code $LASTEXITCODE."
}

$distDir = Join-Path $root "dist"
$buildDir = Join-Path $root "build\pyinstaller"
$setupBuildDir = Join-Path $root "build\pyinstaller-setup"
$uninstallBuildDir = Join-Path $root "build\pyinstaller-uninstall"
$specDir = Join-Path $root "build\pyinstaller-spec"
$entryPoint = Join-Path $root "scripts\auto_support_generator_app.py"
$agentEntryPoint = Join-Path $root "scripts\auto_support_generator_agent.py"
$installerEntryPoint = Join-Path $root "scripts\auto_support_generator_installer.py"
$uninstallerEntryPoint = Join-Path $root "scripts\auto_support_generator_uninstall.py"
$mnovaScript = Join-Path $root "src\si_generator\resources\scripts\extract_nmr_report.qs"
$assets = Join-Path $root "src\si_generator\resources\assets"
$mngpStyles = Join-Path $root "src\si_generator\resources\mngp_styles"
$templates = Join-Path $root "src\si_generator\templates"
$reagentCatalog = Join-Path $root "src\si_generator\resources\reagents"
$agentRules = Join-Path $root "src\si_generator\resources\agent_rules.md"
$setupExe = Join-Path $distDir "AutoSupportGeneratorSetup.exe"
$uninstallExe = Join-Path $distDir "AutoSupportGeneratorUninstall.exe"
$sedPath = Join-Path $distDir "AutoSupportGeneratorSetup.sed"

foreach ($oldFile in @($setupExe, $sedPath)) {
    if (Test-Path -LiteralPath $oldFile) {
        Remove-Item -LiteralPath $oldFile -Force
    }
}

Write-Host "Building AutoSupportGenerator.exe..."
& $venvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --log-level=WARN `
    --onefile `
    --windowed `
    --name AutoSupportGenerator `
    --paths (Join-Path $root "src") `
    --collect-all gemmi `
    --collect-all matplotlib `
    --collect-all pypdf `
    --add-data "$mnovaScript;scripts" `
    --add-data "$assets;assets" `
    --add-data "$mngpStyles;mngp_styles" `
    --add-data "$templates;si_generator/templates" `
    --add-data "$reagentCatalog;si_generator/resources/reagents" `
    --distpath $distDir `
    --workpath $buildDir `
    --specpath $specDir `
    $entryPoint
if ($LASTEXITCODE -ne 0) {
    throw "AutoSupportGenerator.exe build failed with exit code $LASTEXITCODE."
}

$appExe = Join-Path $distDir "AutoSupportGenerator.exe"
if (-not (Test-Path -LiteralPath $appExe)) {
    throw "PyInstaller did not create $appExe"
}

Write-Host "Building AutoSupportGeneratorAgent.exe..."
$agentExe = Join-Path $distDir "AutoSupportGeneratorAgent.exe"
& $venvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --log-level=WARN `
    --onefile `
    --console `
    --name AutoSupportGeneratorAgent `
    --paths (Join-Path $root "src") `
    --copy-metadata mcp `
    --collect-all gemmi `
    --collect-all matplotlib `
    --collect-all pypdf `
    --add-data "$mnovaScript;scripts" `
    --add-data "$mngpStyles;mngp_styles" `
    --add-data "$templates;si_generator/templates" `
    --add-data "$reagentCatalog;si_generator/resources/reagents" `
    --add-data "$agentRules;si_generator/resources" `
    --distpath $distDir `
    --workpath (Join-Path $buildDir "agent") `
    --specpath $specDir `
    $agentEntryPoint
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $agentExe)) {
    throw "PyInstaller did not create $agentExe"
}

Write-Host "Building AutoSupportGeneratorUninstall.exe..."
& $venvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --log-level=WARN `
    --onefile `
    --windowed `
    --name AutoSupportGeneratorUninstall `
    --paths (Join-Path $root "scripts") `
    --distpath $distDir `
    --workpath $uninstallBuildDir `
    --specpath $specDir `
    $uninstallerEntryPoint
if ($LASTEXITCODE -ne 0) {
    throw "AutoSupportGeneratorUninstall.exe build failed with exit code $LASTEXITCODE."
}
if (-not (Test-Path -LiteralPath $uninstallExe)) {
    throw "PyInstaller did not create $uninstallExe"
}

$payloadDir = Join-Path $distDir "installer_payload"
if (Test-Path -LiteralPath $payloadDir) {
    $resolvedPayload = (Resolve-Path -LiteralPath $payloadDir).Path
    if ($resolvedPayload -ne $payloadDir -or -not $resolvedPayload.StartsWith("$distDir\", [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to delete an unexpected payload directory: $resolvedPayload"
    }
    Remove-Item -LiteralPath $resolvedPayload -Recurse -Force
}
New-Item -ItemType Directory -Path $payloadDir | Out-Null
$payloadExamplesDir = Join-Path $payloadDir "examples"
New-Item -ItemType Directory -Path $payloadExamplesDir | Out-Null

Copy-Item -LiteralPath $appExe -Destination (Join-Path $payloadDir "AutoSupportGenerator.exe")
Copy-Item -LiteralPath $agentExe -Destination (Join-Path $payloadDir "AutoSupportGeneratorAgent.exe")
Copy-Item -LiteralPath $uninstallExe -Destination (Join-Path $payloadDir "AutoSupportGeneratorUninstall.exe")
Copy-Item -LiteralPath (Join-Path $root "LICENSE") -Destination (Join-Path $payloadDir "LICENSE")
Copy-Item -LiteralPath (Join-Path $root "README.md") -Destination (Join-Path $payloadDir "README.md")
Copy-Item -LiteralPath (Join-Path $root "README_RU.md") -Destination (Join-Path $payloadDir "README_RU.md")
Copy-Item -LiteralPath (Join-Path $root "README_EN.md") -Destination (Join-Path $payloadDir "README_EN.md")
Copy-Item -LiteralPath (Join-Path $root "INSTALL_RU.md") -Destination (Join-Path $payloadDir "INSTALL_RU.md")
Copy-Item -LiteralPath (Join-Path $root "RELEASE_BETA_1_3.md") -Destination (Join-Path $payloadDir "RELEASE_BETA_1_3.md")
Copy-Item -LiteralPath (Join-Path $root "examples\example_1") -Destination (Join-Path $payloadExamplesDir "example_1") -Recurse
Copy-Item -LiteralPath (Join-Path $root "examples\example_2") -Destination (Join-Path $payloadExamplesDir "example_2") -Recurse
Copy-Item -LiteralPath (Join-Path $root "examples\example_3") -Destination (Join-Path $payloadExamplesDir "example_3") -Recurse
Copy-Item -LiteralPath (Join-Path $root "examples\example_4") -Destination (Join-Path $payloadExamplesDir "example_4") -Recurse
Copy-Item -LiteralPath (Join-Path $root "examples\example_5") -Destination (Join-Path $payloadExamplesDir "example_5") -Recurse
$payloadDocsAssets = Join-Path $payloadDir "docs\assets"
New-Item -ItemType Directory -Force -Path $payloadDocsAssets | Out-Null
Copy-Item -LiteralPath (Join-Path $root "docs\assets\gui_overview.png") -Destination (Join-Path $payloadDocsAssets "gui_overview.png")
Copy-Item -LiteralPath (Join-Path $root "docs\agent_tools.md") -Destination (Join-Path $payloadDir "docs\agent_tools.md")

Write-Host "Building AutoSupportGeneratorSetup.exe..."
& $venvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --log-level=WARN `
    --onefile `
    --windowed `
    --name AutoSupportGeneratorSetup `
    --add-data "$payloadDir;payload" `
    --distpath $distDir `
    --workpath $setupBuildDir `
    --specpath $specDir `
    $installerEntryPoint
if ($LASTEXITCODE -ne 0) {
    throw "AutoSupportGeneratorSetup.exe build failed with exit code $LASTEXITCODE."
}

if (-not (Test-Path -LiteralPath $setupExe)) {
    throw "PyInstaller did not create $setupExe"
}

$trackedInstallerDir = Join-Path $root "installer"
$trackedInstallerExe = Join-Path $trackedInstallerDir "AutoSupportGeneratorSetup.exe"
$setupHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $setupExe).Hash.ToLowerInvariant()
$distHashFile = Join-Path $distDir "AutoSupportGeneratorSetup.exe.sha256"
$trackedHashFile = Join-Path $trackedInstallerDir "AutoSupportGeneratorSetup.exe.sha256"
Set-Content -LiteralPath $distHashFile -Value "$setupHash  AutoSupportGeneratorSetup.exe" -Encoding ascii
if ($UpdateTrackedInstaller) {
    New-Item -ItemType Directory -Force -Path $trackedInstallerDir | Out-Null
    Copy-Item -LiteralPath $setupExe -Destination $trackedInstallerExe -Force
    Copy-Item -LiteralPath $distHashFile -Destination $trackedHashFile -Force
}

Write-Host ""
Write-Host "Build finished:"
Write-Host "  $appExe"
Write-Host "  $agentExe"
Write-Host "  $uninstallExe"
Write-Host "  $setupExe"
Write-Host "  $distHashFile"
