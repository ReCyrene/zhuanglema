import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app import ai
from app.database import get_db, utcnow
from app.search import discover_official_source, search_versions

CACHE_HOURS = 24
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) zhuanglema/1.0",
    "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
}
UNTRUSTED_CACHE = {"ai", "fallback", "search", "endoflife"}
VERSION_RE = re.compile(r"\d+\.\d+(?:\.\d+){0,2}")


def normalize_version(raw: str) -> str:
    text = str(raw or "").strip()
    text = re.sub(r"^(?:rust-)?v", "", text, flags=re.I)
    text = text.replace("Rust ", "").strip()
    match = VERSION_RE.search(text)
    return match.group(0) if match else text.lstrip("vV")


def _version_key(value: str) -> list[int]:
    parts = [int(x) if x.isdigit() else 0 for x in re.split(r"[^\d]+", value)]
    return parts or [0]


def _uniq(versions: list[str], limit: int = 16) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for raw in versions:
        v = normalize_version(raw)
        if not v or v in seen:
            continue
        if re.search(r"(alpha|beta|rc|preview|dev|nightly|canary)", str(raw), re.I):
            continue
        if not VERSION_RE.fullmatch(v) and not re.fullmatch(r"\d+", v):
            continue
        seen.add(v)
        out.append(v)
        if len(out) >= limit:
            break
    return out


def _sort_versions(versions: list[str]) -> list[str]:
    return sorted(versions, key=_version_key, reverse=True)


async def _get_json(url: str, timeout: float = 20.0) -> Any:
    async with httpx.AsyncClient(timeout=timeout, headers=UA, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.json()


async def _get_text(url: str, timeout: float = 20.0) -> str:
    async with httpx.AsyncClient(timeout=timeout, headers=UA, follow_redirects=True) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return resp.text


async def _github_versions(repo: str) -> list[str]:
    data = await _get_json(f"https://api.github.com/repos/{repo}/releases?per_page=30")
    versions: list[str] = []
    if isinstance(data, list):
        for rel in data:
            if rel.get("draft") or rel.get("prerelease"):
                continue
            tag = rel.get("name") or rel.get("tag_name") or ""
            if re.search(r"(cluster|labs|milestone)", str(tag), re.I):
                continue
            versions.append(str(tag))
    if not versions:
        tags = await _get_json(f"https://api.github.com/repos/{repo}/tags?per_page=30")
        versions = [t.get("name", "") for t in tags] if isinstance(tags, list) else []
    return _uniq(versions)


async def fetch_from_source(software: dict[str, Any], platform: str) -> tuple[list[str], str]:
    source_type = software.get("source_type") or "ai"
    source_id = software.get("source_id") or ""
    try:
        if source_type == "npm":
            data = await _get_json(f"https://registry.npmjs.org/{source_id}")
            versions = [
                key
                for key in (data.get("versions") or {})
                if re.fullmatch(r"\d+\.\d+\.\d+", key)
            ]
            versions.sort(key=_version_key, reverse=True)
            latest = (data.get("dist-tags") or {}).get("latest")
            if latest:
                versions = [latest, *versions]
            return _uniq(versions), "npm"
        if source_type == "pypi":
            data = await _get_json(f"https://pypi.org/pypi/{source_id}/json")
            versions = list((data.get("releases") or {}).keys())
            versions.sort(key=_version_key, reverse=True)
            latest = (data.get("info") or {}).get("version")
            if latest:
                versions = [latest, *versions]
            return _uniq(versions), "pypi"
        if source_type == "github":
            return await _github_versions(source_id), "github"
        if source_type == "maven":
            group, artifact = source_id.split(":")
            url = (
                "https://search.maven.org/solrsearch/select?"
                f"q=g:{group}+AND+a:{artifact}&core=gav&rows=20&wt=json"
            )
            data = await _get_json(url)
            docs = ((data.get("response") or {}).get("docs")) or []
            versions = [d.get("v") for d in docs if d.get("v")]
            return _uniq(versions), "maven"
        if source_type == "nodejs":
            data = await _get_json("https://nodejs.org/dist/index.json")
            versions = []
            for item in data:
                ver = item.get("version", "")
                if item.get("lts"):
                    versions.append(ver)
            stables = [item.get("version", "") for item in data if not re.search(r"[a-zA-Z]", item.get("version", ""))]
            versions = [*stables[:8], *versions]
            return _uniq(versions), "nodejs.org"
        if source_type == "python":
            html = await _get_text("https://www.python.org/ftp/python/")
            found = re.findall(r'href="(3\.\d+\.\d+)/"', html)
            return _uniq(_sort_versions(found)), "python.org"
        if source_type == "go":
            data = await _get_json("https://go.dev/dl/?mode=json")
            versions = [item.get("version", "").lstrip("go") for item in data if item.get("stable")]
            return _uniq(versions), "go.dev"
        if source_type == "adoptium":
            data = await _get_json("https://api.adoptium.net/v3/info/available_releases")
            versions = [str(v) for v in reversed(data.get("available_releases") or [])]
            lts = [str(v) for v in reversed(data.get("available_lts_releases") or [])]
            return _uniq([*lts, *versions]), "adoptium"
        if source_type == "jetbrains":
            data = await _get_json(
                f"https://data.services.jetbrains.com/products/releases?code={source_id}&latest=false&type=release"
            )
            items = data.get(source_id) or []
            versions = [item.get("version") for item in items if item.get("version")]
            return _uniq(versions), "jetbrains"
        if source_type == "nginx":
            html = await _get_text("https://nginx.org/en/download.html")
            found = re.findall(r"nginx-(\d+\.\d+\.\d+)", html)
            return _uniq(found), "nginx.org"
        if source_type == "mysql":
            versions: list[str] = []
            for url in (
                "https://downloads.mysql.com/archives/community/",
                "https://dev.mysql.com/doc/relnotes/mysql/9.0/en/",
                "https://dev.mysql.com/doc/relnotes/mysql/8.4/en/",
            ):
                try:
                    html = await _get_text(url)
                except Exception:
                    continue
                versions.extend(re.findall(r"\b((?:26|9|8)\.\d+\.\d+)\b", html))
            return _uniq(_sort_versions(versions)), "mysql.com"
        if source_type == "git":
            if platform == "windows":
                versions = await _github_versions("git-for-windows/git")
                if versions:
                    return versions, "git-for-windows"
            html = await _get_text("https://git-scm.com/downloads")
            found = re.findall(r"\b(2\.\d+\.\d+)\b", html)
            if found:
                return _uniq(_sort_versions(found)), "git-scm.com"
            return await _github_versions("git/git"), "github.com/git/git"
        if source_type == "redis":
            html = await _get_text("https://download.redis.io/releases/")
            found = re.findall(r"redis-(\d+\.\d+\.\d+)\.tar\.gz", html)
            return _uniq(_sort_versions(found)), "download.redis.io"
        if source_type == "rust":
            versions = await _github_versions("rust-lang/rust")
            if versions:
                return versions, "rust-lang.org"
            text = await _get_text("https://static.rust-lang.org/dist/channel-rust-stable.toml")
            match = re.search(r"\[pkg\.rust\][^\[]*?version = \"([0-9.]+)", text, re.S)
            return _uniq([match.group(1)] if match else []), "rust-lang.org"
        if source_type == "mongodb":
            data = await _get_json("https://downloads.mongodb.org/current.json")
            versions = []
            for item in data.get("versions") or []:
                ver = str(item.get("version") or "")
                if ver:
                    versions.append(ver)
            return _uniq(_sort_versions(versions)), "mongodb.com"
        if source_type == "vscode":
            data = await _get_json("https://update.code.visualstudio.com/api/releases/stable")
            versions = [str(v) for v in data] if isinstance(data, list) else []
            return _uniq(versions), "code.visualstudio.com"
        if source_type == "docker":
            html = await _get_text("https://docs.docker.com/desktop/release-notes/")
            found = re.findall(r"Docker Desktop ([0-9]+\.[0-9]+\.[0-9]+)", html)
            return _uniq(_sort_versions(found)), "docker.com"
        if source_type == "postgresql":
            ftp = await _get_text("https://ftp.postgresql.org/pub/source/")
            found = re.findall(r'href="v(\d+\.\d+)/"', ftp)
            if found:
                return _uniq(_sort_versions(found)), "postgresql.org"
            html = await _get_text("https://www.postgresql.org/versions.json")
            data = json.loads(html)
            versions = []
            if isinstance(data, list):
                for item in data:
                    major = item.get("major")
                    minor = item.get("latestMinor")
                    if major and minor is not None:
                        versions.append(f"{major}.{minor}")
            return _uniq(_sort_versions(versions)), "postgresql.org"
        if source_type == "codex":
            versions: list[str] = []
            try:
                data = await _get_json("https://releases.openai.com/codex/channels/latest")
                latest = normalize_version(str(data.get("tag_name") or data.get("version") or data.get("name") or ""))
                if latest:
                    versions.append(latest)
            except Exception:
                pass
            try:
                versions.extend(await _github_versions("openai/codex"))
            except Exception:
                pass
            try:
                data = await _get_json("https://registry.npmjs.org/@openai/codex")
                latest = (data.get("dist-tags") or {}).get("latest")
                npm_versions = [
                    key
                    for key in (data.get("versions") or {})
                    if re.fullmatch(r"\d+\.\d+\.\d+", key)
                ]
                npm_versions.sort(key=_version_key, reverse=True)
                if latest:
                    versions = [latest, *versions]
                versions.extend(npm_versions)
            except Exception:
                pass
            return _uniq(_sort_versions(versions)), "openai.com/codex"
        if source_type == "endoflife":
            data = await _get_json(f"https://endoflife.date/api/{source_id}.json")
            versions = []
            if isinstance(data, list):
                for item in data:
                    latest = item.get("latest") or item.get("cycle")
                    if latest:
                        versions.append(str(latest))
            return _uniq(versions), "endoflife"
    except Exception:
        return [], source_type
    return [], source_type


async def get_cached(software_id: int, platform: str) -> dict[str, Any] | None:
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT * FROM version_cache WHERE software_id=? AND platform=?",
            (software_id, platform),
        )
        row = await cur.fetchone()
        if not row:
            return None
        fetched = datetime.fromisoformat(row["fetched_at"])
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - fetched > timedelta(hours=CACHE_HOURS):
            return None
        source = row["source"]
        if source in UNTRUSTED_CACHE:
            return None
        return {
            "versions": json.loads(row["versions_json"]),
            "source": source,
            "cached": True,
        }
    finally:
        await db.close()


async def save_cache(software_id: int, platform: str, versions: list[str], source: str) -> None:
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO version_cache (software_id, platform, versions_json, source, fetched_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(software_id, platform) DO UPDATE SET
                versions_json=excluded.versions_json,
                source=excluded.source,
                fetched_at=excluded.fetched_at
            """,
            (software_id, platform, json.dumps(versions, ensure_ascii=False), source, utcnow()),
        )
        await db.commit()
    finally:
        await db.close()


async def resolve_versions(software: dict[str, Any], platform: str) -> dict[str, Any]:
    cached = await get_cached(software["id"], platform)
    source_type = software.get("source_type") or "ai"
    if cached and cached["versions"]:
        stale_generic = cached["source"] in {"github", "endoflife", "npm", "pypi"}
        dedicated = source_type not in {"", "ai", "github", "npm", "pypi", "maven"}
        if not (dedicated and stale_generic):
            return cached

    versions, source = await fetch_from_source(software, platform)
    if versions:
        await save_cache(software["id"], platform, versions, source)
        return {"versions": versions, "source": source, "cached": False}

    discovered = await discover_official_source(software.get("name") or "", software.get("slug") or "")
    if discovered.get("source_type"):
        probe = dict(software)
        probe["source_type"] = discovered["source_type"]
        probe["source_id"] = discovered["source_id"]
        versions, source = await fetch_from_source(probe, platform)
        if versions:
            await save_cache(software["id"], platform, versions, source)
            return {
                "versions": versions,
                "source": source,
                "cached": False,
                "discovered": discovered,
            }

    try:
        versions, _notes = await search_versions(software["name"], platform)
        versions = _uniq(versions)
        if versions:
            await save_cache(software["id"], platform, versions, "search")
            return {"versions": versions, "source": "search", "cached": False}
    except Exception:
        versions = []

    try:
        versions = _uniq(await ai.ai_versions(software["name"], platform))
        source = "ai"
    except Exception:
        versions = ["latest"]
        source = "fallback"
    if not versions:
        versions = ["latest"]
        source = "fallback"
    await save_cache(software["id"], platform, versions, source)
    return {"versions": versions, "source": source, "cached": False}
