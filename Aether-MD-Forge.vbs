' Silent launcher for Aether MD Forge (prefers native EXE, falls back to PowerShell launcher).
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
exePath = here & "\AetherMDForge.exe"
If fso.FileExists(exePath) Then
    sh.Run """" & exePath & """", 1, False
Else
    sh.Run "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & here & "\Launch-AetherMDForge.ps1""", 0, False
End If
