"""Brand template CRUD."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..schemas import BrandTemplatePatch, BrandTemplateRequest, model_to_dict
from ..store_singleton import get_store


router = APIRouter(tags=["brand-templates"], prefix="/brand-templates")


@router.post("", status_code=201)
def create_template(payload: BrandTemplateRequest) -> dict[str, object]:
    fields = {k: v for k, v in model_to_dict(payload).items() if v is not None}
    return get_store().create_template(**fields)


@router.get("")
def list_templates() -> dict[str, object]:
    return {"templates": get_store().list_templates()}


@router.get("/{template_id}")
def get_template(template_id: int) -> dict[str, object]:
    tpl = get_store().get_template(template_id)
    if tpl is None:
        raise HTTPException(status_code=404, detail="template not found")
    return tpl


@router.patch("/{template_id}")
def patch_template(template_id: int, payload: BrandTemplatePatch) -> dict[str, object]:
    if get_store().get_template(template_id) is None:
        raise HTTPException(status_code=404, detail="template not found")
    updates = {k: v for k, v in model_to_dict(payload).items() if v is not None}
    return get_store().update_template(template_id, **updates)


@router.delete("/{template_id}", status_code=204)
def delete_template(template_id: int) -> None:
    if not get_store().delete_template(template_id):
        raise HTTPException(status_code=404, detail="template not found")
