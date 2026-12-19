# Компактне дерево репозиторію: папка -> файли (для знімка вікна)
Set-Location (Split-Path $PSScriptRoot)
function Show-Dir($path, $indent) {
    Get-ChildItem $path -Directory | Where-Object { $_.Name -ne "__pycache__" } | ForEach-Object {
        $files = (Get-ChildItem $_.FullName -File | ForEach-Object Name) -join "  "
        ($indent + $_.Name + "\").PadRight(24) + $files
    }
}
"openhab_config\conf\"
Show-Dir "openhab_config\conf" "  "
""
foreach ($d in "mosquitto", "scripts", "tests") {
    ($d + "\").PadRight(24) + ((Get-ChildItem $d -File | ForEach-Object Name) -join "  ")
}
