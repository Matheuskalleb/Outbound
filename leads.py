"""Fase 2: ICP -> lista de leads. Provedor Apollo, com fallback mock."""
import os

import httpx

from .schemas import ICP, Lead

# Confirme endpoint e parâmetros na doc atual da Apollo antes de ir a produção.
APOLLO_URL = "https://api.apollo.io/api/v1/mixed_people/search"


def _mock_leads(icp: ICP, limit: int) -> list[Lead]:
    titles = icp.target_titles or ["Head of Growth"]
    out = []
    for i in range(min(limit, 10)):
        out.append(
            Lead(
                name=f"Lead Exemplo {i + 1}",
                title=titles[i % len(titles)],
                company=f"Empresa {i + 1}",
                company_domain=f"empresa{i + 1}.example.com",
                email=None,
                source="mock",
            )
        )
    return out


def _apollo_leads(icp: ICP, limit: int, api_key: str) -> list[Lead]:
    payload = {
        "person_titles": icp.target_titles,
        "organization_num_employees_ranges": icp.company_size_ranges,
        "q_organization_keyword_tags": icp.keywords + icp.target_industries,
        "per_page": limit,
        "page": 1,
    }
    r = httpx.post(
        APOLLO_URL,
        json=payload,
        headers={"X-Api-Key": api_key, "Content-Type": "application/json"},
        timeout=30,
    )
    r.raise_for_status()
    people = r.json().get("people", [])
    leads = []
    for p in people[:limit]:
        org = p.get("organization") or {}
        leads.append(
            Lead(
                name=p.get("name") or "",
                title=p.get("title") or "",
                company=org.get("name") or "",
                company_domain=org.get("primary_domain"),
                email=p.get("email"),
                linkedin_url=p.get("linkedin_url"),
                source="apollo",
            )
        )
    return leads


def find_leads(icp: ICP, limit: int = 25) -> list[Lead]:
    key = os.getenv("APOLLO_API_KEY")
    if key:
        return _apollo_leads(icp, limit, key)
    return _mock_leads(icp, limit)
