import json
import secrets
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app import ai
from app.catalog import match_preset, names_compatible
from app.config import settings
from app.database import get_db, init_db, row_to_dict, utcnow
from app.search import discover_official_source, official_install_notes
from app.schemas import (
    AdminLoginRequest,
    FeedbackProcessRequest,
    FeedbackRequest,
    PlanRequest,
    PlanUpdateRequest,
    ResolveRequest,
    VersionsRequest,
)
from app.versions import resolve_versions

ADMIN_TOKENS: set[str] = set()
PLATFORMS = {"windows", "macos", "linux"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="装了吗 API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def re_slug(value: str) -> str:
    chars = []
    for ch in (value or "").strip().lower():
        chars.append(ch if ("a" <= ch <= "z" or "0" <= ch <= "9") else "-")
    slug = "".join(chars)
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug.strip("-") or "software"


def _resolve_payload(
    software: dict[str, Any],
    query: str,
    extracted: dict[str, str] | None,
    platform: str,
    versions: dict[str, Any],
) -> dict[str, Any]:
    return {
        "software": software,
        "query": query,
        "extracted": extracted,
        "platform": platform,
        "versions": versions["versions"],
        "default_version": versions["versions"][0] if versions["versions"] else "latest",
        "version_source": versions["source"],
        "cached": versions["cached"],
    }


def normalize_platform(platform: str) -> str:
    value = (platform or "").strip().lower()
    mapping = {
        "win": "windows",
        "win32": "windows",
        "windows": "windows",
        "mac": "macos",
        "darwin": "macos",
        "osx": "macos",
        "macos": "macos",
        "linux": "linux",
    }
    result = mapping.get(value, value)
    if result not in PLATFORMS:
        raise HTTPException(400, "平台只支持 windows / macos / linux")
    return result


async def fetch_software_by_id(software_id: int) -> dict[str, Any]:
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM software WHERE id=?", (software_id,))
        row = row_to_dict(await cur.fetchone())
        if not row:
            raise HTTPException(404, "软件不存在")
        return row
    finally:
        await db.close()


async def upsert_software(name: str, slug: str, preset: dict[str, Any] | None = None) -> dict[str, Any]:
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM software WHERE slug=?", (slug,))
        existing = row_to_dict(await cur.fetchone())
        payload = preset or {
            "slug": slug,
            "name": name,
            "aliases": [name.lower(), slug],
            "category": "other",
            "source_type": "ai",
            "source_id": "",
            "official_url": "",
            "install_mode": "script",
            "emoji": "📦",
        }
        if existing:
            if preset:
                await db.execute(
                    """
                    UPDATE software SET name=?, aliases=?, category=?, source_type=?, source_id=?,
                                        official_url=?, install_mode=?, emoji=?
                    WHERE slug=?
                    """,
                    (
                        payload["name"],
                        json.dumps(payload.get("aliases") or existing.get("aliases") or [], ensure_ascii=False),
                        payload.get("category") or existing.get("category") or "other",
                        payload.get("source_type") or existing.get("source_type") or "ai",
                        payload.get("source_id") or existing.get("source_id") or "",
                        payload.get("official_url") or existing.get("official_url") or "",
                        payload.get("install_mode") or existing.get("install_mode") or "script",
                        payload.get("emoji") or existing.get("emoji") or "📦",
                        slug,
                    ),
                )
                await db.commit()
                cur = await db.execute("SELECT * FROM software WHERE slug=?", (slug,))
                return row_to_dict(await cur.fetchone())  # type: ignore[return-value]
            return existing
        await db.execute(
            """
            INSERT INTO software (slug, name, aliases, category, source_type, source_id,
                                  official_url, install_mode, emoji, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["slug"],
                payload["name"],
                json.dumps(payload.get("aliases") or [], ensure_ascii=False),
                payload.get("category") or "other",
                payload.get("source_type") or "ai",
                payload.get("source_id") or "",
                payload.get("official_url") or "",
                payload.get("install_mode") or "script",
                payload.get("emoji") or "📦",
                utcnow(),
            ),
        )
        await db.commit()
        cur = await db.execute("SELECT * FROM software WHERE slug=?", (payload["slug"],))
        return row_to_dict(await cur.fetchone())  # type: ignore[return-value]
    finally:
        await db.close()


async def bump_stats(software: dict[str, Any], version: str, platform: str) -> None:
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO selection_stats (software_id, software_name, version, platform, count)
            VALUES (?, ?, ?, ?, 1)
            ON CONFLICT(software_id, version, platform) DO UPDATE SET
                count = count + 1,
                software_name = excluded.software_name
            """,
            (software["id"], software["name"], version, platform),
        )
        await db.commit()
    finally:
        await db.close()


def require_admin(authorization: str | None = Header(default=None)) -> None:
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if token not in ADMIN_TOKENS:
        raise HTTPException(401, "管理员未登录或登录已过期")


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "name": "装了吗",
        "ai_configured": bool(settings.ai_api_key),
        "model": settings.ai_model,
    }


@app.get("/api/software/presets")
async def presets():
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM software ORDER BY id ASC")
        rows = [row_to_dict(r) for r in await cur.fetchall()]
        return {"items": rows}
    finally:
        await db.close()


@app.post("/api/software/resolve")
async def resolve_software(body: ResolveRequest):
    platform = normalize_platform(body.platform)
    query = body.query.strip()
    preset = match_preset(query)
    extracted = None
    if preset:
        software = await upsert_software(preset["name"], preset["slug"], preset)
    else:
        extracted_name = query.strip()
        extracted_slug = re_slug(query)
        try:
            extracted = await ai.extract_software_name(query)
        except Exception:
            extracted = None
        if extracted and names_compatible(query, extracted["name"], extracted["slug"]):
            extracted_name = extracted["name"]
            extracted_slug = extracted["slug"]
        preset = match_preset(extracted_name) or match_preset(extracted_slug)
        if preset and names_compatible(query, preset["name"], preset["slug"]):
            software = await upsert_software(preset["name"], preset["slug"], preset)
        else:
            discovered = await discover_official_source(extracted_name, extracted_slug)
            payload = {
                "slug": extracted_slug,
                "name": extracted_name,
                "aliases": [extracted_name.lower(), extracted_slug, query.lower()],
                "category": "other",
                "source_type": discovered.get("source_type") or "ai",
                "source_id": discovered.get("source_id") or "",
                "official_url": discovered.get("official_url") or "",
                "install_mode": discovered.get("install_mode") or "script",
                "emoji": "📦",
            }
            software = await upsert_software(payload["name"], payload["slug"], payload)
    versions = await resolve_versions(software, platform)
    discovered_meta = versions.get("discovered") if isinstance(versions, dict) else None
    if discovered_meta and software.get("source_type") in {"", "ai"}:
        software = await upsert_software(
            software["name"],
            software["slug"],
            {
                **software,
                "source_type": discovered_meta.get("source_type") or software.get("source_type"),
                "source_id": discovered_meta.get("source_id") or software.get("source_id"),
                "official_url": discovered_meta.get("official_url") or software.get("official_url"),
            },
        )
    return _resolve_payload(software, query, extracted, platform, versions)


@app.post("/api/software/versions")
async def software_versions(body: VersionsRequest):
    platform = normalize_platform(body.platform)
    software = None
    if body.software_id:
        software = await fetch_software_by_id(body.software_id)
    elif body.slug:
        db = await get_db()
        try:
            cur = await db.execute("SELECT * FROM software WHERE slug=?", (body.slug,))
            software = row_to_dict(await cur.fetchone())
        finally:
            await db.close()
    if not software:
        raise HTTPException(404, "软件不存在")
    versions = await resolve_versions(software, platform)
    return {
        "software": software,
        "platform": platform,
        "versions": versions["versions"],
        "default_version": versions["versions"][0] if versions["versions"] else "latest",
        "version_source": versions["source"],
        "cached": versions["cached"],
    }


@app.post("/api/plans/generate")
async def generate_plan(body: PlanRequest):
    platform = normalize_platform(body.platform)
    software = await fetch_software_by_id(body.software_id)
    version = body.version.strip() or "latest"
    db = await get_db()
    try:
        cur = await db.execute(
            "SELECT * FROM plans WHERE software_id=? AND version=? AND platform=?",
            (software["id"], version, platform),
        )
        existing = row_to_dict(await cur.fetchone())
    finally:
        await db.close()

    if existing and not body.force:
        await bump_stats(software, version, platform)
        existing["software"] = software
        existing["from_cache"] = True
        return existing

    official_url = software.get("official_url") or ""
    try:
        notes = await official_install_notes(software["name"], official_url, platform)
    except Exception:
        notes = official_url
    try:
        generated = await ai.generate_plan(
            software_name=software["name"],
            version=version,
            platform=platform,
            official_url=official_url,
            install_mode=software.get("install_mode") or "script",
            official_notes=notes,
        )
    except Exception as exc:
        raise HTTPException(502, f"AI 生成方案失败：{exc}") from exc

    now = utcnow()
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO plans (software_id, version, platform, markdown, script, install_mode,
                               official_url, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(software_id, version, platform) DO UPDATE SET
                markdown=excluded.markdown,
                script=excluded.script,
                install_mode=excluded.install_mode,
                official_url=excluded.official_url,
                updated_at=excluded.updated_at
            """,
            (
                software["id"],
                version,
                platform,
                generated["markdown"],
                generated["script"],
                generated["install_mode"],
                generated["official_url"],
                now,
                now,
            ),
        )
        await db.commit()
        cur = await db.execute(
            "SELECT * FROM plans WHERE software_id=? AND version=? AND platform=?",
            (software["id"], version, platform),
        )
        plan = row_to_dict(await cur.fetchone())
    finally:
        await db.close()

    await bump_stats(software, version, platform)
    plan["software"] = software  # type: ignore[index]
    plan["from_cache"] = False
    return plan


@app.get("/api/plans/{plan_id}")
async def get_plan(plan_id: int):
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM plans WHERE id=?", (plan_id,))
        plan = row_to_dict(await cur.fetchone())
        if not plan:
            raise HTTPException(404, "方案不存在")
        cur = await db.execute("SELECT * FROM software WHERE id=?", (plan["software_id"],))
        plan["software"] = row_to_dict(await cur.fetchone())
        return plan
    finally:
        await db.close()


@app.post("/api/feedback")
async def create_feedback(body: FeedbackRequest):
    rating = body.rating.strip().lower()
    if rating not in {"valid", "invalid"}:
        raise HTTPException(400, "rating 只能是 valid 或 invalid")
    db = await get_db()
    try:
        await db.execute(
            """
            INSERT INTO feedback (plan_id, software_name, version, platform, rating, comment, processed, created_at)
            VALUES (?, ?, ?, ?, ?, ?, 0, ?)
            """,
            (
                body.plan_id,
                body.software_name,
                body.version,
                body.platform,
                rating,
                body.comment.strip(),
                utcnow(),
            ),
        )
        await db.commit()
        cur = await db.execute("SELECT last_insert_rowid() AS id")
        row = await cur.fetchone()
        return {"ok": True, "id": row["id"]}
    finally:
        await db.close()


@app.post("/api/admin/login")
async def admin_login(body: AdminLoginRequest):
    if body.password != settings.admin_password:
        raise HTTPException(401, "密码不对，再想想？")
    token = secrets.token_hex(24)
    ADMIN_TOKENS.add(token)
    return {"token": token}


@app.get("/api/admin/plans")
async def admin_plans(_: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT plans.*, software.name AS software_name, software.slug, software.emoji
            FROM plans JOIN software ON software.id = plans.software_id
            ORDER BY plans.updated_at DESC
            """
        )
        items = [row_to_dict(r) for r in await cur.fetchall()]
        return {"items": items}
    finally:
        await db.close()


@app.put("/api/admin/plans/{plan_id}")
async def admin_update_plan(plan_id: int, body: PlanUpdateRequest, _: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM plans WHERE id=?", (plan_id,))
        plan = row_to_dict(await cur.fetchone())
        if not plan:
            raise HTTPException(404, "方案不存在")
        script = body.script if body.script is not None else ai.extract_script(body.markdown, plan["platform"])
        await db.execute(
            """
            UPDATE plans SET markdown=?, script=?, install_mode=?, official_url=?, updated_at=?
            WHERE id=?
            """,
            (
                body.markdown,
                script,
                body.install_mode or plan["install_mode"],
                body.official_url if body.official_url is not None else plan["official_url"],
                utcnow(),
                plan_id,
            ),
        )
        await db.commit()
        cur = await db.execute("SELECT * FROM plans WHERE id=?", (plan_id,))
        return row_to_dict(await cur.fetchone())
    finally:
        await db.close()


@app.delete("/api/admin/plans/{plan_id}")
async def admin_delete_plan(plan_id: int, _: None = Depends(require_admin)):
    db = await get_db()
    try:
        await db.execute("DELETE FROM plans WHERE id=?", (plan_id,))
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


@app.post("/api/admin/plans/{plan_id}/regenerate")
async def admin_regenerate(plan_id: int, _: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM plans WHERE id=?", (plan_id,))
        plan = row_to_dict(await cur.fetchone())
        if not plan:
            raise HTTPException(404, "方案不存在")
    finally:
        await db.close()
    return await generate_plan(
        PlanRequest(
            software_id=plan["software_id"],
            version=plan["version"],
            platform=plan["platform"],
            force=True,
        )
    )


@app.get("/api/admin/feedback")
async def admin_feedback(_: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM feedback ORDER BY created_at DESC")
        items = [row_to_dict(r) for r in await cur.fetchall()]
        return {"items": items}
    finally:
        await db.close()


@app.post("/api/admin/feedback/{feedback_id}/process")
async def admin_process_feedback(
    feedback_id: int,
    body: FeedbackProcessRequest,
    _: None = Depends(require_admin),
):
    db = await get_db()
    try:
        await db.execute(
            "UPDATE feedback SET processed=? WHERE id=?",
            (1 if body.processed else 0, feedback_id),
        )
        await db.commit()
        return {"ok": True}
    finally:
        await db.close()


@app.get("/api/admin/stats")
async def admin_stats(_: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute(
            """
            SELECT software_name, version, platform, count
            FROM selection_stats
            ORDER BY count DESC, software_name ASC
            """
        )
        items = [row_to_dict(r) for r in await cur.fetchall()]
        cur = await db.execute("SELECT COUNT(*) AS c FROM plans")
        plan_count = (await cur.fetchone())["c"]
        cur = await db.execute("SELECT COUNT(*) AS c FROM feedback")
        feedback_count = (await cur.fetchone())["c"]
        cur = await db.execute("SELECT COUNT(*) AS c FROM software")
        software_count = (await cur.fetchone())["c"]
        return {
            "items": items,
            "summary": {
                "plans": plan_count,
                "feedback": feedback_count,
                "software": software_count,
                "selections": sum(i["count"] for i in items),
            },
        }
    finally:
        await db.close()


@app.get("/api/admin/software")
async def admin_software(_: None = Depends(require_admin)):
    db = await get_db()
    try:
        cur = await db.execute("SELECT * FROM software ORDER BY id ASC")
        return {"items": [row_to_dict(r) for r in await cur.fetchall()]}
    finally:
        await db.close()
