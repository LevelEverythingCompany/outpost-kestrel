# Makes "Outpost Kestrel" shortcuts on the Desktop and in the Start menu.
# Run "Install Outpost Kestrel.bat". Run it again if you move this folder.
# To uninstall: delete the two shortcuts, then this folder.
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcher = Join-Path $here "Outpost Kestrel.pyw"

$pythonw = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (-not $pythonw) { $pythonw = Get-Command pyw.exe -ErrorAction SilentlyContinue }
if (-not $pythonw) {
    Write-Host "Python isn't installed (or isn't on PATH), so the game can't run yet." -ForegroundColor Red
    exit 1
}

$shell = New-Object -ComObject WScript.Shell
$places = @(
    [Environment]::GetFolderPath("Desktop"),
    [Environment]::GetFolderPath("Programs")
)
foreach ($place in $places) {
    $link = $shell.CreateShortcut((Join-Path $place "Outpost Kestrel.lnk"))
    $link.TargetPath = $pythonw.Source
    $link.Arguments = '"' + $launcher + '"'
    $link.WorkingDirectory = $here
    $link.IconLocation = (Join-Path $here "icon.ico") + ",0"
    $link.Description = "Outpost Kestrel: a stranded space crew with secrets"
    $link.Save()
    Write-Host "Shortcut made in $place"
}
Write-Host ""
Write-Host "Done. Open Outpost Kestrel from your Desktop or the Start menu." -ForegroundColor Green
