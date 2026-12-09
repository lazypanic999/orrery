' Orrery'yi pencere acmadan arka planda baslatir.
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = dir
srv = """" & dir & "\server.py"" --no-browser"
home = sh.ExpandEnvironmentStrings("%USERPROFILE%")
cmds = Array("pyw -3 " & srv, "pythonw " & srv, """" & home & "\anaconda3\pythonw.exe"" " & srv)
On Error Resume Next
For Each c In cmds
  Err.Clear
  sh.Run c, 0, False
  If Err.Number = 0 Then WScript.Quit
Next
MsgBox "Orrery baslatilamadi: Python bulunamadi.", 48, "Orrery"
