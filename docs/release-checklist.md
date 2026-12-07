# 发布前检查清单

这份清单是给自己用的：**先按第 1 节测通，再按第 2 节发布到 GitHub。**

---

## 1. 手动验收（必须在真机上做）

### 1.0 准备

- [ ] 只有**一台** iPhone/iPad 连着，已解锁
- [ ] 手机上点过「信任此电脑」
- [ ] 开发者模式已开启（设置 → 隐私与安全性 → 开发者模式，开启后需重启）
- [ ] iTunes / Apple 设备服务在运行
- [ ] 仓库根目录存在 `.venv`（没有的话 `start.bat` 会自动建，首次约 3~5 分钟）

### 1.1 离线自检（不碰设备）

```bash
.venv/Scripts/python.exe -m iosrealrun -c config.example.yaml --dry-run
```

预期输出：

```text
点数       : 44
一圈长度   : 418.9 m
配速       : 5'03"/km
--dry-run：不连接设备，退出
```

- [ ] 三项数字对得上，退出码 0

### 1.2 链路自检（真写一次坐标）

```bash
.venv/Scripts/python.exe -m iosrealrun -c config.example.yaml --diagnose
```

预期：

```text
设备已连接 : <RemoteServiceDiscoveryService PRODUCT:iPhone.., VERSION:..>
尝试写入一个测试坐标 (31.540412, 104.701102) 并保持 5 秒 ...
已清除测试坐标，链路正常 ✅
```

- [ ] 打印「链路正常 ✅」
- [ ] 那 5 秒内打开手机「地图」，蓝点跳到绵阳那个田径场
- [ ] 之后定位恢复正常

### 1.3 限时跑圈

```bash
.venv/Scripts/python.exe -m iosrealrun --duration 300
```

- [ ] 每 5 秒出现一行 `模拟中 .. 本圈 ..% 已发送 .. 点 当前位置 ..`
- [ ] 「本圈」百分比在持续增长
- [ ] 300 秒（约 2.4 圈）后自动结束并打印 `已恢复真实定位 ✅`
- [ ] 结束时手机上蓝点回到真实位置

### 1.4 Ctrl+C 收尾（**最重要**，用户最常踩的坑）

```bash
.venv/Scripts/python.exe -m iosrealrun
```

跑到 30 秒左右**按一次 `Ctrl+C`**：

```text
收到 Ctrl+C，正在收尾（再按一次强制退出）...
已收到停止信号，结束模拟
已恢复真实定位 ✅
```

- [ ] 按一次就干净退出，且恢复了真实定位
- [ ] 再按两次（强制退出）时提示会明确说"定位可能未恢复，重启手机即可"

### 1.5 安装体验（模拟新用户）

把仓库复制到另一个目录（**不复制 `.venv`、`config.yaml`**），双击 `start.bat`：

- [ ] 自动找到本机 Python（3.10+），打印 `base Python: ...`
- [ ] 自动创建 `.venv`
- [ ] 自动安装依赖
- [ ] 自动生成 `config.yaml`
- [ ] 正常进入程序

再测一次“外来 `.venv` 自愈”（这是真实用户最常见的故障：整个文件夹从旧电脑拷过来）：

- [ ] 把 `.venv\pyvenv.cfg` 里的 `home` / `executable` 改成不存在的路径
- [ ] 再双击 `start.bat`，应提示 `The existing .venv cannot be used on this computer`
      并自动删除重建，**不需要手动删 `.venv`**
- [ ] 重建后能正常装依赖并启动

打绿色包并检查内容：

```powershell
powershell -ExecutionPolicy Bypass -File tools\make-portable-zip.ps1
```

- [ ] `dist\iosrealrun-modern-portable.zip` 里没有 `.venv`、`config.yaml`、缓存
- [ ] 解压到另一台电脑（或另一个目录）双击 `start.bat` 能跑起来
- [ ] 只准备环境：`start.bat --setup-only` 退出码 0

> 验证过：`.bat` 里若出现中文，`cmd.exe` 会解析错位（配合 `chcp 65001` 更严重），
> 所以 `start.bat` 保持**纯 ASCII**，中文提示交给 Python 打印。

### 1.5b 启动时选择路线

`routes/` 里有两条以上路线（示例 + 你自己画的）时：

```bash
.venv/Scripts/python.exe -m iosrealrun --dry-run
```

- [ ] 先列出菜单，显示每条路线的点数与长度，并标出 `← 默认`
- [ ] 输入序号能选中对应路线，输入名字（或唯一前缀）也行
- [ ] 直接回车 → 用 `config.yaml` 里那条
- [ ] 输入 `q` → 打印「已取消。」并退出（不报错）
- [ ] 输入不存在的名字 → 提示重新输入，不会崩
- [ ] `--route xxx` 或 `--no-prompt` 时不弹菜单

### 1.6 路线编辑器

- [ ] 浏览器打开 `route_editor/index.html`，地图能加载（高德瓦片）
- [ ] 单击能加点、能拖、能删
- [ ] 「生成坐标」→「存为 .txt」，把文件放进仓库根目录，`--route` 指过去能跑
- [ ] `cd route_editor && node test-coords.js` → 10 通过 0 失败

---

## 2. 自动化检查

```bash
.venv/Scripts/python.exe -m pytest -q                    # 期望 68 passed
.venv/Scripts/python.exe -m ruff check .                 # 期望 All checks passed!
.venv/Scripts/python.exe -m ruff format --check .        # 期望 already formatted
cd route_editor && node test-coords.js && cd ..          # 期望 10 通过 0 失败
```

- [ ] 全部通过
- [ ] `git status` 干净（`config.yaml`、`.venv`、`myroute.txt` 都应被忽略）

---

## 3. 发布前替换占位符

```bash
grep -rn "USERNAME" --include="*.md" --include="*.toml" --include="*.yml" .
```

需要替换的地方：

- [ ] `README.md` —— 克隆地址、徽章（如需）
- [ ] `pyproject.toml` —— `[project.urls]` 三处
- [ ] `.github/ISSUE_TEMPLATE/config.yml` —— 排错手册链接

---

## 4. 合规（**不能省**）

- [ ] `LICENSE` 保持 **MPL-2.0**（上游是 MPL-2.0，衍生作品必须同许可证）
- [ ] `NOTICE` 里写明 "derived from iOSRealRun-cli-17" 与第三方组件
- [ ] 所有衍生文件的文件头保留来源声明（`route_math.py`、`route.py`、`config.py`、`simulator.py`）
- [ ] GitHub 仓库描述里注明衍生自上游
- [ ] **推荐做法**：在 GitHub 上先 **Fork** 上游，再把本仓库的内容推上去，
      这样归属关系最清晰、也最不容易被质疑

---

## 5. 发布

```bash
# 推荐：先在 GitHub 网页上 Fork 上游，或新建一个空仓库，然后：
git remote add origin https://github.com/<你的用户名>/iosrealrun-modern.git
git push -u origin main
```

发布后建议再做三件事：

- [ ] 打 tag：`git tag -a v1.0.0 -m "v1.0.0" && git push --tags`
- [ ] 到 Actions 页面确认 CI 三个平台都绿
- [ ] 把 `docs/ios27-notes.md` 作为 Issue 提给上游（比 PR 更容易被接受，
      对社区也有价值）

---

## 6. 万一明天测试失败

按顺序收集信息，再决定是修还是缓发：

```bash
.venv/Scripts/python.exe -m iosrealrun -c config.example.yaml --dry-run > d1.log 2>&1
.venv/Scripts/python.exe -m iosrealrun -c config.example.yaml --diagnose > d2.log 2>&1
```

对照 [`docs/troubleshooting.md`](troubleshooting.md) 判断属于哪一类：

| 失败环节 | 大概率原因 |
| --- | --- |
| 依赖安装 | 网络 / 镜像；Python 版本 <3.10 |
| 隧道建立 | 设备未信任、多台设备、iTunes 服务未起、安全软件拦截 |
| `dtservicehub` 不存在 | 开发者模式未开启 |
| 写入成功但 App 不动 | App 未重新请求定位，或平台风控 |
| 退出后未恢复 | 连按了两次 Ctrl+C，重启手机即可 |

> **建议**：即使某项没通过，只要核心链路（1.2 + 1.3 + 1.4）通过，也可以先发布，
> 把已知问题写进 `CHANGELOG` 的「已知问题」一节，用 Issue 跟踪。
