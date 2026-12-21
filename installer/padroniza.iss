; Instalador do PADRONIZA (Inno Setup 6)
; Compile após gerar dist\PADRONIZA com scripts\build_windows.py:
;   iscc /DAppVersion=0.10.1 installer\padroniza.iss
; Instala por usuário (não exige administrador). Os dados ficam em
; %LOCALAPPDATA%\PADRONIZA e NÃO são apagados na desinstalação.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6B8E3C52-3F4B-4D8E-9C55-0C5E7A2B9D11}
AppName=PADRONIZA
AppVersion={#AppVersion}
AppVerName=PADRONIZA {#AppVersion}
AppPublisher=Equipe PADRONIZA
DefaultDirName={autopf}\PADRONIZA
DefaultGroupName=PADRONIZA
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist\installer
OutputBaseFilename=PADRONIZA-{#AppVersion}-instalador
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName=PADRONIZA {#AppVersion}
UninstallDisplayIcon={app}\PADRONIZA.exe
SetupIconFile=..\src\padroniza\ui\assets\padroniza.ico
VersionInfoVersion={#AppVersion}
VersionInfoProductName=PADRONIZA

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "Criar atalho na área de trabalho"; GroupDescription: "Atalhos:"

[Files]
Source: "..\dist\PADRONIZA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PADRONIZA"; Filename: "{app}\PADRONIZA.exe"; IconFilename: "{app}\PADRONIZA.exe"; AppUserModelID: "PADRONIZA.Desktop"
Name: "{group}\Desinstalar PADRONIZA"; Filename: "{uninstallexe}"
Name: "{autodesktop}\PADRONIZA"; Filename: "{app}\PADRONIZA.exe"; IconFilename: "{app}\PADRONIZA.exe"; AppUserModelID: "PADRONIZA.Desktop"; Tasks: desktopicon

[Run]
Filename: "{app}\PADRONIZA.exe"; Description: "Abrir o PADRONIZA"; Flags: nowait postinstall skipifsilent
