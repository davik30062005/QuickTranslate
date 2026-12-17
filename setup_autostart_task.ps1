# Tao tac vu Task Scheduler "QuickTranslate": khi dang nhap + moi 5 phut chay watchdog.vbs
# (an, khong cua so). watchdog.vbs chi mo QuickTranslate.exe neu no dang khong chay.
$dir = Join-Path $PSScriptRoot 'QuickTranslate'   # thu muc chua QuickTranslate.exe + watchdog.vbs
$vbs = Join-Path $dir 'watchdog.vbs'
$user = "$env:USERDOMAIN\$env:USERNAME"

$action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $vbs + '"') -WorkingDirectory $dir
$logon = New-ScheduledTaskTrigger -AtLogOn -User $user
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 5)
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 1) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName 'QuickTranslate' -Action $action -Trigger @($logon, $repeat) `
    -Settings $settings -Principal $principal `
    -Description 'Mo QuickTranslate khi dang nhap va tu mo lai (kiem tra moi 5 phut) neu no bi tat' -Force |
    Select-Object TaskName, State | Format-Table

# Thu: app dang tat -> chay task -> app phai len
Start-ScheduledTask -TaskName 'QuickTranslate'
Start-Sleep -Seconds 6
$p = Get-Process QuickTranslate -ErrorAction SilentlyContinue
Write-Host ('Lan 1 (app dang tat): ' + @($p).Count + ' tien trinh')
# Thu: app dang chay -> chay task lan nua -> khong mo them ban
Start-ScheduledTask -TaskName 'QuickTranslate'
Start-Sleep -Seconds 6
$p = Get-Process QuickTranslate -ErrorAction SilentlyContinue
Write-Host ('Lan 2 (app dang chay): ' + @($p).Count + ' tien trinh')
$i = Get-ScheduledTaskInfo QuickTranslate
Write-Host ('LastResult: ' + $i.LastTaskResult + '  NextRun: ' + $i.NextRunTime)
