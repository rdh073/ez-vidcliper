"""B-roll asset routes — register / list / delete + upload + Pexels search.

Assets carry a ``source_type``:
  - ``upload`` — raw file persisted under ``data/broll/`` by POST /broll/upload
  - ``url``    — registered with an external URL (download deferred to render time)
  - ``pexels`` — picked from a Pexels search result; remembers the source URL

Placement on a clip is stored in the clip's metadata JSON (out of scope here);
this module only owns the asset library.
"""
from __future__ import annotations

import os
import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from ..schemas import BrollAssetRegister, PexelsSearchRequest, model_to_dict
from ..store_singleton import get_store


router = APIRouter(prefix="/broll", tags=["broll"])


# Resolve once — overridable for tests via env (see conftest pattern).
def _broll_dir() -> Path:
    base = Path(os.environ.get("CLIPER_BROLL_DIR", "data/broll"))
    base.mkdir(parents=True, exist_ok=True)
    return base


@router.get("")
def list_broll() -> dict[str, list[dict[str, object]]]:
    return {"assets": get_store().list_broll_assets()}


@router.post("", status_code=201)
def register_broll(payload: BrollAssetRegister) -> dict[str, object]:
    """Register an asset by URL or pre-existing local path. Use /broll/upload
    for multipart file uploads."""
    fields = {k: v for k, v in model_to_dict(payload).items() if v is not None}
    if not fields.get("source_url") and not fields.get("source_path"):
        raise HTTPException(
            status_code=422,
            detail="register requires source_url or source_path",
        )
    return get_store().create_broll_asset(**fields)


@router.post("/upload", status_code=201)
async def upload_broll(
    name: str = Form(..., max_length=120),
    file: UploadFile = File(...),
) -> dict[str, object]:
    """Multipart upload — stores the file under data/broll/ with a UUID prefix
    so concurrent uploads of "tiger.mp4" don't clash."""
    suffix = Path(file.filename or "asset").suffix or ".mp4"
    fname = f"{uuid.uuid4().hex[:12]}{suffix}"
    dest = _broll_dir() / fname
    with dest.open("wb") as out:
        shutil.copyfileobj(file.file, out)
    asset = get_store().create_broll_asset(
        name=name,
        source_type="upload",
        source_path=str(dest),
    )
    return asset


@router.delete("/{asset_id}", status_code=204)
def delete_broll(asset_id: int) -> None:
    asset = get_store().get_broll_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="asset not found")
    if not get_store().delete_broll_asset(asset_id):
        raise HTTPException(status_code=404, detail="asset not found")
    # If we own the file (uploaded), best-effort remove from disk.
    if asset.get("source_type") == "upload" and asset.get("source_path"):
        try:
            os.remove(asset["source_path"])
        except OSError:
            pass


@router.post("/search/pexels")
def search_pexels(payload: PexelsSearchRequest) -> dict[str, object]:
    """Proxy to the Pexels Videos API. Returns lightweight result dicts the
    dashboard can render without exposing the API key client-side."""
    from pipeline.broll_search import search_pexels_videos

    try:
        results = search_pexels_videos(
            payload.query,
            per_page=payload.per_page,
            orientation=payload.orientation,
        )
    except RuntimeError as e:
        # Most common: PEXELS_API_KEY missing. Surface it cleanly.
        raise HTTPException(status_code=503, detail=str(e))
    return {"query": payload.query, "results": results}
