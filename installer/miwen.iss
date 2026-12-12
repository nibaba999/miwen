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
#ifdef Online
; 在线安装版：不带文字识别的大文件，安装时检查、下载（见 components.py）
OutputBaseFilename=MiWen-Windows-Online-Setup
#else
OutputBaseFilename=MiWen-Windows-Setup
#endif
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

[UninstallDelete]
; 安装后下载的组件不在安装记录里，卸载时一起删掉（只有程序文件，没有用户数据）
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\觅文"; Filename: "{app}\MiWen.exe"
Name: "{autodesktop}\觅文"; Filename: "{app}\MiWen.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MiWen.exe"; Description: "{cm:LaunchProgram,觅文}"; Flags: nowait postinstall

#ifdef Online
[Code]
// 复制完文件后，让觅文自己检查、下载文字识别组件；安装程序只显示进度。
// 下载不成功也不影响安装：以后可以在“设置 → 常规”里补下。
var
  CompPage: TOutputProgressWizardPage;
  SkipButton: TNewButton;
  CompSkip: Boolean;
  CompError: String;

procedure SkipClick(Sender: TObject);
begin
  CompSkip := True;
  SkipButton.Enabled := False;
end;

procedure InitializeWizard;
begin
  CompPage := CreateOutputProgressPage('准备文字识别组件', '识别图片和扫描件里的字要用到。电脑上已有的不会重复下载。');
  SkipButton := TNewButton.Create(CompPage);
  SkipButton.Parent := CompPage.Surface;
  SkipButton.Caption := '跳过，以后再下载';
  SkipButton.Width := ScaleX(140);
  SkipButton.Height := ScaleY(25);
  SkipButton.Top := ScaleY(90);
  SkipButton.OnClick := @SkipClick;
end;

function NextPart(var S: String): String;
var
  P: Integer;
begin
  P := Pos('|', S);
  if P = 0 then begin
    Result := S;
    S := '';
  end else begin
    Result := Copy(S, 1, P - 1);
    Delete(S, 1, P);
  end;
end;

procedure InstallComponents;
var
  F, S, Prev, State, Msg: String;
  Raw: AnsiString;
  Code, Pct, Idle: Integer;
begin
  F := ExpandConstant('{tmp}\components.txt');
  CompError := '';
  if not Exec(ExpandConstant('{app}\MiWen.exe'), '--setup-components "' + F + '"', '', SW_HIDE, ewNoWait, Code) then begin
    CompError := '无法启动组件检查';
    Log('components: ' + CompError);
    Exit;
  end;
  CompPage.SetText('正在准备…', '');
  CompPage.SetProgress(0, 100);
  CompPage.Show;
  try
    State := 'run';
    Prev := '';
    Idle := 0;
    while (State <> 'done') and (State <> 'fail') do begin
      Sleep(150);
      if CompSkip then
        SaveStringToFile(F + '.stop', 'stop', False);
      S := '';
      if LoadStringFromFile(F, Raw) then
        S := UTF8Decode(Raw);
      if (S = '') or (S = Prev) then begin
        Idle := Idle + 1;
        if Idle > 600 then begin      // 约 90 秒没有动静：不再等
          SaveStringToFile(F + '.stop', 'stop', False);
          State := 'fail';
          Msg := '组件检查没有响应';
        end;
      end else begin
        Idle := 0;
        Prev := S;
        State := NextPart(S);
        Pct := StrToIntDef(NextPart(S), 0);
        NextPart(S);
        Msg := S;
        CompPage.SetText(Msg, '');
        CompPage.SetProgress(Pct, 100);
      end;
      if Idle > 0 then
        CompPage.SetProgress(CompPage.ProgressBar.Position, 100);   // 让界面保持响应
    end;
  finally
    CompPage.Hide;
  end;
  Log('components: ' + State + ' ' + Msg);
  if State = 'fail' then
    CompError := Msg;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    InstallComponents;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if (CurPageID = wpFinished) and (CompError <> '') then
    WizardForm.FinishedLabel.Caption := '觅文已经装好，可以正常使用，只是文字识别组件还没下载成功，图片和扫描件暂时只能按文件名搜到。'
      + #13#10#13#10 + '以后打开觅文，在“设置 → 常规 → 图片和扫描件的文字识别”里点“现在下载”就能补上。';
end;
#endif
