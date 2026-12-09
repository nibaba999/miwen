---
name: wensuo
description: 用“文索”搜索用户电脑上的本地文件（文件名和文件里的文字，含图片、扫描件 OCR 出的字），并读取文件内容。用户要找本机的文件、问某份材料/合同/通知/表格在哪、或需要引用本机文档内容时使用。
---

# 文索：搜索本机文件

文索已经给用户电脑上的文件建好了索引。通过它的命令行可以**只读**地搜索和读取，不会改动任何文件。

命令：`wensuo`（下面写作 `wensuo`）

## 常用

```
wensuo search 采购合同 --json                 # 名称和内容一起搜
wensuo search "合同 dm:2025 ext:pdf" --json   # 加条件
wensuo search 报销 --scope name --json        # 只搜文件名
wensuo search 付款方式 --scope content --json # 只搜文件里的文字
wensuo read 123 --json                        # 读取编号 123 的文件文字（编号来自 search）
wensuo read 123 --offset 8000 --json          # 内容长时继续往后读
wensuo stats --json                           # 索引概况
wensuo syntax                                 # 完整搜索语法
```

search 结果里有 `id`、`path`、`modified`、`snippet`（命中处前后的文字），AI 整理过的文件还有 `title`、`doc_type`、`people`、`date`。

## 搜索语法（和 Everything 类似）

- 空格 = 并且，`|` = 或者，`!` 或 `-` = 排除，`"…"` = 短语
- `ext:pdf;docx` 扩展名，`path:项目资料` 路径包含，`*.xlsx` 通配符
- `name:` 只搜名称，`content:` 只搜内容
- `kind:文档|PDF|图片|表格|演示|文本|文件夹`
- `dm:today` `dm:thismonth` `dm:2025` `dm:2025-01-01..2025-06-30` 修改日期；`size:>10mb`

## 怎么用好

1. 先用用户话里最有区分度的 1～3 个词搜；搜不到就换同义词、去掉条件，或改成 `--scope name` / `--scope content`。
2. 结果多时加 `ext:`、`dm:`、`path:` 缩小范围。
3. 需要内容时再 `read`；长文档按 `next_offset` 分段读，只读需要的部分。
4. 回答时给出文件名和完整路径，方便用户打开。
5. 如果返回“还没有允许其他程序查询”，请用户打开文索 → 设置 → AI 助手，打开开关后再试。
6. 身份证号、手机号等可能被替换成 `[身份证号]` 这样的标记，这是用户开启了打码保护，不要试图绕过。
