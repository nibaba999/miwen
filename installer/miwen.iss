; 觅文 Windows 安装程序（Inno Setup 6）。由 GitHub Actions 调用：
;   ISCC /DAppVer=1.0.0 installer\miwen.iss
; 安装界面语言：中文（ChineseSimplified.isl 来自 Inno Setup 官方仓库）。

#ifndef AppVer
  #define AppVer "0.0.0"
#endif

[Setup]
AppId={{B7E4C1D2-3A5F-4E8B-9C6D-1F2A3B4C5D6E}
AppName=觅文
AppVerName=觅文 {#AppVer}
AppVersion={#AppVer}
AppPublisher=MiWen
AppPublisherURL=https://github.com/nibaba999/miwen
AppSupportURL=https://github.com/nibaba999/miwen/issues
DefaultDirName={autopf}\MiWen
DefaultGroupName=觅文
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\MiWen.exe
UninstallDisplayName=觅文
OutputDir=..\out
OutputBaseFilename=MiWen-Windows-Setup
; 字典 128MB：主程序和命令行小程序里相同的文件只占一份
Compression=lzma2/ultra64
LZMAUseSeparateProcess=yes
LZMADictionarySize=131072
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
WelcomeLabel1=欢迎安装觅文
WelcomeLabel2=觅文是一个本地文件搜索工具：边打字边出结果，Word、Excel、PPT、PDF 里的字，连照片和扫描件里的字都能搜到。%n%n全部在你的电脑上完成，不上传任何文件，也从不修改你的文件。%n%n点“下一步”开始安装 [name/ver]。
FinishedHeadingLabel=觅文装好啦
FinishedLabel=打开觅文，在“索引文件夹”里加上想搜的文件夹，泡杯茶回来就能用了。%n%n可以从开始菜单或桌面图标打开觅文。

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; 旧名字“文索”留下的程序文件和快捷方式（数据文件夹 data 不动，升级后索引、设置照常可用）
Type: files; Name: "{app}\WenSuo.exe"
Type: files; Name: "{app}\wensuo-cli.exe"
Type: files; Name: "{autoprograms}\文索.lnk"
Type: files; Name: "{autodesktop}\文索.lnk"

[Files]
Source: "..\dist\MiWen\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\使用说明.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\觅文"; Filename: "{app}\MiWen.exe"
Name: "{autodesktop}\觅文"; Filename: "{app}\MiWen.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MiWen.exe"; Description: "{cm:LaunchProgram,觅文}"; Flags: nowait postinstall
