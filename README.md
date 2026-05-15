# Automatical Shipper

本地桌面 OCR 助手，面向淘宝跨境发货场景：**不调用任何淘宝/外部 Web API**，仅在电脑上完成窗口定位、区域截图、OCR、正则解析与 SQLite 存储。

支持 **Windows** 与 **macOS**。

## 你能用它做什么

### Tab「OCR 识别」
1. 枚举并选择目标窗口（卖家后台、发货平台等）
2. 在窗口内框选固定区域（姓名/电话/地址/身份证所在区域）
3. PaddleOCR 识别 → 正则提取手机、身份证、姓名、地址
4. 按手机号去重写入本地 SQLite
5. 界面展示、一键复制、查看历史客户

### Tab「执行」与「管理流程」
- **管理流程**：按顺序录制节点（点击 / 框选 / 切换窗口等），保存到本地
- **执行**：选择已保存流程，一键运行，查看日志与 OCR 结果

录制时可**按顺序添加多个节点**，保存为本地 JSON 流程：

| 节点类型 | 作用 |
|----------|------|
| 等待 | 界面加载间隔 |
| 录制点击 | 相对窗口（推荐）或屏幕绝对坐标，可拖动红点微调 |
| 切换窗口 | 激活淘宝 / 发货平台窗口 |
| OCR 识别 | 框选区域识别姓名、手机、地址 |
| 复制字段 | 把手机号等写入剪贴板 |
| 粘贴 | Cmd/Ctrl+V |
| 键入文字 | 从上下文或固定文字输入 |
| 查/存数据库 | 按手机号查历史、保存新客户 |

流程文件目录：`~/.automatical_shipper/workflows/`。可点 **「引导录制（示例流程）」** 生成跨境发货模板再改坐标。

## 推荐工作流（跨境发货）

| 步骤 | 操作 |
|------|------|
| 1 | 打开淘宝卖家「待发货」订单，点进详情 |
| 2 | 本工具选择该窗口 → 框选收货信息区域 → **单次识别** 或 **开始轮询** |
| 3 | 复制姓名/手机/地址，到发货平台粘贴；或 **保存到数据库** |
| 4 | 在发货平台用历史列表查手机号：有则复用地址，无则新建 |
| 5 | 需要身份证时，切到淘宝订单身份证区域，**换区域/换窗口** 再识别一次 |

可为「订单详情」和「身份证区域」各保存一套 `config.json`（手动改 `~/.automatical_shipper/config.json` 或后续做多配置）。

## 项目结构

```
AutomaticalShipper/
├── main.py                 # 入口
├── config.py               # 本地配置 (~/.automatical_shipper/)
├── requirements.txt
├── window/                 # Win / macOS 窗口枚举
├── capture/                # mss 区域截图（含 Retina 缩放）
├── ocr/                    # PaddleOCR
├── parser/                 # 手机 / 身份证 / 姓名 / 地址
├── db/                     # SQLite
├── workflow/               # 流程模型、存储、执行器
├── automation/             # 点击、粘贴、窗口置前
└── ui/                     # PyQt6 主界面 + 流程录制 Tab
```

## 安装

### 1. Python 3.10+

```bash
cd AutomaticalShipper
python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. PaddlePaddle（OCR 必需）

`requirements.txt` 已包含 `paddlepaddle`。若仍报 `paddlepaddle is not installed`，说明包装到了**别的 Python**。

务必用**启动 app 的同一个解释器**安装：

```bash
python -m pip install paddlepaddle
# 或一次性装全：
python -m pip install -r requirements.txt
```

conda 用户请确认 `which python` 与运行 `python main.py` 一致（例如都是 `/opt/miniconda3/bin/python`）。

### 3. 运行

```bash
python main.py
```

## 系统权限

| 系统 | 说明 |
|------|------|
| **macOS** | **屏幕录制**（截图）、**辅助功能**（自动点击/粘贴、窗口置前）。在「系统设置 → 隐私与安全性」中授权运行 `python` 或你的终端。 |
| **Windows** | 一般无需额外权限；若杀毒软件拦截截图或模拟输入，请放行。 |

## 数据位置

- 配置：`~/.automatical_shipper/config.json`
- 数据库：`~/.automatical_shipper/customers.db`

## 常见问题

- **macOS 窗口标题为空**：部分浏览器标签名在 Quartz 里不可见，请用窗口列表中带应用名（如 Chrome — 页面标题）的项，或缩小窗口范围后重试。
- **Retina 截图偏移**：已按 `devicePixelRatio` 缩放；若仍有偏差，可在 `capture/screen.py` 调整或框选时留边距。
- **OCR 慢**：首次加载 Paddle 模型需数十秒，属正常现象。

## License

MIT
