#!/usr/bin/env python3
"""
apify_service.py — Cliente isolado para a API da Apify.

Responsabilidade única: falar com a Apify (validar token, correr Actors,
esperar resultados, buscar itens do dataset). Não sabe nada sobre prospects.db,
scoring ou o resto do domínio de prospecao — isso fica em apify_scraper.py.

O token nunca e passado como argumento fixo no código: vem sempre de
APIFY_API_TOKEN no .env do projeto (ver lib.get_env / lib.save_env_var).
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import get_env

APIFY_BASE_URL = "https://api.apify.com/v2"
GOOGLE_MAPS_ACTOR_ID = "nwua9Gu5YrADL7ZDj"
POLL_INTERVAL = 5
POLL_TIMEOUT = 300


class ApifyError(RuntimeError):
    """Erro genérico de comunicação com a Apify."""


def get_token():
    return get_env("APIFY_API_TOKEN")


def _http_json(method, url, body=None, token=None):
    token = token or get_token()
    data = json.dumps(body).encode("utf-8") if body else None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    sep = "&" if "?" in url else "?"
    full_url = f"{url}{sep}token={token}"
    req = urllib.request.Request(full_url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise ApifyError(f"HTTP {exc.code} em {url}: {body_text[:300]}") from exc
    except urllib.error.URLError as exc:
        raise ApifyError(f"Erro de conexão em {url}: {exc.reason}") from exc


def validate_token(token=None):
    """Confirma que o token e valido fazendo uma chamada leve e autenticada."""
    token = token or get_token()
    if not token:
        return False
    try:
        result = _http_json("GET", f"{APIFY_BASE_URL}/acts?limit=1", token=token)
        return "data" in result
    except ApifyError:
        return False


def start_run(query, limit, actor_id=GOOGLE_MAPS_ACTOR_ID, token=None, country_code="pt", language="pt-PT"):
    """Inicia um Actor da Apify (por omissao, o scraper do Google Maps)."""
    payload = {
        "searchStringsArray": [query],
        "maxCrawledPlacesPerSearch": limit,
        "language": language,
        "countryCode": country_code,
    }
    result = _http_json("POST", f"{APIFY_BASE_URL}/acts/{actor_id}/runs", body=payload, token=token)
    run_id = result.get("data", {}).get("id")
    if not run_id:
        raise ApifyError(f"Run ID não encontrado na resposta: {result}")
    return run_id


def wait_for_run(run_id, token=None, poll_timeout=POLL_TIMEOUT):
    """Espera o run terminar (polling). Devolve o dataset_id em caso de sucesso."""
    deadline = time.time() + poll_timeout
    while time.time() < deadline:
        result = _http_json("GET", f"{APIFY_BASE_URL}/actor-runs/{run_id}", token=token)
        status = result.get("data", {}).get("status", "")
        if status == "SUCCEEDED":
            return result["data"]["defaultDatasetId"]
        if status in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise ApifyError(f"Run {run_id} terminou com status: {status}")
        time.sleep(POLL_INTERVAL)
    raise ApifyError(f"Run {run_id} não terminou em {poll_timeout}s")


def fetch_dataset_items(dataset_id, token=None):
    """Busca todos os itens de um dataset da Apify."""
    url = f"{APIFY_BASE_URL}/datasets/{dataset_id}/items?format=json&clean=true"
    result = _http_json("GET", url, token=token)
    if isinstance(result, list):
        return result
    return result.get("items") or result.get("data") or []


def search_google_maps(query, limit=20, token=None, country_code="pt", language="pt-PT"):
    """Fluxo completo: inicia o Actor de Google Maps, espera e devolve os itens
    em bruto (dicts tal como a Apify devolve — sem scoring/normalização, isso
    e responsabilidade de quem chama, ex: apify_scraper.py)."""
    run_id = start_run(query, limit, token=token, country_code=country_code, language=language)
    dataset_id = wait_for_run(run_id, token=token)
    return fetch_dataset_items(dataset_id, token=token)
