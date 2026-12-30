# 装了吗 · 开发进度

## 当前阶段
完成：三端可运行，端到端验证通过

## 已完成
- FastAPI + SQLite 服务端：软件解析、版本缓存/多源获取、AI 方案生成、反馈、管理 API
- AI 配置写入 `server/.env`（OpenAI 兼容 `/v1/chat/completions`，模型 `deepseek-chat`）
- Electron + React 桌面端：搜索、版本/平台选择、Markdown 渲染、代码复制、一键安装、反馈
- Web 管理后台：密码登录、方案查看/编辑/删除/重生成、反馈处理、选择统计
- 预置 17 个常见软件
- 编译通过：desktop / admin `npm run build`
- 端到端：搜索「我想装 MySQL」→ 版本列表 → 生成方案 → 页面渲染；VS Code 走官方下载模式
- 管理后台登录、方案列表、反馈处理、统计页验证通过
- Electron 窗口已启动

## 进行中
- 无

## 待办
- 无

## 问题及解决方案
- `python` 指向 Windows Store 占位符：改用 `python3.14` 与 `uv`
- 旧版 pydantic 无 Python 3.14 轮子：安装最新依赖
- MySQL GitHub Releases 返回 cluster 标签：改用 endoflife.date
- npm 首次安装遇到 `registry.npmmirror.com` DNS 失败：改用 `registry.npmjs.org` 重试成功
- 删除 SQLite 后未重启导致 500：重启服务端重建库
- 窄屏横向溢出：收紧布局并隐藏横向滚动
