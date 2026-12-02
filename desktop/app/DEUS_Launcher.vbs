Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' Get the directory of this script
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

' Find pythonw.exe or python.exe
pythonExe = ""
If fso.FileExists(scriptDir & "\.venv\Scripts\pythonw.exe") Then
    pythonExe = scriptDir & "\.venv\Scripts\pythonw.exe"
ElseIf fso.FileExists(scriptDir & "\.venv\Scripts\python.exe") Then
    pythonExe = scriptDir & "\.venv\Scripts\python.exe"
Else
    ' Try system python
    pythonExe = "pythonw.exe"
End If

' Launch the Python script with intro
command = chr(34) & pythonExe & chr(34) & " " & chr(34) & scriptDir & "\launch_with_intro.py" & chr(34)
WshShell.Run command, 0, False

Set WshShell = Nothing
Set fso = Nothing