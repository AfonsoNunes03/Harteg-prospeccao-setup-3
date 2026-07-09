#!/usr/bin/env python3
"""
apify_scraper.py — Busca leads via APIFY Google Maps Scraper, pontua e salva no SQLite.
Uso: python3 apify_scraper.py --segment "clinica odontologica" --location "Fortaleza CE" --limit 20
"""

import argparse
import json
import logging
import re
import sqlite3
import sys
from pathlib import Path

# Garante que lib.py e services/ sejam encontrados mesmo quando copiado
# para ~/.operacao-ia/scripts/ (a copia inclui a subpasta services/).
sys.path.insert(0, str(Path(__file__).parent))

from lib import (
    PROSPECTS_DB_PATH,
    PROSPECTING_LOGS_DIR,
    get_env,
    load_config,
    load_profile,
    ensure_structure,
    mask_phone,
)
from services import apify_service

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def setup_logging() -> logging.Logger:
    ensure_structure()
    PROSPECTING_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = PROSPECTING_LOGS_DIR / "scraper.log"
    logger = logging.getLogger("apify_scraper")
    logger.setLevel(logging.DEBUG)
    if not logger.handlers:
        fh = logging.FileHandler(log_path, encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        sh = logging.StreamHandler()
        sh.setLevel(logging.INFO)
        sh.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
        logger.addHandler(fh)
        logger.addHandler(sh)
    return logger


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS prospects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    business_name TEXT NOT NULL,
    phone TEXT UNIQUE,
    email TEXT,
    website TEXT,
    segment TEXT NOT NULL,
    location TEXT,
    rating REAL,
    reviews_count INTEGER DEFAULT 0,
    score REAL DEFAULT 0,
    temperature TEXT DEFAULT 'frio',
    potential TEXT DEFAULT '',
    price TEXT,
    contact_name TEXT DEFAULT '',
    source TEXT DEFAULT 'apify',
    current_step INTEGER DEFAULT 0,
    channel TEXT DEFAULT 'whatsapp',
    responded INTEGER DEFAULT 0,
    responded_at TEXT,
    converted INTEGER DEFAULT 0,
    converted_at TEXT,
    step1_sent_at TEXT, step2_sent_at TEXT, step3_sent_at TEXT,
    step4_sent_at TEXT, step5_sent_at TEXT, step6_sent_at TEXT, step7_sent_at TEXT,
    notes TEXT DEFAULT '',
    raw_data TEXT DEFAULT '{}',
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);
"""

def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(CREATE_TABLE_SQL)
    conn.commit()
    return conn


def phone_exists(conn: sqlite3.Connection, phone: str) -> bool:
    row = conn.execute("SELECT id FROM prospects WHERE phone = ?", (phone,)).fetchone()
    return row is not None


def insert_lead(conn: sqlite3.Connection, lead: dict) -> bool:
    """Insere lead no DB. Retorna True se inserido, False se duplicado."""
    try:
        conn.execute(
            """
            INSERT INTO prospects (
                business_name, phone, email, website, segment, location,
                rating, reviews_count, score, temperature, potential,
                price, contact_name, source, raw_data, created_at, updated_at
            ) VALUES (
                :business_name, :phone, :email, :website, :segment, :location,
                :rating, :reviews_count, :score, :temperature, :potential,
                :price, :contact_name, :source, :raw_data,
                datetime('now'), datetime('now')
            )
            """,
            lead,
        )
        conn.commit()
        return True
    except sqlite3.IntegrityError:
        return False


# ---------------------------------------------------------------------------
# Normalização e pontuação
# ---------------------------------------------------------------------------

def normalize_phone(raw: str):
    """Remove não-digitos, garante indicativo +351 (Portugal), 12 digitos no total."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    if not digits.startswith("351"):
        digits = "351" + digits
    if len(digits) == 12:
        return digits
    return None


def score_lead(item: dict) -> float:
    """Pontua lead de 0 a 10 com base nos fatores do spec."""
    score = 0.0
    phone = item.get("phone") or item.get("phoneUnformatted") or ""
    if normalize_phone(phone):
        score += 2
    if item.get("email"):
        score += 1
    website = item.get("website") or ""
    if not website or website.strip() in ("", "N/A", "n/a"):
        score += 2
    rating = item.get("totalScore") or item.get("rating")
    if rating is not None:
        if rating < 4.5:
            score += 1
        if rating >= 4.0:
            score += 1
    reviews = item.get("reviewsCount") or item.get("reviews_count") or 0
    if reviews > 50:
        score += 1
    if item.get("imageUrls") or item.get("images"):
        score += 1
    if item.get("openingHours") or item.get("temporaryClosedUntil") is not None:
        score += 1
    return round(min(score, 10), 1)


def temperature_from_score(score: float) -> str:
    if score >= 8:
        return "quente"
    if score >= 5:
        return "morno"
    return "frio"


def generate_potential(lead: dict) -> str:
    points = []
    if not lead.get("website"):
        points.append("Sem site próprio")
    rating = lead.get("rating")
    if rating is not None and rating < 4.5:
        points.append("espaco para crescer online")
    if lead.get("reviews_count", 0) > 50:
        points.append("negócio estabelecido com demanda")
    if lead.get("phone"):
        points.append("WhatsApp disponível")
    return ", ".join(points) if points else "perfil padrao"


def map_item_to_lead(item: dict, segment: str, location: str) -> dict:
    """Converte item da API APIFY para o formato do banco de dados."""
    raw_phone = (
        item.get("phone")
        or item.get("phoneUnformatted")
        or ""
    )
    phone = normalize_phone(raw_phone)

    rating = item.get("totalScore") or item.get("rating")
    reviews = item.get("reviewsCount") or 0
    website = item.get("website") or ""

    partial = {
        "phone": phone,
        "website": website if website else None,
        "rating": float(rating) if rating is not None else None,
        "reviews_count": int(reviews),
    }
    score = score_lead(item)
    temp = temperature_from_score(score)

    lead = {
        "business_name": item.get("title") or item.get("name") or "Sem nome",
        "phone": phone,
        "email": item.get("email") or None,
        "website": partial["website"],
        "segment": segment,
        "location": location,
        "rating": partial["rating"],
        "reviews_count": partial["reviews_count"],
        "score": score,
        "temperature": temp,
        "potential": "",
        "price": item.get("price") or None,
        "contact_name": "",
        "source": "apify",
        "raw_data": json.dumps(item, ensure_ascii=False),
    }
    lead["potential"] = generate_potential(lead)
    return lead


# ---------------------------------------------------------------------------
# APIFY API — delega tudo para services/apify_service.py (cliente isolado).
# As funções abaixo são wrappers finos que so acrescentam logging de domínio.
# ---------------------------------------------------------------------------

def start_apify_run(token: str, query: str, limit: int, logger: logging.Logger) -> str:
    logger.info("Iniciando APIFY run: query='%s', limit=%d", query, limit)
    run_id = apify_service.start_run(query, limit, token=token, country_code="pt", language="pt-PT")
    logger.info("Run iniciado: %s", run_id)
    return run_id


def wait_for_run(token: str, run_id: str, logger: logging.Logger) -> str:
    dataset_id = apify_service.wait_for_run(run_id, token=token)
    logger.info("Run SUCEDIDO. Dataset ID: %s", dataset_id)
    return dataset_id


def fetch_dataset_items(token: str, dataset_id: str, logger: logging.Logger) -> list:
    logger.info("Buscando itens do dataset %s...", dataset_id)
    items = apify_service.fetch_dataset_items(dataset_id, token=token)
    logger.info("%d itens retornados pelo dataset", len(items))
    return items


# ---------------------------------------------------------------------------
# Supabase sync (opcional)
# ---------------------------------------------------------------------------

def sync_lead_to_supabase(lead: dict, supabase_url: str, service_key: str, logger: logging.Logger):
    """Envia um lead para a tabela prospects no Supabase via REST API."""
    import urllib.request
    import urllib.error

    url = f"{supabase_url}/rest/v1/prospects"
    payload = {k: v for k, v in lead.items() if k != "raw_data"}
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Prefer": "resolution=ignore-duplicates",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            logger.debug("Supabase sync OK: %s (%s)", lead.get("business_name"), resp.status)
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        logger.warning("Supabase sync falhou para '%s': HTTP %d — %s",
                       lead.get("business_name"), exc.code, body_text[:200])
    except urllib.error.URLError as exc:
        logger.warning("Supabase sync timeout/conexão para '%s': %s",
                       lead.get("business_name"), exc.reason)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def print_summary(total: int, new: int, dupes: int, leads: list):
    print("\n" + "=" * 55)
    print("  RESUMO DA PROSPECCAO")
    print("=" * 55)
    print(f"  Leads encontrados : {total}")
    print(f"  Novos inseridos   : {new}")
    print(f"  Duplicados        : {dupes}")
    if leads:
        quente = sum(1 for l in leads if l["temperature"] == "quente")
        morno  = sum(1 for l in leads if l["temperature"] == "morno")
        frio   = sum(1 for l in leads if l["temperature"] == "frio")
        print(f"\n  Distribuição por temperatura:")
        print(f"    Quente (8-10) : {quente}")
        print(f"    Morno  (5-7)  : {morno}")
        print(f"    Frio   (0-4)  : {frio}")
        scores = [l["score"] for l in leads]
        print(f"\n  Score medio     : {sum(scores)/len(scores):.1f}")
    print("=" * 55 + "\n")


def main():
    parser = argparse.ArgumentParser(description="Busca leads via APIFY e salva no SQLite")
    parser.add_argument("--segment",       type=str, help="Segmento de negócio")
    parser.add_argument("--location",      type=str, help="Cidade/região")
    parser.add_argument("--limit",         type=int, default=20, help="Max de leads (padrao: 20)")
    parser.add_argument("--sync-supabase", action="store_true", help="Sincronizar com Supabase")
    args = parser.parse_args()

    logger = setup_logging()

    # Config
    try:
        config = load_config()
    except FileNotFoundError as exc:
        logger.error(str(exc))
        sys.exit(1)

    apify_token = get_env("APIFY_API_TOKEN")
    if not apify_token:
        logger.error("APIFY_API_TOKEN não encontrado em ~/.operacao-ia/.env")
        sys.exit(1)

    # Profile para defaults
    profile = load_profile()
    segment  = args.segment  or profile.get("default_segment", "")
    location = args.location or profile.get("default_location", "")

    if not segment:
        logger.error("--segment obrigatório (ou defina default_segment no perfil)")
        sys.exit(1)
    if not location:
        logger.error("--location obrigatório (ou defina default_location no perfil)")
        sys.exit(1)

    query = f"{segment} em {location}"
    logger.info("Iniciando busca: '%s' | limite: %d", query, args.limit)

    # Inicializa DB
    conn = init_db(PROSPECTS_DB_PATH)

    # Executa APIFY
    try:
        run_id     = start_apify_run(apify_token, query, args.limit, logger)
        dataset_id = wait_for_run(apify_token, run_id, logger)
        items      = fetch_dataset_items(apify_token, dataset_id, logger)
    except (RuntimeError, TimeoutError) as exc:
        logger.error("Falha na busca APIFY: %s", exc)
        sys.exit(1)

    # Supabase config
    supa_url = config.get("supabase_url", "")
    supa_key = config.get("supabase_service_role_key", "")

    # Processa e salva leads
    new_count  = 0
    dupe_count = 0
    saved_leads = []

    for item in items:
        lead = map_item_to_lead(item, segment, location)

        if not lead["phone"]:
            logger.debug("Lead sem telefone valido ignorado: %s", lead["business_name"])
            continue

        if phone_exists(conn, lead["phone"]):
            logger.debug("Duplicado ignorado: %s (%s)", lead["business_name"], mask_phone(lead["phone"]))
            dupe_count += 1
            continue

        inserted = insert_lead(conn, lead)
        if inserted:
            new_count += 1
            saved_leads.append(lead)
            logger.info(
                "Novo lead: %-35s | score=%.1f | temp=%-6s | %s",
                lead["business_name"][:35],
                lead["score"],
                lead["temperature"],
                mask_phone(lead["phone"]),
            )
            if args.sync_supabase and supa_url and supa_key:
                sync_lead_to_supabase(lead, supa_url, supa_key, logger)
        else:
            dupe_count += 1

    conn.close()
    print_summary(len(items), new_count, dupe_count, saved_leads)
    logger.info("Concluído: %d novos, %d duplicados", new_count, dupe_count)


# ---------------------------------------------------------------------------
# Entrypoint público para prospecting_engine.py
# ---------------------------------------------------------------------------

def run_search(config: dict, limit: int = 20, segment: str = "", location: str = "") -> int:
    """Executa busca APIFY e salva leads no SQLite. Retorna contagem de novos leads."""
    logger = setup_logging()

    apify_token = get_env("APIFY_API_TOKEN")
    if not apify_token:
        logger.error("APIFY_API_TOKEN não encontrado em ~/.operacao-ia/.env")
        return 0

    profile = load_profile()
    segment  = segment  or profile.get("default_segment", "") or (profile.get("target_segments") or [""])[0]
    if not location:
        location = profile.get("default_location", "") or profile.get("target_location", "")
        # target_location pode ser uma lista de cidades separadas por virgula
        # (rollout geografico faseado) — a Apify espera uma única localidade
        # por pesquisa, por isso usamos sempre a primeira desta lista.
        location = location.split(",")[0].strip() if location else ""

    if not segment or not location:
        logger.error("segment e location são obrigatórios para a busca")
        return 0

    query = f"{segment} em {location}"
    conn  = init_db(PROSPECTS_DB_PATH)
    supa_url = config.get("supabase_url", "")
    supa_key = config.get("supabase_service_role_key", "")

    try:
        run_id     = start_apify_run(apify_token, query, limit, logger)
        dataset_id = wait_for_run(apify_token, run_id, logger)
        items      = fetch_dataset_items(apify_token, dataset_id, logger)
    except (RuntimeError, TimeoutError) as exc:
        logger.error("Falha na busca APIFY: %s", exc)
        conn.close()
        return 0

    new_count  = 0
    saved_leads = []

    for item in items:
        lead = map_item_to_lead(item, segment, location)
        if not lead["phone"]:
            continue
        if phone_exists(conn, lead["phone"]):
            continue
        if insert_lead(conn, lead):
            new_count += 1
            saved_leads.append(lead)
            if supa_url and supa_key:
                sync_lead_to_supabase(lead, supa_url, supa_key, logger)

    conn.close()
    logger.info("run_search concluído: %d novos leads de '%s'", new_count, query)
    return new_count


if __name__ == "__main__":
    main()
