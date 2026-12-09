; 文索 Windows 安装程序（Inno Setup 6）。由 GitHub Actions 调用：
;   ISCC /DAppVer=1.0.0 installer\wensuo.iss
; 安装界面语言：中文（ChineseSimplified.isl 来自 Inno Setup 官方仓库）。

#ifndef AppVer
  #define AppVer "0.0.0"
#endif

[Setup]
AppId={{B7E4C1D2-3A5F-4E8B-9C6D-1F2A3B4C5D6E}
AppName=文索
AppVerName=文索 {#AppVer}
AppVersion={#AppVer}
AppPublisher=WenSuo
AppPublisherURL=https://github.com/nibaba999/wensuo
AppSupportURL=https://github.com/nibaba999/wensuo/issues
DefaultDirName={autopf}\WenSuo
DefaultGroupName=文索
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\WenSuo.exe
UninstallDisplayName=文索
OutputDir=..\out
OutputBaseFilename=WenSuo-Windows-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
#ifexist AddBackslash(SourcePath) + "ChineseSimplified.isl"
Name: "zh"; MessagesFile: "ChineseSimplified.isl"
#else
Name: "en"; MessagesFile: "compiler:Default.isl"
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\WenSuo\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\使用说明.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\文索"; Filename: "{app}\WenSuo.exe"
Name: "{autodesktop}\文索"; Filename: "{app}\WenSuo.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\WenSuo.exe"; Description: "{cm:LaunchProgram,文索}"; Flags: nowait postinstall skipifsilent
