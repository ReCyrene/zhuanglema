import json
import re
from typing import Any

import httpx

from app.config import settings


class AIError(RuntimeError):
    pass


async def chat(messages: list[dict[str, str]], temperature: float = 0.2, timeout: float = 90.0) -> str:
    if not settings.ai_api_key:
        raise AIError("未配置 AI_API_KEY")
    payload = {
        "model": settings.ai_model,
        "messages": messages,
        "temperature": temperature,
    }
    headers = {
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(settings.chat_completions_url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise AIError(f"AI 接口错误 {resp.status_code}: {resp.text[:400]}")
        data = resp.json()
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError(f"AI 返回格式异常: {data}") from exc


def extract_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if not match:
            raise
        return json.loads(match.group(1))


async def extract_software_name(query: str) -> dict[str, str]:
    content = await chat(
        [
            {
                "role": "system",
                "content": (
                    "你从用户的话里提炼要安装的软件。只返回 JSON："
                    '{"name":"官方常用名","slug":"小写短横线英文","query":"原始意图"}。'
                    "必须忠实用户点名的软件，不要因为名字相近就换成另一个产品。"
                    "例如 Codex 是 OpenAI Codex，不是 VS Code。"
                    "不要解释，不要推荐学习资源。"
                ),
            },
            {"role": "user", "content": query},
        ]
    )
    data = extract_json(content)
    name = str(data.get("name") or query).strip()
    slug = str(data.get("slug") or name).strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-") or "software"
    return {"name": name, "slug": slug}


async def ai_versions(software_name: str, platform: str) -> list[str]:
    content = await chat(
        [
            {
                "role": "system",
                "content": (
                    "给出该软件在指定平台上可安装的版本号列表，最新稳定版放第一。"
                    '只返回 JSON：{"versions":["x.y.z", "..."]}，最多 12 个。不要解释。'
                ),
            },
            {
                "role": "user",
                "content": f"软件：{software_name}\n平台：{platform}",
            },
        ]
    )
    data = extract_json(content)
    versions = [str(v).strip() for v in data.get("versions", []) if str(v).strip()]
    return versions[:12]


PLAN_SYSTEM = r"""你是「装了吗」的安装方案作者。只写安装本身，禁止推荐学习资源，禁止对软件做多余介绍。
必须输出完整 Markdown，结构固定为：

# {软件名} {版本} · {平台} 安装方案

## 怎么装
（若有官方图形安装包/下载页，给出官方链接和点击步骤；否则说明将运行下方脚本）

## 一键安装脚本
给出一个代码块：Windows 用 powershell，macOS/Linux 用 bash。
脚本必须：
- 含中文注释
- 检测是否已安装
- 下载/安装指定版本
- 配置环境变量（PATH 等）
- 安装后验证命令
- 常见失败处理（权限、网络、已占用端口、旧版本残留）
脚本要能在对应系统上实际执行，不要伪代码。
优先采用用户消息里给出的官方页面和官方安装说明，不要编造下载地址或过时安装命令。
如果官方安装资料列出了当前平台的官方安装命令，必须把这些命令写进「怎么装」和一键安装脚本。
官方资料里针对当前平台最先出现的安装方式优先；若该方式不能安装用户指定版本，再改用官方资料中能指定版本的方式，并写明原因。
「一键安装脚本」只保留一个完整代码块，不要在它前面再放简短命令示例。
Windows 安装 MySQL 时：mysqld --install 必须是第一个参数，后面只能跟服务名和可选的 --defaults-file；basedir/datadir/port 写进 my.ini，不要跟在 --install 后面。
Windows 调用外部安装程序时：含空格的路径（如 C:\Program Files\...）必须作为单个参数传入。PowerShell 的 Start-Process -ArgumentList 数组会按空格拼接且不会自动加引号，禁止把未加引号的 Program Files 路径直接放进 ArgumentList。
Windows 安装 PostgreSQL 时：使用官方参数 --prefix 和 --datadir，不要用 --installdir；优先把参数写入 optionfile，再用 --optionfile 调用安装包，optionfile 路径若含空格也要加引号。PostgreSQL 19 起安装包不再内置 pgAdmin，--enable-components 只能用 server、stackbuilder、commandlinetools，不要写 pgAdmin。

## 脚本运行说明
写清：用什么终端、是否需要管理员/sudo、如何复制执行。

## 执行后建议
只写安装完成后立刻要做的验证和下一步环境确认，不要推荐课程或书籍。

如果软件有官方下载页（如 VS Code、IntelliJ IDEA、Docker Desktop），install_mode 视为 official：
Markdown 里以官方安装链接为主，仍可附一段可选的命令行安装脚本。
"""


async def generate_plan(
    software_name: str,
    version: str,
    platform: str,
    official_url: str = "",
    install_mode: str = "script",
    official_notes: str = "",
) -> dict[str, str]:
    user = (
        f"软件：{software_name}\n版本：{version}\n平台：{platform}\n"
        f"官方页面：{official_url or '无'}\n安装方式偏好：{install_mode}\n"
        f"官方安装资料：\n{official_notes or '无'}\n"
        "请生成完整安装方案 Markdown。"
    )
    markdown = await chat(
        [
            {"role": "system", "content": PLAN_SYSTEM},
            {"role": "user", "content": user},
        ],
        temperature=0.3,
        timeout=120.0,
    )
    markdown = markdown.strip()
    if markdown.startswith("```"):
        markdown = re.sub(r"^```(?:markdown|md)?\s*", "", markdown)
        markdown = re.sub(r"\s*```$", "", markdown)
    script = extract_script(markdown, platform)
    mode = install_mode
    if official_url and install_mode == "official":
        mode = "official"
    return {
        "markdown": markdown,
        "script": script,
        "install_mode": mode,
        "official_url": official_url,
    }


def extract_script(markdown: str, platform: str) -> str:
    lang = "powershell" if platform == "windows" else "bash"
    patterns = [
        rf"```(?:{lang}|ps1|pwsh|shell|sh)\s*\n(.*?)```",
        r"```\s*\n(.*?)```",
    ]
    for pattern in patterns:
        blocks = [block.strip() for block in re.findall(pattern, markdown, re.S | re.I) if block.strip()]
        if blocks:
            return max(blocks, key=len)
    return ""
