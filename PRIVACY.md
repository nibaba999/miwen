# 隐私说明 / Privacy Policy

**简体中文** · [English](#english)

觅文（MiWen）是在你电脑上运行的文件搜索工具。它没有服务器，不收集使用数据，不做统计分析，也没有账号。

## 默认完全在本机
- 建索引、读文件里的文字、图片和扫描件的文字识别（OCR）、搜索，全部在你的电脑上完成。
- 索引数据只保存在你的电脑上（位置见“使用说明”）。
- 原始文件只读不改，也永远不会被上传。

## 只有这三种情况会联网

### 1. AI 功能（默认关闭，需要你自己开启）
只有你在“设置 → AI 模型”里填写了某家模型服务的地址和 Key，并且主动使用 AI 功能（AI 找、AI 整理、AI 提取信息）时，觅文才会把相关文件的**文字**发给**你指定的那家服务**。
- 只发送文字，不发送文件本身或图片。
- 发送前会自动隐藏身份证号、手机号、银行卡号、邮箱和座机号。
- 姓名不会被隐藏，因为要靠姓名判断是谁的文件。
- 这些文字如何处理，受你所选服务商的隐私政策约束。

### 2. 检查新版本（可以关闭）
觅文每天最多各访问一次 GitHub（`api.github.com`）和 Gitee（`gitee.com`），读取觅文最新发布的版本号。你点“下载并安装”时，再从两者中更快的一边下载安装包。
- 这个请求不包含任何文件、搜索内容或个人信息。和访问任何网站一样，GitHub 和 Gitee 会看到你的网络地址（IP）。
- 关闭方法：设置 → 常规 → 关掉“自动检查新版本”。关掉后，只有你手动点“检查更新”时才会联网。
- Gitee 的条款和隐私说明：https://gitee.com/terms
- GitHub 的隐私政策：https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement

### 3. 下载文字识别组件（只有 Windows 在线安装版）
在线安装版的安装包不带文字识别的大文件，安装时（或你在设置里点“现在下载”时）从公开的软件源下载：清华大学镜像（`pypi.tuna.tsinghua.edu.cn`）、阿里云镜像（`mirrors.aliyun.com`）、Python 官方源（`files.pythonhosted.org`）。为了挑最快的，会先向这三处各下载一小段。
- 请求里不包含任何文件、搜索内容或个人信息；这些网站会看到你的网络地址（IP）。
- 下载的文件都核对 SHA-256 校验值，对不上不会使用。
- 不想联网：用完整版安装包，或者安装时点“跳过”。

## 问题日志
觅文在本机的数据文件夹里（`logs` 文件夹）记录程序自己的情况：启动、出错、每次建索引的统计。日志里可能有出错文件的路径，但没有文件内容和搜索内容，也**不会自动发送**给任何人。
“设置 → 常规 → 导出问题报告”会把日志、电脑基本情况（系统版本、CPU 核心数）和设置打包成一个 zip 放到桌面；设置里的 API Key 等密钥会先替换成 `***`。发不发、发给谁，由你决定。

## AI 助手接入（默认关闭）
打开“设置 → AI 助手”后，你电脑上的 AI 助手程序（例如 Claude Code）可以只读地查询觅文的索引。查询在本机进行，返回前同样会隐藏敏感号码，每次查询都有记录。AI 助手读到的内容会发给它自己所用的大模型，这一部分由该 AI 助手的隐私政策约束。

## 卸载
- Windows：在“设置 → 应用”里卸载觅文。
- Mac：把“应用程序”里的觅文移到废纸篓。
- 卸载不会删除索引数据。如果要一并删除，删掉数据文件夹即可（位置见“使用说明”）。

---

<a id="english"></a>
## English

MiWen is a file search tool that runs on your own computer. It has no server, collects no usage data, has no analytics and no accounts.

**Local by default.** Indexing, text extraction, OCR of images and scanned pages, and searching all happen on your computer. The index stays on your computer. Your original files are only read, never modified, and never uploaded.

**MiWen connects to the network in only three cases:**

1. **AI features (off by default).** Only after you add an AI provider in Settings → AI models, and only when you actively use an AI feature, MiWen sends the **text** of the relevant files to **the provider you chose**. It sends text only, never files or images. ID card numbers, phone numbers, bank card numbers, email addresses and landline numbers are masked before sending; names are not. The provider's own privacy policy applies to that text.
2. **Update check (can be turned off).** At most once a day, MiWen asks GitHub (`api.github.com`) and Gitee (`gitee.com`) for the latest release version, and downloads the installer from whichever is faster only when you click "Download and install". No files, search terms or personal information are sent; as with any website, GitHub and Gitee see your IP address. Turn it off in Settings → General → "Check for new versions automatically"; MiWen then connects only when you click "Check for updates". [GitHub's privacy statement](https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement).
3. **OCR components (Windows online installer only).** The online installer downloads the OCR files during setup (or when you click "Download now" in Settings) from public package mirrors: Tsinghua University (`pypi.tuna.tsinghua.edu.cn`), Alibaba Cloud (`mirrors.aliyun.com`) or Python's official host (`files.pythonhosted.org`). It first fetches a small piece from each to pick the fastest. No files, search terms or personal information are sent; these sites see your IP address. Every file is checked against a SHA-256 hash. To avoid this, use the full installer or click "Skip" during setup.

**Problem log.** MiWen keeps a local log in the `logs` folder of its data folder: start-up, errors and a summary of each indexing run. It may contain paths of files that failed to read, but no file contents or searches, and it is never sent anywhere automatically. “Settings → General → Export problem report” zips the log, basic system info and your settings (with API keys replaced by `***`) onto your desktop; whether and to whom you send it is up to you.

**AI assistant integration (off by default).** When enabled, AI assistant programs on your computer (such as Claude Code) can run read-only queries against the local index. Sensitive numbers are masked and every query is logged. What the assistant reads is sent to the model it uses, under that assistant's own privacy policy.

**Uninstall.** Windows: Settings → Apps → MiWen. Mac: move MiWen from Applications to the Trash. The index data is kept; delete the data folder to remove it too.
