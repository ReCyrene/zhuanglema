"""联网搜索：发现官方源、安装页和版本号。"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import httpx

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) zhuanglema/1.0",
    "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
}
VERSION_RE = re.compile(r"\b\d+\.\d+(?:\.\d+){0,2}\b")
INSTALL_CMD_RE = re.compile(
    r"(?:npm install[^\n`]+|pnpm add[^\n`]+|yarn global add[^\n`]+|"
    r"winget install[^\n`]+|choco install[^\n`]+|scoop install[^\n`]+|"
    r"irm\s+https://[^\s\"'`|]+|iwr\s+https://[^\s\"'`|]+|"
    r"curl\s+-fsSL[^\n`]+|brew install[^\n`]+|pip(?:3)? install[^\n`]+|"
    r"powershell[^\n`]*install[^\n`]+)",
    re.I,
)
OFFICIAL_HINTS = (
    "github.com",
    "gitlab.com",
    "npmjs.com",
    "pypi.org",
    "readthedocs.io",
)


async def _get_text(url: str, timeout: float = 20.0) -> str:
    async with httpx.AsyncClient(timeout=timeout, headers=UA, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def _get_json(url: str, timeout: float = 20.0) -> Any:
    async with httpx.AsyncClient(timeout=timeout, headers=UA, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.json()


def _unwrap_ddg(url: str) -> str:
    parsed = urlparse(url)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        return unquote(target) or url
    return url


def extract_versions(text: str, limit: int = 12) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for match in VERSION_RE.findall(text or ""):
        if match in seen:
            continue
        if match.startswith("0.0"):
            continue
        seen.add(match)
        found.append(match)
        if len(found) >= limit:
            break
    return found


async def web_search(query: str, limit: int = 8) -> list[dict[str, str]]:
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    try:
        page = await _get_text(url)
    except Exception:
        return []

    results: list[dict[str, str]] = []
    blocks = re.split(r'<div[^>]+class="[^"]*result[^"]*"', page, flags=re.I)
    for block in blocks[1:]:
        link = re.search(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.I | re.S)
        if not link:
            continue
        href = _unwrap_ddg(html.unescape(link.group(1)))
        title = re.sub(r"<[^>]+>", "", html.unescape(link.group(2))).strip()
        snippet_match = re.search(r'class="result__snippet"[^>]*>(.*?)</(?:a|td|div)>', block, re.I | re.S)
        snippet = ""
        if snippet_match:
            snippet = re.sub(r"<[^>]+>", "", html.unescape(snippet_match.group(1))).strip()
        if not href.startswith("http"):
            continue
        results.append({"title": title, "url": href, "snippet": snippet})
        if len(results) >= limit:
            break
    return results


def pick_official_url(results: list[dict[str, str]], software_name: str) -> str:
    name = re.sub(r"[^a-z0-9]+", "", software_name.lower())
    ranked: list[tuple[int, str]] = []
    for item in results:
        url = item.get("url") or ""
        host = urlparse(url).netloc.lower()
        score = 0
        if any(hint in host for hint in OFFICIAL_HINTS):
            score += 3
        if name and name in re.sub(r"[^a-z0-9]+", "", host + url.lower()):
            score += 4
        if "download" in url.lower() or "install" in url.lower() or "releases" in url.lower():
            score += 1
        if score:
            ranked.append((score, url))
    if not ranked:
        return results[0]["url"] if results else ""
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return ranked[0][1]


async def search_versions(software_name: str, platform: str) -> tuple[list[str], str]:
    queries = [
        f"{software_name} official latest stable version {platform}",
        f"{software_name} releases changelog",
        f"{software_name} 最新版本 官方",
    ]
    collected: list[str] = []
    notes: list[str] = []
    for query in queries:
        results = await web_search(query)
        for item in results:
            blob = f"{item.get('title', '')} {item.get('snippet', '')} {item.get('url', '')}"
            collected.extend(extract_versions(blob))
            notes.append(f"{item.get('title', '')} | {item.get('url', '')} | {item.get('snippet', '')}")
        if len(collected) >= 4:
            break
    versions: list[str] = []
    seen: set[str] = set()
    for ver in collected:
        if ver not in seen:
            seen.add(ver)
            versions.append(ver)
    return versions[:12], "\n".join(notes[:8])


async def discover_official_source(software_name: str, slug: str = "") -> dict[str, str]:
    token = (slug or software_name).strip()
    discovered = {
        "source_type": "",
        "source_id": "",
        "official_url": "",
        "install_mode": "script",
    }

    try:
        data = await _get_json(
            f"https://api.github.com/search/repositories?q={quote_plus(token)}+in:name&sort=stars&per_page=5"
        )
        items = data.get("items") or []
        for repo in items:
            full_name = str(repo.get("full_name") or "")
            repo_name = str(repo.get("name") or "").lower()
            if token.lower() in {repo_name, full_name.lower()} or token.lower() in repo_name:
                discovered["source_type"] = "github"
                discovered["source_id"] = full_name
                discovered["official_url"] = str(repo.get("html_url") or f"https://github.com/{full_name}")
                return discovered
    except Exception:
        pass

    for package in (token, f"@openai/{token}" if token == "codex" else ""):
        if not package:
            continue
        try:
            data = await _get_json(f"https://registry.npmjs.org/{package}")
            if data.get("name"):
                discovered["source_type"] = "npm"
                discovered["source_id"] = str(data["name"])
                discovered["official_url"] = f"https://www.npmjs.com/package/{data['name']}"
                return discovered
        except Exception:
            pass

    try:
        data = await _get_json(f"https://pypi.org/pypi/{token}/json")
        if (data.get("info") or {}).get("name"):
            discovered["source_type"] = "pypi"
            discovered["source_id"] = str(data["info"]["name"])
            discovered["official_url"] = f"https://pypi.org/project/{data['info']['name']}/"
            return discovered
    except Exception:
        pass

    results = await web_search(f"{software_name} official site download install")
    official = pick_official_url(results, software_name)
    if official:
        discovered["official_url"] = official
        host_path = official.lower()
        gh = re.search(r"github\.com/([^/]+/[^/#?]+)", host_path)
        if gh:
            discovered["source_type"] = "github"
            discovered["source_id"] = gh.group(1).removesuffix(".git")
    return discovered


def _keep_platform_command(cmd: str, platform: str) -> bool:
    lower = cmd.lower()
    platform_key = (platform or "").lower()
    if platform_key == "windows" and any(token in lower for token in ("brew install", "curl -fssl", "install.sh")):
        return False
    if platform_key in {"macos", "linux"} and any(
        token in lower for token in ("winget ", "choco ", "scoop ", "install.ps1")
    ):
        return False
    return True


def extract_install_commands(text: str, platform: str, limit: int = 8) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    candidates: list[str] = []
    for block in re.findall(r"```(?:[\w+-]*)\s*\n(.*?)```", text or "", re.S):
        for line in block.splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                candidates.append(stripped)
    candidates.extend(INSTALL_CMD_RE.findall(text or ""))
    for raw in candidates:
        cmd = re.sub(r"\s+", " ", raw).strip()
        if not cmd or cmd.lower() in seen or not _keep_platform_command(cmd, platform):
            continue
        if not INSTALL_CMD_RE.search(cmd) and not re.search(
            r"\b(npm|winget|choco|scoop|brew|pip|curl|irm|iwr|powershell)\b", cmd, re.I
        ):
            continue
        seen.add(cmd.lower())
        found.append(cmd)
        if len(found) >= limit:
            break
    return found


async def official_install_notes(software_name: str, official_url: str, platform: str) -> str:
    chunks: list[str] = []
    official_text = ""
    if official_url:
        gh = re.search(r"github\.com/([^/]+)/([^/#?]+)", official_url, re.I)
        readme = ""
        if gh:
            repo = gh.group(2).removesuffix(".git")
            for branch in ("main", "master"):
                try:
                    readme = await _get_text(
                        f"https://raw.githubusercontent.com/{gh.group(1)}/{repo}/{branch}/README.md",
                        timeout=15.0,
                    )
                    if readme.strip():
                        break
                except Exception:
                    readme = ""
        if readme.strip():
            official_text = readme
            chunks.append(f"官方 README（{official_url}）：{readme[:2200]}")
        else:
            try:
                page = await _get_text(official_url, timeout=15.0)
                text = re.sub(r"<script[\s\S]*?</script>", " ", page, flags=re.I)
                text = re.sub(r"<style[\s\S]*?</style>", " ", text, flags=re.I)
                text = re.sub(r"<[^>]+>", " ", text)
                text = re.sub(r"\s+", " ", text).strip()
                official_text = text
                chunks.append(f"官方页面摘录（{official_url}）：{text[:1800]}")
            except Exception:
                chunks.append(f"官方页面：{official_url}")

    commands = extract_install_commands(official_text, platform)
    if commands:
        chunks.insert(0, "当前平台官方安装命令（按官方资料出现顺序）：\n" + "\n".join(f"- {cmd}" for cmd in commands))

    results = await web_search(f"{software_name} official install {platform}")
    for item in results[:4]:
        chunks.append(f"{item.get('title', '')} | {item.get('url', '')} | {item.get('snippet', '')}")
    return "\n".join(chunks)[:4000]
