# Installiert das Relay für Fehlerberichte (relay.py) als Dienst auf einem Windows-Server mit IIS.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File server\crash-relay\install.ps1 `
#       -WebConfig C:\Users\Administrator\Documents\web\web.config
#
# - kopiert relay.py nach C:\ProgramData\DnDFehlerberichte (nur SYSTEM und Administratoren haben Zugriff)
# - geplante Aufgabe „DnD Fehlerberichte“ (SYSTEM): startet beim Hochfahren und prüft alle 5 Minuten,
#   ob das Relay läuft (läuft es schon, passiert nichts)
# - mit -WebConfig: fügt die IIS-Regel ein, die /dnd-fehlerberichte an 127.0.0.1:<Port> weiterleitet
#   (Sicherung web.config.vor-dnd-fehlerberichte-<Zeit>.bak; ist die Regel schon da, bleibt alles gleich)
#
# Erneut ausführen, um eine neue Version von relay.py einzuspielen. Den GitHub-Token legt man einmalig
# in C:\ProgramData\DnDFehlerberichte\github_token.txt ab (siehe README.md).
param(
    [string]$Python = '',
    [int]$Port = 8796,
    [string]$DataDir = (Join-Path $env:ProgramData 'DnDFehlerberichte'),
    [string]$WebConfig = '',
    [string]$TaskName = 'DnD Fehlerberichte'
)
$ErrorActionPreference = 'Stop'

if (-not $Python) {
    $Python = (Get-Command python.exe -ErrorAction Stop).Source
}
if (-not (Test-Path $Python)) { throw "Python nicht gefunden: $Python" }

# Ordner nur für SYSTEM (S-1-5-18) und Administratoren (S-1-5-32-544): darin liegt der Token
New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
& icacls $DataDir /inheritance:r /grant:r '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Zugriffsrechte für den Datenordner ließen sich nicht setzen.' }

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($task) { Stop-ScheduledTask -TaskName $TaskName }
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*$DataDir\relay.py*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Copy-Item -Force (Join-Path $PSScriptRoot 'relay.py') (Join-Path $DataDir 'relay.py')
# Schlüssel der automatischen Claude-Aufgabe für /dnd-fehlerberichte/skip (übersprungene Issues markieren).
# Einmal erzeugt, danach unverändert; denselben Wert in der Anleitung der Cloud-Aufgabe eintragen.
$secretFile = Join-Path $DataDir 'fixer_secret.txt'
if (-not (Test-Path $secretFile)) {
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    [System.IO.File]::WriteAllText($secretFile, (($bytes | ForEach-Object { $_.ToString('x2') }) -join ''))
}

$action = New-ScheduledTaskAction -Execute $Python -WorkingDirectory $DataDir `
    -Argument "-I `"$DataDir\relay.py`" --port $Port --data `"$DataDir`""
$boot = New-ScheduledTaskTrigger -AtStartup
$watch = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
    -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger @($boot, $watch) -Principal $principal `
    -Settings $settings -Force `
    -Description 'Relay für Fehlerberichte der App DnD Lokal (GitHub-Issues). Siehe server/crash-relay im Repo.' |
    Out-Null
Start-ScheduledTask -TaskName $TaskName

if ($WebConfig) {
    $xml = New-Object System.Xml.XmlDocument
    $xml.PreserveWhitespace = $true
    $xml.Load($WebConfig)
    $rules = $xml.SelectSingleNode('/configuration/system.webServer/rewrite/rules')
    if (-not $rules) { throw "Keine Rewrite-Regeln in $WebConfig" }
    $name = 'DndFehlerberichteProxy'
    if (-not $rules.SelectSingleNode("rule[@name='$name']")) {
        Copy-Item $WebConfig ("$WebConfig.vor-dnd-fehlerberichte-" + (Get-Date -Format 'yyyyMMddHHmm') + '.bak')
        $rule = $xml.CreateElement('rule')
        $rule.SetAttribute('name', $name)
        $rule.SetAttribute('stopProcessing', 'true')
        $match = $xml.CreateElement('match')
        $match.SetAttribute('url', '^dnd-fehlerberichte(/.*)?$')
        $target = $xml.CreateElement('action')
        $target.SetAttribute('type', 'Rewrite')
        $target.SetAttribute('url', "http://127.0.0.1:$Port/dnd-fehlerberichte{R:1}")
        $target.SetAttribute('appendQueryString', 'false')
        $nl = "`r`n"
        [void]$rule.AppendChild($xml.CreateWhitespace($nl + (' ' * 10)))
        [void]$rule.AppendChild($match)
        [void]$rule.AppendChild($xml.CreateWhitespace($nl + (' ' * 10)))
        [void]$rule.AppendChild($target)
        [void]$rule.AppendChild($xml.CreateWhitespace($nl + (' ' * 8)))
        # nach der Weiterleitung auf https://www… (falls vorhanden), aber vor allen anderen Regeln
        $first = $rules.SelectSingleNode('rule[1]')
        if ($first -and $first.SelectSingleNode("action[@type='Redirect']")) {
            [void]$rules.InsertAfter($rule, $first)
        } else {
            [void]$rules.PrependChild($rule)
        }
        [void]$rules.InsertBefore($xml.CreateWhitespace($nl + (' ' * 8)), $rule)
        $settingsXml = New-Object System.Xml.XmlWriterSettings
        $settingsXml.Encoding = New-Object System.Text.UTF8Encoding($false)
        $writer = [System.Xml.XmlWriter]::Create($WebConfig, $settingsXml)
        try { $xml.Save($writer) } finally { $writer.Close() }
        Write-Output "IIS-Regel $name eingefügt."
    } else {
        Write-Output "IIS-Regel $name ist schon vorhanden."
    }
}

Start-Sleep -Seconds 3
try {
    $answer = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/dnd-fehlerberichte" -TimeoutSec 10
    Write-Output ("Relay läuft, Token eingerichtet: " + $answer.ready)
} catch {
    Write-Output "Relay antwortet noch nicht: $($_.Exception.Message) (Log: $DataDir\relay.log)"
}
