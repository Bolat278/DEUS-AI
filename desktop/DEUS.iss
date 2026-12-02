[Setup]
AppId=DEUS AI
AppName=DEUS AI
AppVersion=2.0.8
AppPublisher=DEUS Intelligent Monitoring
DefaultDirName={localappdata}\Programs\DEUS AI
DefaultGroupName=DEUS AI
PrivilegesRequired=lowest
OutputDir=..
OutputBaseFilename=DEUS_AI_Setup_v2.0.8
SetupIconFile=app\deus_icon.ico
UninstallDisplayIcon={app}\deus_icon.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
InfoBeforeFile=README.txt

[Files]
Source: "app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "__pycache__,*.pyc,*.log,config.py"
Source: "app\backend\config.py"; DestDir: "{app}\backend"; Flags: onlyifdoesntexist

[Icons]
Name: "{group}\DEUS AI"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\DEUS_Launcher.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\deus_icon.ico"
Name: "{autodesktop}\DEUS AI"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\DEUS_Launcher.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\deus_icon.ico"
Name: "{group}\DEUS QR and Telegram"; Filename: "http://127.0.0.1:8000/alerts.html"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: """{app}\DEUS_Launcher.vbs"""; Description: "Launch DEUS AI"; Flags: postinstall nowait skipifsilent unchecked
