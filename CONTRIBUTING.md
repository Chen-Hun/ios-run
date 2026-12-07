# 参与贡献

感谢你愿意改进 iOSRealRun Modern。下面是几条约定，主要是为了**别让真机链路悄悄坏掉**。

## 开发环境

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

提交前请确保：

```bash
pytest -q
ruff check .
ruff format --check .
```

## 代码约定

- **纯计算与设备交互必须分离**：`route_math.py` / `route.py` / `config.py` / `simulator.py`
  不允许在模块顶层 import `pymobiledevice3`，这样测试才能在无设备、无该依赖的环境里跑。
  与设备打交道的代码只能放在 `device.py`，并且用延迟导入。
- **不要把业务逻辑塞进 CLI**：`cli.py` 只负责参数解析与流程编排。
- **新增行为要有测试**：`simulator.py` 支持注入 `set_location` / `sleeper` / `rng`，
  请利用这些注入点在测试里模拟设备，而不是 mock 整个模块。
- **中文注释可以，但公开 API 的 docstring 请写清楚单位**（速度 m/s、距离 m、时间 s）。

## 许可要求

本项目是 [iOSRealRun-cli-17](https://github.com/iOSRealRun/iOSRealRun-cli-17) 的衍生作品，
沿用 **MPL-2.0**：

- 从上游复制或修改的文件**必须**保留文件头的 MPL-2.0 与来源声明；
- 不能把项目整体改为其他许可证；
- 新增文件也建议加 `# SPDX-License-Identifier: MPL-2.0`。

## 关于真机相关的改动

`device.py` 里的代码无法在 CI 里验证。改它的时候请在 PR 描述里写清楚：

- 在哪个 iOS 版本、哪个机型上验证过；
- `iosrealrun --diagnose` 的输出（脱敏后）。

## 提交信息

推荐 Conventional Commits 风格，例如：

```text
feat(cli): 支持 --laps 限制圈数
fix(simulator): --duration 在圈内不生效
docs: 补充 iOS 27 上的实测结论
```

## 报告问题

请用 Issue 模板，并附上：

1. `iosrealrun --dry-run` 的输出
2. `iosrealrun --diagnose` 的输出
3. 操作系统、Python、pymobiledevice3、iOS 版本
