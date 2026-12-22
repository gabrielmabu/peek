; Instalador do Piqui. Não pede senha de administrador: instala só para a pessoa.
; Uso: iscc instalador\piqui.iss, depois de montar dist\Piqui
#define Versao GetEnv("VERSAO")
[Setup]
AppId={{B7D1C9E2-58A3-4F0B-8E1D-2C7A94F6D035}
AppName=Piqui
AppVersion={#Versao}
AppVerName=Piqui {#Versao}
AppPublisher=Gabriel Burgo
AppPublisherURL=https://github.com/gabrielmabu/piqui
DefaultDirName={localappdata}\Programs\Piqui
PrivilegesRequired=lowest
DisableDirPage=yes
DisableProgramGroupPage=yes
OutputDir=..
OutputBaseFilename=Piqui-instalador
SetupIconFile=piqui.ico
UninstallDisplayIcon={app}\Piqui.exe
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
Source: "..\dist\Piqui\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Piqui"; Filename: "{app}\Piqui.exe"
Name: "{autodesktop}\Piqui"; Filename: "{app}\Piqui.exe"; Tasks: mesa

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Piqui"; ValueData: """{app}\Piqui.exe"""; Tasks: inicio
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Piqui"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\Piqui.exe"; Description: "Abrir o Piqui"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\piqui-terminal.exe"; Parameters: "conector --desligar"; Flags: runhidden; RunOnceId: "claude"

[Code]
procedure Fechar;
var
  Codigo: Integer;
begin
  // O mascote não tem janela comum, então o Windows não consegue pedir que ele feche.
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Piqui.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM piqui-terminal.exe', '', SW_HIDE, ewWaitUntilTerminated, Codigo);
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
      DelTree(ExpandConstant('{userappdata}\piqui'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\piqui'), True, True, True);
    end;
  end;
end;

function InitializeUninstall: Boolean;
begin
  Fechar;
  Result := True;
end;
