' Canh chung QuickTranslate: neu khong chay thi mo lai (chay an, khong hien cua so).
Dim fso, dir, exe, svc, procs, sh
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
exe = dir & "\QuickTranslate.exe"
Set svc = GetObject("winmgmts:\\.\root\cimv2")
Set procs = svc.ExecQuery("SELECT ProcessId FROM Win32_Process WHERE Name='QuickTranslate.exe'")
If procs.Count = 0 And fso.FileExists(exe) Then
    Set sh = CreateObject("WScript.Shell")
    sh.CurrentDirectory = dir
    sh.Run """" & exe & """", 1, False
End If
