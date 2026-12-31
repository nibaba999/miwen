"""把这次发布同步到 Gitee（国内下载快）：推送代码和标签、建发行版、上传 Windows 安装包。
由 .github/workflows/build.yml 在 GitHub 发布成功后自动运行。

python tools/gitee_sync.py code              # 同步 main 分支和所有版本标签
python tools/gitee_sync.py release 文件…     # 建发行版、上传安装包（先同步代码）
python tools/gitee_sync.py sums 文件…        # 生成 SHA256SUMS.txt（不连网）

环境变量：GITEE_TOKEN（Gitee 私人令牌，放在 GitHub 仓库的 Secrets 里）、GITEE_REPO（例如 用户名/miwen）、
TAG（版本标签）。没有配置令牌时什么也不做。只用到标准库，不打印令牌。

Gitee 免费仓库的限制：单个附件不超过 100M，一个仓库的附件总共不超过 1G。
所以只传小于 100M 的安装包，并且只保留最近 KEEP 个版本的安装包（更早的去 GitHub 下载）。
"""
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API = os.environ.get("GITEE_API", "https://gitee.com/api/v5")
LIMIT = 100 * 1024 * 1024
KEEP = 3
TRIES = 3
WAIT = float(os.environ.get("GITEE_WAIT", "15"))


def call(method, path, token, data=None, file=None, timeout=60):
    url = "%s%s" % (API, path)
    headers = {"Authorization": "Bearer " + token, "User-Agent": "MiWen-Release"}
    body = None
    if file:
        b = uuid.uuid4().hex
        name = os.path.basename(file)
        with open(file, "rb") as f:
            body = (('--%s\r\nContent-Disposition: form-data; name="file"; filename="%s"\r\n'
                     'Content-Type: application/octet-stream\r\n\r\n') % (b, name)).encode() + f.read() \
                + ("\r\n--%s--\r\n" % b).encode()
        headers["Content-Type"] = "multipart/form-data; boundary=" + b
    elif data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else None
    except urllib.error.HTTPError as e:
        if e.code == 404 and method == "GET":
            return None
        raise SystemExit("Gitee 返回错误 %d（%s %s）：%s" % (e.code, method, path, e.read().decode("utf-8", "ignore")[:300]))


def push_code(repo, token):
    """令牌通过环境变量交给 git，不写进网址，也就不会出现在日志里。"""
    env = dict(os.environ, GITEE_TOKEN=token, GITEE_USER=repo.split("/")[0], GIT_TERMINAL_PROMPT="0")
    helper = '!f() { echo "username=$GITEE_USER"; echo "password=$GITEE_TOKEN"; }; f'
    url = "https://gitee.com/%s.git" % repo
    # postBuffer：整包上传，不用分块传输（数据多时 Gitee 会一直没反应）；低于 1 KB/s 满 60 秒就断开重试
    cmd = ["git", "-c", "credential.helper=", "-c", "credential.helper=" + helper, "-c", "http.postBuffer=524288000",
           "-c", "http.version=HTTP/1.1", "-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60", "push", "--progress", url]
    # 先推代码、再推标签：第一次数据多，分两步更容易看出问题；标签加 + 允许重推同号标签
    for refs in (["HEAD:refs/heads/main"], ["+refs/tags/*:refs/tags/*"]):
        for n in range(1, 4):
            try:
                if subprocess.run(cmd + refs, env=env, timeout=900).returncode == 0:
                    break
            except subprocess.TimeoutExpired:
                print("推送超时", flush=True)
            print("第 %d 次推送没成功：%s" % (n, refs[0]), flush=True)
            time.sleep(10 * n)
        else:
            raise SystemExit("代码没能推送到 Gitee")


def names(base, rid, token):
    return {a.get("name") for a in call("GET", "%s/%s/attach_files?per_page=100" % (base, rid), token) or []}


def release(repo, token, tag, notes, files):
    base = "/repos/%s/releases" % repo
    rel = call("GET", "%s/tags/%s" % (base, urllib.parse.quote(tag)), token)
    data = {"tag_name": tag, "name": "觅文 " + tag, "body": notes, "target_commitish": "main", "prerelease": False}
    if rel and rel.get("id"):
        call("PATCH", "%s/%s" % (base, rel["id"]), token, data)
    else:
        rel = call("POST", base, token, data)
    have = names(base, rel["id"], token)
    failed = []
    for f in files:
        name, size = os.path.basename(f), os.path.getsize(f)
        if name in have:
            print("已经有了：", name)
        elif size > LIMIT:
            print("超过 Gitee 的 100M 限制，不上传：%s（%.0f MB）" % (name, size / 1e6))
        else:
            print("上传：%s（%.0f MB）" % (name, size / 1e6), flush=True)
            for n in range(1, TRIES + 1):                 # 跨境线路偶尔会断，重试几次
                try:
                    call("POST", "%s/%s/attach_files" % (base, rel["id"]), token, file=f, timeout=1800)
                    break
                except (SystemExit, OSError) as e:        # 一个传不上去，不影响其他的
                    print("第 %d 次没传成功：%s：%s" % (n, name, e), flush=True)
                    if n == TRIES:
                        failed.append("%s：%s" % (name, e))
                        break
                    time.sleep(WAIT * n)
                    try:
                        if name in names(base, rel["id"], token):   # 其实传到了，只是没收到回应
                            break
                    except (SystemExit, OSError):
                        pass
    if failed:
        raise SystemExit("有安装包没传上去：\n" + "\n".join(failed))
    return rel["id"]


def tidy(repo, token, keep=KEEP, skip=None):
    """只保留最近几个版本的安装包（发行说明都保留），不超过 1G 的总容量。"""
    base = "/repos/%s/releases" % repo
    rels = call("GET", base + "?per_page=100&direction=desc", token) or []
    rels = [r for r in rels if r.get("tag_name") != skip]
    rels.sort(key=lambda r: r["id"], reverse=True)
    for r in rels[keep:]:
        for a in call("GET", "%s/%s/attach_files?per_page=100" % (base, r["id"]), token) or []:
            print("移除旧版本的安装包：", r.get("tag_name"), a.get("name"))
            call("DELETE", "%s/%s/attach_files/%s" % (base, r["id"], a["id"]), token)


def sums(files):
    """校验文件：标准的 sha256sum 格式，另外用注释行记下大小。软件在连不上 GitHub 时靠它核对安装包。"""
    out = []
    for f in files:
        h = hashlib.sha256()
        with open(f, "rb") as r:
            for b in iter(lambda: r.read(1 << 20), b""):
                h.update(b)
        out.append("# %d %s\n%s  %s\n" % (os.path.getsize(f), os.path.basename(f), h.hexdigest(), os.path.basename(f)))
    return "".join(out)


def main(argv):
    mode, files = argv[0], argv[1:]
    if mode == "sums":
        with open("SHA256SUMS.txt", "w", encoding="utf-8") as f:
            f.write(sums(files))
        return
    token, repo, tag = (os.environ.get(k, "").strip() for k in ("GITEE_TOKEN", "GITEE_REPO", "TAG"))
    if not token or not repo:
        print("::warning::没有配置 GITEE_TOKEN / GITEE_REPO，跳过同步到 Gitee")
        return
    push_code(repo, token)
    print("代码和标签已同步：https://gitee.com/%s" % repo)
    if mode == "release":
        with open("release-notes.md", encoding="utf-8") as f:
            notes = f.read()
        # 校验文件最后传：软件看到它时，安装包都已经在了
        files = sorted(files, key=lambda f: (os.path.basename(f) == "SHA256SUMS.txt", os.path.getsize(f)))
        tidy(repo, token, KEEP - 1, skip=tag)             # 先腾出空间，再上传
        release(repo, token, tag, notes, files)
        print("完成：https://gitee.com/%s/releases/tag/%s" % (repo, tag))


if __name__ == "__main__":
    main(sys.argv[1:])
