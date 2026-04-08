import json

from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST
from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, select

from catalog.db import get_session
from catalog.embeddings import embed
from catalog.models import DomainProduct, Service


def health(request):
    return JsonResponse({"status": "ok"})


# ── domains ──────────────────────────────────────────────────────────────────

@require_POST
def create_domain(request):
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)

    name = body.get("name", "").strip()
    if not name:
        return JsonResponse({"error": "name is required"}, status=400)

    description = body.get("description", "")

    session = next(get_session())
    try:
        domain = DomainProduct(
            name=name,
            description=description or None,
            embeddings=embed(f"{name} {description}".strip()),
        )
        session.add(domain)
        session.flush()
        result = {"id": domain.id, "name": domain.name, "description": domain.description}
        session.commit()
    except Exception as exc:
        session.rollback()
        return JsonResponse({"error": str(exc)}, status=500)
    finally:
        session.close()

    return JsonResponse(result, status=201)


@require_GET
def list_domains(request):
    session = next(get_session())
    try:
        rows = session.scalars(select(DomainProduct)).all()
        result = [
            {"id": d.id, "name": d.name, "description": d.description}
            for d in rows
        ]
    finally:
        session.close()

    return JsonResponse(result, safe=False)


def search_domains(request):
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"error": "q is required"}, status=400)
    limit = int(request.GET.get("limit", 10))

    query_vec = cast(embed(q), Vector)
    session = next(get_session())
    try:
        rows = session.scalars(
            select(DomainProduct)
            .order_by(DomainProduct.embeddings.cosine_distance(query_vec))
            .limit(limit)
        ).all()
        result = [
            {"id": d.id, "name": d.name, "description": d.description}
            for d in rows
        ]
    finally:
        session.close()

    return JsonResponse(result, safe=False)


# ── services ─────────────────────────────────────────────────────────────────

@require_POST
def create_service(request):
    try:
        body = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)

    name = body.get("name", "").strip()
    domain_id = body.get("domain_id")
    if not name:
        return JsonResponse({"error": "name is required"}, status=400)
    if not domain_id:
        return JsonResponse({"error": "domain_id is required"}, status=400)

    description = body.get("description", "")

    session = next(get_session())
    try:
        if session.get(DomainProduct, domain_id) is None:
            return JsonResponse({"error": "domain not found"}, status=404)

        service = Service(
            name=name,
            domain_id=domain_id,
            description=description or None,
            embeddings=embed(f"{name} {description}".strip()),
        )
        session.add(service)
        session.flush()
        result = {
            "id": service.id,
            "name": service.name,
            "domain_id": service.domain_id,
            "description": service.description,
        }
        session.commit()
    except Exception as exc:
        session.rollback()
        return JsonResponse({"error": str(exc)}, status=500)
    finally:
        session.close()

    return JsonResponse(result, status=201)


@require_GET
def list_services(request):
    session = next(get_session())
    try:
        rows = session.scalars(select(Service)).all()
        result = [
            {"id": s.id, "name": s.name, "domain_id": s.domain_id, "description": s.description}
            for s in rows
        ]
    finally:
        session.close()

    return JsonResponse(result, safe=False)


def search_services(request):
    q = request.GET.get("q", "").strip()
    if not q:
        return JsonResponse({"error": "q is required"}, status=400)
    limit = int(request.GET.get("limit", 10))

    query_vec = cast(embed(q), Vector)
    session = next(get_session())
    try:
        rows = session.scalars(
            select(Service)
            .order_by(Service.embeddings.cosine_distance(query_vec))
            .limit(limit)
        ).all()
        result = [
            {"id": s.id, "name": s.name, "domain_id": s.domain_id, "description": s.description}
            for s in rows
        ]
    finally:
        session.close()

    return JsonResponse(result, safe=False)
