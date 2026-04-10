from pathlib import Path


TARGET = Path("/app/lightrag/api/routers/graph_routes.py")
SENTINEL = "_normalize_graph_result("


def main() -> None:
    text = TARGET.read_text(encoding="utf-8")
    if SENTINEL in text:
        return

    text = text.replace(
        "from fastapi import APIRouter, Depends, Query, HTTPException\n",
        "from fastapi import APIRouter, Depends, Query, HTTPException\nfrom fastapi.encoders import jsonable_encoder\n",
    )

    helper = """
router = APIRouter(tags=["graph"])


def _normalize_graph_result(result, fallback):
    if result is None:
        return dict(fallback)
    try:
        encoded = jsonable_encoder(result)
    except Exception:
        encoded = None
    if isinstance(encoded, dict):
        return encoded
    if isinstance(encoded, (str, int, float, bool)) or encoded is None:
        payload = dict(fallback)
        payload["result"] = encoded
        return payload
    payload = dict(fallback)
    payload["result_type"] = type(result).__name__
    return payload
"""
    text = text.replace('router = APIRouter(tags=["graph"])\n', helper)

    entity_old = """            return {
                "status": "success",
                "message": f"Entity '{request.entity_name}' created successfully",
                "data": result,
            }
"""
    entity_new = """            return {
                "status": "success",
                "message": f"Entity '{request.entity_name}' created successfully",
                "data": _normalize_graph_result(
                    result,
                    {
                        "entity_name": request.entity_name,
                        **request.entity_data,
                    },
                ),
            }
"""
    relation_old = """            return {
                "status": "success",
                "message": f"Relation created successfully between '{request.source_entity}' and '{request.target_entity}'",
                "data": result,
            }
"""
    relation_new = """            return {
                "status": "success",
                "message": f"Relation created successfully between '{request.source_entity}' and '{request.target_entity}'",
                "data": _normalize_graph_result(
                    result,
                    {
                        "source_entity": request.source_entity,
                        "target_entity": request.target_entity,
                        **request.relation_data,
                    },
                ),
            }
"""
    if entity_old not in text or relation_old not in text:
        raise RuntimeError("Expected graph route return blocks were not found; upstream file shape changed")
    text = text.replace(entity_old, entity_new).replace(relation_old, relation_new)
    TARGET.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
