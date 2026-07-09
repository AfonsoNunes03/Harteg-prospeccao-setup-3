#!/usr/bin/env python3
"""
firecrawl_service.py — Cliente isolado para a API do Firecrawl.

Responsabilidade: transformar uma página web em Markdown limpo e preparar
contexto de auditoria (resumo, serviços identificados, CTAs, problemas de
copy, oportunidades de melhoria) para os agentes de IA usarem depois na
geração de diagnóstico, score e mensagem personalizada (Etapa 4 — Copy).

A extração estruturada e feita pelo próprio Firecrawl (formato "json" com
schema + prompt), não por uma chamada extra a um LLM aqui — este modulo so
fala com a API do Firecrawl.

A chave nunca e passada como argumento fixo no código: vem sempre de
FIRECRAWL_API_KEY em ~/.operacao-ia/.env (ver lib.get_env / lib.save_env_var).
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import get_env

FIRECRAWL_BASE_URL = "https://api.firecrawl.dev/v2"

# Schema da auditoria de conteudo pedida a Firecrawl (extraida via LLM deles,
# não aqui). Os nomes dos campos já saem em portugues para irem direto para
# o dashboard/CRM.
AUDIT_SCHEMA = {
    "type": "object",
    "properties": {
        "resumo": {"type": "string"},
        "servicos_identificados": {"type": "array", "items": {"type": "string"}},
        "ctas_encontrados": {"type": "array", "items": {"type": "string"}},
        "problemas_de_copy": {"type": "array", "items": {"type": "string"}},
        "oportunidades_de_melhoria": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["resumo"],
}

AUDIT_PROMPT = (
    "Analisa este website de um negócio local em Portugal do ponto de vista de "
    "marketing digital e presenca online. Extrai: um resumo curto do negócio; "
    "os serviços que oferece; as chamadas-para-ação (CTAs) que encontras; "
    "problemas de copy/comunicação (ex: falta de clareza, sem oferta clara, "
    "texto genérico, sem benefícios); e oportunidades concretas de melhoria "
    "(ex: falta de WhatsApp visível, sem formulário de contacto, sem prova "
    "social/testemunhos, SEO local fraco, sem chamada para marcação)."
)


class FirecrawlError(RuntimeError):
    """Erro genérico de comunicação com o Firecrawl."""


def get_key():
    return get_env("FIRECRAWL_API_KEY")


def _post(path, payload, key=None):
    key = key or get_key()
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
    }
    req = urllib.request.Request(f"{FIRECRAWL_BASE_URL}{path}", data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise FirecrawlError(f"HTTP {exc.code} em {path}: {body_text[:300]}") from exc
    except urllib.error.URLError as exc:
        raise FirecrawlError(f"Erro de conexão em {path}: {exc.reason}") from exc


def validate_key(key=None):
    """Confirma que a chave e válida com um scrape leve a uma página fixa."""
    key = key or get_key()
    if not key:
        return False
    try:
        result = _post("/scrape", {"url": "https://example.com", "formats": ["markdown"]}, key=key)
        return bool(result.get("success"))
    except FirecrawlError:
        return False


def analyze_website(url, key=None):
    """Faz scrape de uma URL e devolve markdown limpo + auditoria estruturada,
    pronta a guardar no dashboard/CRM como contexto para a lead."""
    payload = {
        "url": url,
        "onlyMainContent": True,
        "formats": [
            "markdown",
            {"type": "json", "schema": AUDIT_SCHEMA, "prompt": AUDIT_PROMPT},
        ],
    }
    result = _post("/scrape", payload, key=key)
    data = result.get("data", {})
    metadata = data.get("metadata", {})
    # Nomes do campo com a extração estruturada variam consoante a versão da
    # API (json / answer) — aceitamos ambos defensivamente.
    audit = data.get("json") or data.get("answer") or {}

    return {
        "url": url,
        "título": metadata.get("title", ""),
        "descrição": metadata.get("description", ""),
        "markdown": data.get("markdown", ""),
        "resumo": audit.get("resumo", ""),
        "servicos_identificados": audit.get("servicos_identificados", []),
        "ctas_encontrados": audit.get("ctas_encontrados", []),
        "problemas_de_copy": audit.get("problemas_de_copy", []),
        "oportunidades_de_melhoria": audit.get("oportunidades_de_melhoria", []),
        "paginas_analisadas": 1,
    }
