# 装了吗

今天你装了吗？帮学编程的同学一键把开发环境装上。

## 组成

| 部分 | 目录 | 说明 |
| --- | --- | --- |
| Python 服务端 | `server/` | FastAPI + SQLite，统一调用 AI、缓存版本、存储方案和反馈 |
| Electron 桌面端 | `desktop/` | 用户搜索软件、选版本、看方案、一键安装 |
| Web 管理后台 | `admin/` | 管理方案、反馈和选择统计 |

## 启动

先开服务端，再开管理后台和桌面端。

### 1. 服务端

```powershell
cd server
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

编辑 `server/.env`，填入自己的 `AI_API_KEY`。不要把 `.env` 提交到 Git。管理后台密码由 `ADMIN_PASSWORD` 控制，默认值见 `.env.example`，公开部署前请改掉。

### 2. 管理后台

```powershell
cd admin
npm install
npm run dev
```

打开 http://127.0.0.1:5174

### 3. 桌面端

浏览器预览：

```powershell
cd desktop
npm install
npm run dev
```

Electron 窗口：

```powershell
cd desktop
npm run dev:electron
```

桌面端默认请求 `http://127.0.0.1:8000`。一键安装只在 Electron 窗口里可用。

## 功能速览

- 输入「我想装 MySQL」这类一句话，系统提炼软件名
- 版本：官方信息源 → 联网搜索 → AI 推断
- 生成 Markdown 安装方案，代码块可一键复制
- Windows 用 PowerShell、macOS 用 Bash 一键安装并实时看日志
- 方案可标有效 / 无效，可提交文字反馈

## License

MIT
