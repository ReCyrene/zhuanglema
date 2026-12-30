"""预置常见软件目录：名称、别名、版本源、官方下载页。"""

from __future__ import annotations

import re
from typing import Any

PRESET_SOFTWARE: list[dict[str, Any]] = [
    {
        "slug": "mysql",
        "name": "MySQL",
        "aliases": ["mysql", "mysql server", "mysql数据库"],
        "category": "database",
        "source_type": "mysql",
        "source_id": "mysql",
        "official_url": "https://dev.mysql.com/downloads/mysql/",
        "install_mode": "script",
        "emoji": "🐬",
    },
    {
        "slug": "nodejs",
        "name": "Node.js",
        "aliases": ["node", "nodejs", "node.js", "npm"],
        "category": "runtime",
        "source_type": "nodejs",
        "source_id": "node",
        "official_url": "https://nodejs.org/",
        "install_mode": "script",
        "emoji": "🟢",
    },
    {
        "slug": "python",
        "name": "Python",
        "aliases": ["python", "python3", "cpython"],
        "category": "runtime",
        "source_type": "python",
        "source_id": "python",
        "official_url": "https://www.python.org/downloads/",
        "install_mode": "script",
        "emoji": "🐍",
    },
    {
        "slug": "jdk",
        "name": "Java (JDK)",
        "aliases": ["java", "jdk", "openjdk", "java jdk"],
        "category": "runtime",
        "source_type": "adoptium",
        "source_id": "jdk",
        "official_url": "https://adoptium.net/",
        "install_mode": "script",
        "emoji": "☕",
    },
    {
        "slug": "git",
        "name": "Git",
        "aliases": ["git"],
        "category": "tool",
        "source_type": "git",
        "source_id": "git",
        "official_url": "https://git-scm.com/downloads",
        "install_mode": "script",
        "emoji": "🌿",
    },
    {
        "slug": "maven",
        "name": "Maven",
        "aliases": ["maven", "mvn", "apache maven"],
        "category": "tool",
        "source_type": "maven",
        "source_id": "org.apache.maven:apache-maven",
        "official_url": "https://maven.apache.org/download.cgi",
        "install_mode": "script",
        "emoji": "📦",
    },
    {
        "slug": "redis",
        "name": "Redis",
        "aliases": ["redis"],
        "category": "database",
        "source_type": "redis",
        "source_id": "redis",
        "official_url": "https://redis.io/download/",
        "install_mode": "script",
        "emoji": "🧱",
    },
    {
        "slug": "docker",
        "name": "Docker",
        "aliases": ["docker", "docker desktop"],
        "category": "tool",
        "source_type": "docker",
        "source_id": "desktop",
        "official_url": "https://www.docker.com/products/docker-desktop/",
        "install_mode": "official",
        "emoji": "🐳",
    },
    {
        "slug": "nginx",
        "name": "Nginx",
        "aliases": ["nginx"],
        "category": "server",
        "source_type": "nginx",
        "source_id": "nginx",
        "official_url": "https://nginx.org/en/download.html",
        "install_mode": "script",
        "emoji": "🌊",
    },
    {
        "slug": "go",
        "name": "Go",
        "aliases": ["go", "golang"],
        "category": "runtime",
        "source_type": "go",
        "source_id": "go",
        "official_url": "https://go.dev/dl/",
        "install_mode": "script",
        "emoji": "🐹",
    },
    {
        "slug": "rust",
        "name": "Rust",
        "aliases": ["rust", "rustc", "cargo"],
        "category": "runtime",
        "source_type": "rust",
        "source_id": "rust",
        "official_url": "https://www.rust-lang.org/tools/install",
        "install_mode": "script",
        "emoji": "🦀",
    },
    {
        "slug": "mongodb",
        "name": "MongoDB",
        "aliases": ["mongodb", "mongo"],
        "category": "database",
        "source_type": "mongodb",
        "source_id": "mongodb",
        "official_url": "https://www.mongodb.com/try/download/community",
        "install_mode": "script",
        "emoji": "🍃",
    },
    {
        "slug": "postgresql",
        "name": "PostgreSQL",
        "aliases": ["postgresql", "postgres", "pgsql"],
        "category": "database",
        "source_type": "postgresql",
        "source_id": "postgresql",
        "official_url": "https://www.postgresql.org/download/",
        "install_mode": "script",
        "emoji": "🐘",
    },
    {
        "slug": "vscode",
        "name": "VS Code",
        "aliases": ["vscode", "vs code", "visual studio code", "code"],
        "category": "ide",
        "source_type": "vscode",
        "source_id": "stable",
        "official_url": "https://code.visualstudio.com/Download",
        "install_mode": "official",
        "emoji": "💙",
    },
    {
        "slug": "idea",
        "name": "IntelliJ IDEA",
        "aliases": ["idea", "intellij", "intellij idea"],
        "category": "ide",
        "source_type": "jetbrains",
        "source_id": "IIU",
        "official_url": "https://www.jetbrains.com/idea/download/",
        "install_mode": "official",
        "emoji": "🧠",
    },
    {
        "slug": "homebrew",
        "name": "Homebrew",
        "aliases": ["homebrew", "brew"],
        "category": "tool",
        "source_type": "github",
        "source_id": "Homebrew/brew",
        "official_url": "https://brew.sh/",
        "install_mode": "script",
        "emoji": "🍺",
    },
    {
        "slug": "nvm",
        "name": "nvm",
        "aliases": ["nvm", "nvm-windows", "node version manager"],
        "category": "tool",
        "source_type": "github",
        "source_id": "nvm-sh/nvm",
        "official_url": "https://github.com/nvm-sh/nvm",
        "install_mode": "script",
        "emoji": "🔀",
    },
    {
        "slug": "codex",
        "name": "Codex",
        "aliases": ["codex", "openai codex", "codex cli", "chatgpt codex"],
        "category": "tool",
        "source_type": "codex",
        "source_id": "openai/codex",
        "official_url": "https://github.com/openai/codex",
        "install_mode": "script",
        "emoji": "📜",
    },
]


def _alias_in_text(alias: str, text: str) -> bool:
    alias = (alias or "").strip().lower()
    if len(alias) < 2:
        return False
    if text == alias:
        return True
    pattern = rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])"
    return re.search(pattern, text, re.I) is not None


def match_preset(query: str) -> dict[str, Any] | None:
    text = (query or "").strip().lower()
    if not text:
        return None

    hits: list[tuple[int, dict[str, Any]]] = []
    for item in PRESET_SOFTWARE:
        names = [item["name"].lower(), item["slug"], *[a.lower() for a in item["aliases"]]]
        best = 0
        for alias in names:
            if _alias_in_text(alias, text):
                best = max(best, len(alias))
        if best:
            hits.append((best, item))

    if not hits:
        return None
    hits.sort(key=lambda pair: pair[0], reverse=True)
    top_score = hits[0][0]
    top = [item for score, item in hits if score == top_score]
    if len(top) == 1:
        return top[0]
    for item in top:
        names = [item["name"].lower(), item["slug"], *[a.lower() for a in item["aliases"]]]
        if text in names:
            return item
    return top[0]


def names_compatible(query: str, extracted_name: str, extracted_slug: str = "") -> bool:
    """Reject AI substitutions such as Codex -> VS Code."""
    q = (query or "").strip().lower()
    name = (extracted_name or "").strip().lower()
    slug = (extracted_slug or "").strip().lower()
    if not q or not name:
        return False
    if name in q or slug in q or q in name:
        return True
    q_tokens = set(re.findall(r"[a-z0-9]+", q))
    name_tokens = set(re.findall(r"[a-z0-9]+", f"{name} {slug}"))
    return bool(q_tokens and name_tokens and (q_tokens & name_tokens))
