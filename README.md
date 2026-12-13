<div align="center">

<img src="docs/images/banner-zh.png" alt="觅文 MiWen：本地文件智能搜索" width="100%">

**简体中文** · [English](README.en.md)

[![编译](https://img.shields.io/github/actions/workflow/status/nibaba999/miwen/build.yml?branch=main&label=%E7%BC%96%E8%AF%91&logo=githubactions&logoColor=white)](../../actions)
![平台](https://img.shields.io/badge/%E5%B9%B3%E5%8F%B0-Windows%20%7C%20macOS-4d7cff)
![OCR](https://img.shields.io/badge/OCR-100%25%20%E6%9C%AC%E5%9C%B0-00a870)
![许可证](https://img.shields.io/badge/%E8%AE%B8%E5%8F%AF%E8%AF%81-AGPL--3.0-f5a623)
![Python](https://img.shields.io/badge/Python-3.11-3776ab?logo=python&logoColor=white)
![测试](https://img.shields.io/badge/%E8%87%AA%E5%8A%A8%E5%8C%96%E6%B5%8B%E8%AF%95-465%20%E9%A1%B9%E5%85%A8%E7%BB%BF-7b4dff)

<h3>你的文件，你一喊它就到。</h3>

像 Everything 一样快，但它还**认字**：Word、Excel、PPT、PDF 里的字，<br>
连手机拍的照片、扫描件里的字，统统搜得到。全程在你电脑上完成，一个字节都不往外跑。<br>
<sub>（原名“文索”，v1.3.0 起改名“觅文”，老用户直接装新版即可，索引和设置都会保留）</sub>

[⬇️ 下载](#️-下载安装) · [✨ 功能](#-它能干啥) · [🔌 接入 AI 助手](#-让-ai-助手也能用觅文) · [🔒 隐私](#-隐私三不原则) · [📖 使用说明](使用说明.md) · [🙏 致敬 Everything](#-先感谢-everything) · [🤖 Vibe coding](#-一个-vibe-coding-作品) · [🤝 一起开发](#-一起来开发)

</div>

<br>

<img src="docs/images/search.png" alt="搜索“合同”：照片里的施工合同、Excel 台账、Word 租约、扫描版 PDF 一起找出来" width="100%">

<p align="center"><sub>☝️ 搜“合同”：照片里的、表格里的、Word 里的、扫描件里的，眨眼间全部到齐。</sub></p>

---

## 🤔 你是不是也这样

- 📂 “那份文件我**明明存过**……叫啥来着？”
- 📸 拍了张合同、发票、白板，过两周再想找，**相册翻到手抽筋**。
- 🗂 文件名全是 `IMG_2031.jpg`、`新建文档(3).docx`、`最终版_改_再改.pptx`。
- 🔍 系统自带搜索转了半天圈，最后告诉你：**没找到**。

**觅文就是来治这个的。** 你只要记得文件里的随便几个字，剩下的交给它。

## ✨ 它能干啥

| | 功能 | 一句话说清楚 |
|:-:|---|---|
| ⚡ | **秒搜** | 边打字边出结果，几万个文件也在 0.1 秒左右。文件名、文件内容一起搜；输入拼音首字母 `htz` 也能找到“合同章” |
| 🖼 | **认图里的字** | 照片、截图、扫描件、扫描版 PDF，本机 OCR 识别，不联网、不花钱。文件名或所在文件夹已经说明内容的图片自动跳过，省时间 |
| ✨ | **一句话找文件** | “去年签的那份租房合同”，AI 帮你想关键词、挑结果，还会说明理由 |
| 📋 | **AI 提取信息** | 搜到一堆合同？让 AI 读一遍，“甲方、金额、到期日”整理成一张表，直接存 Excel |
| 🧺 | **材料篮** | 东搜一个西搜一个，攒齐了一键复制到新文件夹，附赠 Excel 清单 |
| 🗂 | **AI 整理** | 给 `IMG_2031.jpg` 起个人话标题，顺手认出类型、人名、日期，修正 OCR 错字 |
| 🪶 | **不拖卡电脑** | 建索引默认最多占约 20% 的 CPU（硬上限），你一动键盘鼠标或拔掉电源就自动降到约 8%；OCR 用“组合识别”：系统自带的文字识别先认（Windows / Mac 都支持），没把握的几行再用内置 OCR 补认，CPU 只要原来的约 1/5 |
| 📄 | **PDF 标页码** | 搜到 PDF 里的内容，直接告诉你在第几页 |
| 🧹 | **找重复文件** | 找出内容完全一样的副本，看看能省多少空间；只列出来，不删任何文件 |
| 👀 | **实时监控** | 新建、改名、删除文件，几秒内索引就跟上；关掉窗口也在后台盯着（托盘 / 程序坞） |
| 🔄 | **在线更新** | 有新版本会提醒；设置里点一下就下载、校验、安装，索引和设置都保留 |
| 🪶 | **索引很小** | 文字压缩保存、只存一份：10 万个文件约 300MB，还能一键搬到别的磁盘 |
| 🔌 | **接入 AI 助手** | Claude Code、Codex、WorkBuddy、DeepSeek Harness 等可以通过 MCP / 命令行只读查询，默认关闭 |
| 🔒 | **只读不改** | 从不移动、改名、修改、删除你的任何文件，“输出”永远是复制 |

**认得的格式**：Word（docx / doc / wps / rtf）· Excel（xlsx / xls / et / csv）· PPT · PDF（含扫描版）· OFD· 图片（jpg / png / bmp / tif / webp）· WPS / LibreOffice 开放文档 · 网页 · 字幕和歌词 · Markdown · JSON / XML / YAML · 各种代码文件……其他任何文件都能按名字搜到。

> 💡 扩展名被改错了（比如旧版 doc 改成了 .docx）、文件结构有点小毛病（某些编辑器另存的 pptx），觅文也会想办法把字读出来。

### 👀 点开就能看到它认出了啥

<img src="docs/images/detail.png" alt="详情面板：一张报销单照片，本地 OCR 识别出全部文字，AI 起了标题并认出人员和日期" width="100%">

<p align="center"><sub>一张随手拍的报销单：本地 OCR 认出全文（置信度 97%），AI 起了个人话标题，还认出了人名和日期。</sub></p>

### ✨ 记不清名字？说人话就行

<img src="docs/images/ai-find.png" alt="AI 找：在搜索框里输入“找一下去年签的那份办公室租房合同”，AI 拆出关键词并给每个结果打分、写理由" width="100%">

<p align="center"><sub>AI 先把你的话拆成“租赁 / 租房 / 租约 / 合同……”在本地查一遍，再给候选打分、写理由。</sub></p>

AI 是**可选的**：不配置 AI，全部搜索功能照样能用。想用的话，国内国外的都行：

> DeepSeek · 通义千问 · Kimi · 智谱 · 豆包 · 文心 · 混元 · 硅基流动 · OpenAI · Claude · Gemini · 本机 Ollama（完全离线）· 任何 OpenAI 兼容接口

可以同时配好几个，一个挂了自动换下一个；按天、按月设上限，**钱包不会被悄悄掏空**。

## 🔌 让 AI 助手也能用觅文

Claude Code、Codex、WorkBuddy、DeepSeek Harness……现在的 AI 助手很能干，可它们不知道你电脑里有什么。觅文可以给它们当“眼睛”：

> **你**：帮我找一下和云帆物业签的那份租赁合同，租期到什么时候？<br>
> **AI 助手**：（用觅文搜“租赁合同 云帆”→ 读取合同全文）找到了，在 `我的文件/合同/2025 办公室租赁合同.docx`，租期到 2027 年 2 月……

| 接入方式 | 适合 | 怎么接 |
|---|---|---|
| **MCP** | Claude Code、Codex、WorkBuddy、DeepSeek Harness 等支持 MCP 的助手 | 设置 → AI 助手，复制对应的那一段 |
| **Skill** | 支持 Skills（`SKILL.md`）的助手 | 设置 → AI 助手 →「保存到桌面」，再导入 |
| **命令行** | 任何能执行命令的程序和脚本 | `miwen-cli search 合同 --json` |

- 🔐 **默认关闭**：要在设置里打开“允许其他程序查询”才能用，关掉立刻生效。
- 👁 **只读**：只能搜索和读取索引里的文字，不能修改、移动、删除任何文件。
- 🙈 **自动打码**：返回前隐藏身份证号、手机号、银行卡号等（可关）。
- 📝 **有记录**：哪个助手、什么时候、查了什么，设置页里都看得到。
- ⚠️ 注意：AI 助手读到的内容，会发给它所用的大模型。

## 🏎 跑个分

用 3.3 万个文档（1.3 亿字节文字）在 M2 笔记本上实测：

| 项目 | 成绩 |
|---|---|
| 常见词搜索（含摘要） | **7 ~ 105 毫秒** |
| 索引占用 | **163 MB**（老版本要 868 MB，瘦身 81%） |
| 只有名字的文件（视频、压缩包等） | 每 10 万个约 **35 MB** |
| 图片 OCR | 每张约 1 秒，多张同时识别，进度条告诉你还要多久 |

## 🔒 隐私三不原则

- **不改**：只读，绝不移动、改名、修改、删除原始文件。
- **不传**：建索引、OCR、搜索全在本机，原始文件和图片**永远不会上传**。
- **不乱发**：只有你主动用 AI 时才发送文件里的文字，发之前自动打码身份证号、手机号、银行卡号、邮箱。此外只会每天最多一次到 GitHub 和 Gitee 查看有没有新版本（不带任何个人信息，可在设置里关掉）。

完整说明见 **[隐私说明](PRIVACY.md)**。

## ⬇️ 下载安装

🇨🇳 **国内下载慢？** 到 **[Gitee 发布页](https://gitee.com/general-he/miwen/releases)** 下载，文件和 GitHub 完全一样（100M 以内的安装包都有）。代码也在两边同步：[GitHub](https://github.com/nibaba999/miwen) · [Gitee](https://gitee.com/general-he/miwen)。软件里的在线更新会自动选更快的一边。

点一下就从 GitHub 开始下载，所有版本都在 **[Releases](https://github.com/nibaba999/miwen/releases/latest)**：

| 系统 | 安装包 | 怎么装 |
|---|---|---|
| 🪟 Windows 10 / 11（能上网，安装包小） | **[MiWen-Windows-Online-Setup.exe](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Windows-Online-Setup.exe)** | 双击，一路“下一步”。安装时自动从国内或国外最快的源下载文字识别组件，已有的不重复下载 |
| 🪟 Windows 10 / 11（不能上网，完整版） | **[MiWen-Windows-Setup.exe](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Windows-Setup.exe)** | 双击，一路“下一步”，装好后开始菜单和桌面都有“觅文” |
| 🍎 Mac（M1 / M2 / M3 / M4…） | **[MiWen-Mac-AppleSilicon.dmg](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Mac-AppleSilicon.dmg)** | 双击打开，把“觅文”拖进“应用程序” |
| 🍏 Mac（Intel 芯片） | **[MiWen-Mac-Intel.dmg](https://github.com/nibaba999/miwen/releases/latest/download/MiWen-Mac-Intel.dmg)** | 同上 |

> 🤔 不知道自己的 Mac 是哪种芯片？点左上角  →“关于本机”，“芯片”写着 Apple M 开头的选 Apple 芯片，写着 Intel 的选 Intel。

程序没买代码签名证书（太贵了 😅），第一次打开时系统可能会拦一下：

- **Windows**：安装时如果出现“Windows 已保护你的电脑”，点“更多信息 → 仍要运行”。
- **Mac**：打开“系统设置 → 隐私与安全性”，往下翻，点“仍要打开”。

然后在“索引”页加上想搜的文件夹，泡杯茶回来就好了 ☕。详细玩法见 **[使用说明](使用说明.md)**。

## 🙋 常见问题

<details>
<summary><b>第一次建索引要多久？</b></summary>

文档类很快；慢的是图片和扫描件的 OCR，每张约 1 秒。进度条会告诉你还要多久，中途随时可以停，下次从断点继续。如果某个文件夹全是风景照，把它设成“不做 OCR”，能省下大把时间。
</details>

<details>
<summary><b>我的文件会被上传吗？</b></summary>

不会。OCR 和搜索全部在本机完成。只有你主动用了 AI 功能，才会把**文字**（不是文件，也不是图片）发给你自己选的 AI 服务，而且敏感信息会先打码。
</details>

<details>
<summary><b>几十万、上百万个文件扛得住吗？</b></summary>

扛得住。索引压缩保存，100 万个文件（约三成有文字）大约 3GB，可以在设置里一键搬到空间更大的磁盘。搜索速度主要看命中多少结果，常用词也在 0.1 秒左右。
</details>

<details>
<summary><b>不配 AI 能用吗？</b></summary>

完全可以。搜索、OCR、材料篮、实时监控都不需要 AI。AI 只是锦上添花：一句话找文件、批量起标题。
</details>

<details>
<summary><b>Mac 上的旧版 .doc 能读吗？</b></summary>

能。觅文直接解析 Word 97–2003 格式，不需要装 Word，Windows 和 Mac 都一样。
</details>

## 🙏 先感谢 Everything

**没有 [Everything](https://www.voidtools.com/)，就没有觅文。**

voidtools 的 Everything 让无数人第一次知道：找文件原来可以**快到按下键就出结果**。我从第一天起就是照着它的样子做觅文的，可以说觅文是站在它的肩膀上长出来的：

- ⚡ **边打边搜**：不用按回车，不用等转圈，这个手感就是我跟 Everything 学的。
- 🔣 **搜索语法**：`ext:pdf`、`path:合同`、`dm:thisweek`、`size:>10mb` 这一套过滤写法，我直接沿用了 Everything 用户最熟悉的习惯，老用户上手零成本。
- 📋 **一个框、一张列表**：界面极简，结果说话，也是我向它致敬。

我想做的，是在 Everything 的“快”上再往前走半步：**连文件里的字、照片里的字也一起搜**。

> 说明：Everything 是 voidtools 出品的免费软件，觅文没有使用它的代码，也和 voidtools 没有任何官方关系；以上是我作为它的忠实用户的感谢和致敬。在 Windows 上我强烈推荐两个一起用：找文件名用 Everything，找文件内容用觅文 😉

## 🤖 一个 vibe coding 作品

觅文是我的一次 **vibe coding** 实验：我没有逐行手写代码，而是用大白话把需求讲给 AI 编程助手（[Claude Code](https://claude.com/claude-code)）听，再一轮一轮地试用、挑毛病、提新要求。从需求、界面、代码，到测试、打包、GitHub 自动编译，全部在对话里完成。

**我的几点体会：**

1. 🗣 **会把问题说清楚，就能做出工具。** 我发现真正难的是想清楚“我到底要什么”，而不是语法。
2. ✅ **测试是安全带。** AI 写得快，也会写错；有 465 项测试兜底，我每次大改都敢下手。
3. 📂 **一定要用真文件试。** 测试全绿不代表真好用：一份旧版 .doc 读出一堆乱码，就是我拿自己的真实文件试出来的，后来才有了觅文自己的 Word 97 解析器。
4. 📏 **用数字说话。** “感觉有点大”变成“35MB → 3.2MB”，“感觉有点慢”变成“105 毫秒”，AI 才知道往哪儿优化，我也才知道它到底改好了没有。
5. 🧑‍✈️ **方向盘在人手里。** AI 负责写，我负责判断“这是不是我要的”。

## 🤝 一起来开发

觅文还很年轻，**我非常欢迎各位作者一起来开发**：不管你是老司机，还是也想试试 vibe coding 的新朋友。

- 🐛 **报 Bug / 提想法**：直接开 [Issue](../../issues)，附上系统版本和文件类型就更好了。
- 🔧 **提交代码**：Fork → 改 → 跑 `python tests/run_tests.py` 全绿 → 提 Pull Request。用 AI 写的代码一样欢迎，只要测试过得去 ✅
  提交代码即表示你同意以 AGPL-3.0 授权你的贡献，并同意我在单独的商业授权中一并使用它。
- 💡 **想认领点什么？** 这些方向我特别想做，欢迎认领：
  - 🌍 英文界面（多语言）
  - 🐧 Linux 版
  - ⚡ Windows 上对接 Everything 的 SDK，让文件名索引直接借它的力
  - 📑 更多格式：邮件（.eml / .msg）、电子书（.epub）、压缩包里的文件
  - 🔌 给 Claude Code、Codex、DeepSeek Harness 等做一键安装的插件包
  - 🔏 代码签名和正式发布流程

### 🛠 开发环境

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python app.py                  # 运行桌面版
python devserver.py            # 或在浏览器里打开界面：http://127.0.0.1:8765/
python tests/run_tests.py      # 465 项全功能自动化测试（用本地假 AI 服务器，不碰真实服务）
```

每次推送到 `main`，GitHub Actions 会在 Windows、Apple 芯片 Mac、Intel 芯片 Mac 上跑完测试并编译安装包；推送 `v*` 标签时自动发布到 Releases。

<details>
<summary>📁 代码地图</summary>

| 文件 | 干啥的 |
|---|---|
| `app.py` | 桌面窗口入口 |
| `winui.py` / `guard.py` | 窗口与全局快捷键 / 卡死记录与恢复 |
| `backend.py` | 界面调用的所有后台接口 |
| `agent.py` / `cli.py` | 给 AI 助手用的只读命令行和 MCP 服务 |
| `skills/miwen/` | 通用 Skill（SKILL.md） |
| `indexer.py` | 扫描文件夹、并行读取 / OCR、增量更新 |
| `extractors.py` | 各种格式取文字、本地 OCR（组合识别）、按名称跳过 OCR、Word 97 解析 |
| `readproc.py` | 在单独的子进程里读取文件：卡死、崩溃只跳过那一个文件，不影响界面 |
| `sysocr.py` | 调用系统自带的文字识别（Windows.Media.Ocr / Mac Vision） |
| `pinyin.py` / `pinyin_table.txt` | 拼音搜索 |
| `dupes.py` | 查找重复文件（只读） |
| `diag.py` | 问题日志和“导出问题报告” |
| `db.py` | 索引数据库：压缩存储、全文检索、摘要 |
| `query.py` | 搜索语法（`ext:` `path:` `dm:` `size:` …） |
| `ai.py` / `providers.py` / `quota.py` | AI 模型、自动备用、用量限额 |
| `watcher.py` | 实时监控文件变化 |
| `webui/` | 界面（HTML / CSS / JS） |
| `tests/` | 自动化测试 |

</details>

## 💜 也感谢这些开源项目

觅文能跑起来，全靠下面这些开源项目和服务，我真心感谢每一个。它们都值得一颗 ⭐：

| 项目 | 在觅文里干啥 |
|---|---|
| [SQLite](https://sqlite.org/) · FTS5 | 索引数据库和全文检索，觅文的心脏 |
| [RapidOCR](https://github.com/RapidAI/RapidOCR) | 本地 OCR，照片和扫描件里的字全靠它（模型来自 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)） |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | 在本机 CPU 上跑 OCR 模型 |
| [PyMuPDF](https://github.com/pymupdf/PyMuPDF)（[MuPDF](https://mupdf.com/)） | 读 PDF 文字、把扫描页转成图片 |
| [python-docx](https://github.com/python-openxml/python-docx) · [python-pptx](https://github.com/scanny/python-pptx) | 读 Word、PPT |
| [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) · [xlrd](https://github.com/python-excel/xlrd) | 读新旧两种 Excel，也用来导出清单 |
| [olefile](https://github.com/decalage2/olefile) | 打开旧版 .doc 的“盒子”，让 Word 97 解析器有活可干 |
| [watchdog](https://github.com/gorakhargosh/watchdog) | 实时监控文件变化 |
| [pywebview](https://github.com/r0x0r/pywebview) | 把网页界面装进原生桌面窗口 |
| [pywin32](https://github.com/mhammond/pywin32) | 在 Windows 上调用本机 Office 读特殊文件 |
| [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) | 连接 Claude 模型 |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | 打包成双击就能用的程序 |
| [Python](https://www.python.org/) | 一切的地基 |
| [GitHub Actions](https://github.com/features/actions) · [Shields.io](https://shields.io/) | GitHub Actions：每次推送自动跑测试、编译三个平台的安装包；Shields.io：生成 README 顶部的徽章 |
| [pypinyin](https://github.com/mozillazg/python-pinyin) | 拼音搜索用的汉字拼音表由它的数据生成 |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) | 在 Mac 上调用系统自带的文字识别（Vision） |
| [PyWinRT](https://github.com/pywinrt/pywinrt) | 在 Windows 上调用系统自带的文字识别（Windows.Media.Ocr） |
| [Claude Code](https://claude.com/claude-code) | 陪我 vibe coding 的 AI 编程搭档 |

我也感谢 DeepSeek、通义千问、Kimi、智谱、Ollama 等模型服务，让“一句话找文件”有了可选的大脑。

## 📜 许可证

Copyright © 2026 nibaba999 和觅文贡献者，采用 [GNU AGPL-3.0](LICENSE) 开源。

- ✅ 个人、公司都可以**免费使用**，也可以商用。
- ✅ 可以随便研究、修改。
- 📢 但如果你把修改后的版本**发给别人**，或者**做成网络服务给别人用**，就必须用同样的 AGPL-3.0 许可证**公开全部源码**。

一句话：欢迎大家用，也欢迎大家改，但改好了请分享回来，别拿去闭源 🤝

如果你想在闭源的商业产品里使用觅文，请[开个 Issue](../../issues) 和我商量单独授权。

> 觅文用到的 [PyMuPDF](https://github.com/pymupdf/PyMuPDF) 本身也是 AGPL-3.0 许可证。

<div align="center"><sub>截图里的文件、人名、公司全是虚构的演示数据，请勿对号入座 🙈</sub><br><br>

**觉得好用？点个 ⭐；想和我一起做？[开个 Issue](../../issues) 打声招呼 👋**

</div>
