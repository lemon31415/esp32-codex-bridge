' 隐藏窗口启动桥接服务（桌面快捷方式用）
Dim sh, fso, here
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Run Chr(34) & here & "\启动桥接服务.bat" & Chr(34), 0, False
