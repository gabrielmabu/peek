; Instalador do Peek. Não pede senha de administrador: instala só para a pessoa.
; Uso: iscc instalador\peek.iss, depois de montar dist\Peek
#define Versao GetEnv("VERSAO")
[Setup]
AppId={{6E0A5C0B-4B0E-4B7C-9C55-3F1D2F6B7A21}
AppName=Peek
AppVersion={#Versao}
AppVerName=Peek {#Versao}
AppPublisher=Gabriel Burgo
AppPublisherURL=https://github.com/gabrielmabu/peek
DefaultDirName={localappdata}\Programs\Peek
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..
OutputBaseFilename=Peek-instalador
SetupIconFile=peek.ico
UninstallDisplayIcon={app}\Peek.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "mesa"; Description: "Criar um atalho na área de trabalho"
Name: "inicio"; Description: "Abrir junto com o Windows"; Flags: unchecked

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Peek\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Peek"; Filename: "{app}\Peek.exe"
Name: "{autodesktop}\Peek"; Filename: "{app}\Peek.exe"; Tasks: mesa

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Peek"; ValueData: """{app}\Peek.exe"""; Tasks: inicio
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Peek"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\Peek.exe"; Description: "Abrir o Peek"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\peek-terminal.exe"; Parameters: "conector --desligar"; Flags: runhidden; RunOnceId: "claude"

[Code]
procedure Fechar;
var
  Codigo: Integer;
begin
  // O mascote não tem janela comum, então o Windows não consegue pedir que ele feche.
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Peek.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM peek-terminal.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

function PrepareToInstall(var Reiniciar: Boolean): String;
begin
  Fechar;
  Result := '';
end;

procedure CurUninstallStepChanged(Passo: TUninstallStep);
begin
  if Passo = usPostUninstall then
  begin
    if (not UninstallSilent) and (MsgBox('Apagar também os ajustes, as anotações e a voz baixada?', mbConfirmation, MB_YESNO) = IDYES) then
    begin
      DelTree(ExpandConstant('{userappdata}\peek'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\peek'), True, True, True);
    end;
  end;
end;

function InitializeUninstall: Boolean;
begin
  Fechar;
  Result := True;
end;
