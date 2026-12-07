# 发布到 GitHub

这份清单面向维护者：把当前目录推上 GitHub 并发出第一个版本。
功能、安装与用法见 [README.md](README.md)。

## 0. 先确认哪些文件不该进仓库

[`.gitignore`](.gitignore) 已经排除：

| 文件 / 目录 | 为什么 |
|---|---|
| `.venv/` | 虚拟环境写死了本机 Python 路径，换电脑就废；体积 200 MB+，也不该进仓库 |
| `config.yaml` | 你本机的配置 |
| `routes/*.txt`（示例 `swust-track.txt` 除外） | 路线文件可能暴露你常跑的场地 |
| `dist/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/`、`pytest-of-*/` | 构建与缓存产物 |

推送前跑一遍：

```bash
git status --short
```

不应该出现上表里的内容。如果之前已经 `git add` 过，用 `git rm --cached <文件>` 移出索引再提交。

## 1. 替换仓库地址

`README.md`、`pyproject.toml`、`.github/ISSUE_TEMPLATE/config.yml` 里还留着
`USERNAME` 占位符。一个命令改完：

```powershell
powershell -ExecutionPolicy Bypass -File tools\set-repo-url.ps1 -User <你的GitHub用户名>
```

仓库名默认 `ios-run`，如果不一样就加 `-Repo <仓库名>`。
脚本只替换 URL，不会动其他内容；输出会列出改了哪几个文件。

## 2. 建远程仓库并推送

在 GitHub 网页上新建一个**空仓库**（不要勾选 README / .gitignore / License），然后：

```bash
git init -b main
git add .
git commit -m "iOSRealRun Modern 1.0.0"
git remote add origin https://github.com/<用户名>/ios-run.git
git push -u origin main
```

没有装 git 命令行的话，用 GitHub Desktop：`File → Add local repository` 选中本文件夹，
再点 `Publish repository`，效果一样。

## 3. 打 tag

```bash
git tag -a v1.0.0 -m "v1.0.0"
git push --tags
```

## 4. 检查 CI 与模板

- Actions 页面确认 `CI` 工作流跑起来（三平台 × Python 3.10/3.12，加 ruff）
- 第一次推送若 Actions 没触发，去 `Settings → Actions → General` 确认允许运行
- Issue 模板里的「排错手册」链接应指向你的仓库（第 1 步脚本已改）

## 5. 发 Release

- 新建 Release，tag 选 `v1.0.0`
- 正文可以直接贴 [`CHANGELOG.md`](CHANGELOG.md) 里 `[1.0.0]` 一节
- 附件（可选）：上传 `dist/iosrealrun-modern-portable.zip`（用
  `tools/make-portable-zip.ps1` 生成）。对方解压双击 `start.bat` 就能用，
  里面不含 `.venv`、`config.yaml` 和示例之外的路线文件

## 6. 合规检查（MPL-2.0，不能省）

- `LICENSE` 保持 MPL-2.0，`NOTICE` 保留上游归属说明
- 衍生文件（`route_math.py`、`route.py`、`config.py`、`simulator.py`）的文件头保留来源声明
- 仓库描述里注明「衍生自 iOSRealRun-cli-17」，并链接上游仓库

## 7. 发布前最后一遍自检

```bash
# 离线跑一遍，确认源码完整（不会碰设备）
.venv/Scripts/python.exe -m iosrealrun -c config.example.yaml --dry-run --no-prompt
```

- [ ] 打印出路线点数、长度、配速，退出码 0
- [ ] `git status` 干净，没有 `.venv` / `config.yaml` / `dist`
- [ ] GitHub 上 README 的图片、徽章、克隆地址都能打开
