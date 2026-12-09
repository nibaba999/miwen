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
WizardSizePercent=110
SetupIconFile=..\assets\icon.ico
WizardImageFile=wizard-164.bmp,wizard-246.bmp,wizard-328.bmp
WizardSmallImageFile=wizard-small-58.bmp,wizard-small-87.bmp,wizard-small-116.bmp
CloseApplications=yes

[Languages]
#ifexist AddBackslash(SourcePath) + "ChineseSimplified.isl"
Name: "zh"; MessagesFile: "ChineseSimplified.isl"
#else
Name: "en"; MessagesFile: "compiler:Default.isl"
#endif

[Messages]
WelcomeLabel1=欢迎安装文索
WelcomeLabel2=文索是一个本地文件搜索工具：边打字边出结果，Word、Excel、PPT、PDF 里的字，连照片和扫描件里的字都能搜到。%n%n全部在你的电脑上完成，不上传任何文件，也从不修改你的文件。%n%n点“下一步”开始安装 [name/ver]。
FinishedHeadingLabel=文索装好啦
FinishedLabel=打开文索，在“索引文件夹”里加上想搜的文件夹，泡杯茶回来就能用了。%n%n可以从开始菜单或桌面图标打开文索。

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
