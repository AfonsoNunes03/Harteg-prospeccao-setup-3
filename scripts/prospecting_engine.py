#!/usr/bin/env python3
"""
prospecting_engine.py — Motor principal de prospeção automatizada.
Harteg Prospeção Automatizada.

Uso:
    python3 prospecting_engine.py --search
    python3 prospecting_engine.py --send
    python3 prospecting_engine.py --send --dry-run
    python3 prospecting_engine.py --mark-responded 351912345678
    python3 prospecting_engine.py --dashboard
    python3 prospecting_engine.py --daily
    python3 prospecting_engine.py --daily --limit 10
"""

import argparse
import json
import logging
import os
import random
import sqlite3
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

# Importa utilitarios compartilhados
sys.path.insert(0, str(Path(__file__).parent))
from lib import (
    DASHBOARD_HTML_PATH,
    LEADS_JSON_PATH,
    PROSPECTING_LOGS_DIR,
    PROSPECTING_TEMPLATES_DIR,
    PROSPECTS_DB_PATH,
    ensure_structure,
    get_env,
    load_config,
    load_profile,
    mask_phone,
    now_iso,
    open_in_browser,
    safe_filename,
)
from services import firecrawl_service, groq_service, playwright_service

# ---------------------------------------------------------------------------
# Importacoes opcionais (podem não existir ainda)
# ---------------------------------------------------------------------------
try:
    from apify_scraper import run_search as apify_run_search, init_db as apify_init_db  # type: ignore
except ImportError:
    apify_run_search = None  # type: ignore
    apify_init_db = None  # type: ignore

try:
    from rate_limiter import can_send, get_delay, record_send  # type: ignore
except ImportError:
    # Fallback simples se rate_limiter ainda não existir
    def can_send(*_args, **_kwargs):  # type: ignore
        return True

    def get_delay(*_args, **_kwargs):  # type: ignore
        return random.uniform(8, 20)

    def record_send(*_args, **_kwargs):  # type: ignore
        pass


# ---------------------------------------------------------------------------
# Configuração de logging
# ---------------------------------------------------------------------------

def _chmod_owner_only(path: Path) -> None:
    if os.name == "nt" or not path.exists():
        return
    os.chmod(path, 0o600)


def _setup_logging() -> logging.Logger:
    ensure_structure()
    log_file = PROSPECTING_LOGS_DIR / "engine.log"
    logger = logging.getLogger("prospecting_engine")
    logger.setLevel(logging.DEBUG)

    if not logger.handlers:
        # Handler para arquivo
        fh = logging.FileHandler(log_file, encoding="utf-8")
        _chmod_owner_only(log_file)
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter(
            "%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        ))
        logger.addHandler(fh)

        # Handler para stdout
        sh = logging.StreamHandler(sys.stdout)
        sh.setLevel(logging.INFO)
        sh.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
        logger.addHandler(sh)

    return logger

LOG = _setup_logging()


# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

def _get_conn() -> sqlite3.Connection:
    """Retorna conexão com schema canônico do apify_scraper (se disponível)."""
    if apify_init_db is not None:
        return apify_init_db(PROSPECTS_DB_PATH)
    # Fallback: schema mínimo caso apify_scraper não esteja presente
    PROSPECTS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(PROSPECTS_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS prospects (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            business_name   TEXT NOT NULL,
            phone           TEXT UNIQUE,
            email           TEXT,
            website         TEXT,
            segment         TEXT,
            location        TEXT,
            rating          REAL,
            reviews_count   INTEGER DEFAULT 0,
            score           REAL DEFAULT 0,
            temperature     TEXT DEFAULT 'frio',
            potential       TEXT DEFAULT '',
            current_step    INTEGER DEFAULT 0,
            responded       INTEGER DEFAULT 0,
            responded_at    TEXT,
            status          TEXT DEFAULT 'Novo',
            price           TEXT DEFAULT '',
            contact_name    TEXT DEFAULT '',
            created_at      TEXT DEFAULT (datetime('now')),
            updated_at      TEXT DEFAULT (datetime('now')),
            step1_sent_at   TEXT, step2_sent_at TEXT, step3_sent_at TEXT,
            step4_sent_at   TEXT, step5_sent_at TEXT, step6_sent_at TEXT,
            step7_sent_at   TEXT, last_sent_at  TEXT,
            channel         TEXT DEFAULT 'whatsapp',
            source          TEXT DEFAULT 'apify',
            raw_data        TEXT DEFAULT '{}',
            notes           TEXT DEFAULT ''
        )
    """)
    conn.commit()
    return conn


def _ensure_db(conn: sqlite3.Connection) -> None:
    """Compatibilidade — schema já criado em _get_conn."""
    pass


def _get_pending_prospects(conn: sqlite3.Connection, limit: int):
    """Retorna prospects por contactar (1o contacto ainda não enviado),
    priorizados por score. So um toque por lead — sem sequência de dias."""
    return conn.execute("""
        SELECT * FROM prospects
        WHERE current_step = 0
        ORDER BY score DESC
        LIMIT ?
    """, (limit,)).fetchall()


def _get_all_prospects(conn: sqlite3.Connection):
    """Retorna todos os prospects."""
    return conn.execute("SELECT * FROM prospects ORDER BY score DESC").fetchall()


def _advance_step(conn: sqlite3.Connection, prospect_id: int) -> None:
    """Regista o (único) primeiro contacto enviado a esta lead."""
    ts = now_iso()
    conn.execute(
        "UPDATE prospects SET step1_sent_at = ?, current_step = 1, updated_at = ? WHERE id = ?",
        (ts, ts, prospect_id),
    )
    conn.commit()


def _mark_responded(conn: sqlite3.Connection, phone: str) -> bool:
    """Marca um lead como respondido pelo telefone."""
    cur = conn.execute(
        "UPDATE prospects SET responded = 1, responded_at = ? WHERE phone = ?",
        (now_iso(), phone),
    )
    conn.commit()
    return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Envio via APIs externas
# ---------------------------------------------------------------------------

def _http_post(url: str, payload: dict, headers: dict) -> tuple[int, dict]:
    """POST JSON via urllib. Retorna (status_code, response_dict)."""
    body = json.dumps(payload).encode("utf-8")
    headers = {**headers, "User-Agent": "Harteg/1.0"}
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, {"raw": raw}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        LOG.error("HTTP %s ao chamar %s: %s", exc.code, url, raw[:300])
        return exc.code, {"error": raw}
    except Exception as exc:
        LOG.error("Erro de conexão em %s: %s", url, exc)
        return 0, {"error": str(exc)}


def _send_whatsapp(phone: str, message: str, config: dict, dry_run: bool) -> bool:
    """Envia mensagem via Evolution API."""
    if dry_run:
        LOG.info("  [DRY-RUN] WhatsApp -> %s | %d chars", mask_phone(phone), len(message))
        return True

    # Suporta formato flat (evolution_api_url) e nested (evolution.url)
    base_url = (config.get("evolution_api_url") or config.get("evolution", {}).get("base_url", "")).rstrip("/")
    instance = config.get("evolution_instance") or config.get("evolution", {}).get("instance_name", "")
    api_key = config.get("evolution_api_key") or config.get("evolution", {}).get("api_key", "")

    if not all([base_url, instance, api_key]):
        LOG.error("Configuração Evolution API incompleta (url/instance/api_key)")
        return False

    url = f"{base_url}/message/sendText/{instance}"
    headers = {
        "Content-Type": "application/json",
        "apikey": api_key,
    }
    payload = {"number": phone, "text": message}

    status, resp = _http_post(url, payload, headers)
    if status in (200, 201):
        LOG.info("  WhatsApp enviado -> %s", mask_phone(phone))
        return True
    else:
        LOG.error("  Falha WhatsApp -> %s | status=%s | resp=%s", mask_phone(phone), status, str(resp)[:200])
        return False


def _send_email(email: str, subject: str, body: str, config: dict, dry_run: bool) -> bool:
    """Envia email via Resend API."""
    if dry_run:
        LOG.info("  [DRY-RUN] Email -> %s | assunto: %s", email, subject)
        return True

    # Suporta formato flat (resend_api_key) e nested (resend.api_key)
    api_key = config.get("resend_api_key") or config.get("resend", {}).get("api_key", "")
    # Fallback = remetente de teste da Resend (único from liberado SEM verificar domínio).
    # NUNCA usar um domínio de terceiros aqui: a Resend rejeita com 403 se o domínio
    # não estiver verificado na conta do próprio aluno.
    from_addr = (
        config.get("resend_from")
        or config.get("resend", {}).get("from")
        or "onboarding@resend.dev"
    )

    if not api_key:
        LOG.error("Configuração Resend API incompleta (api_key)")
        return False

    url = "https://api.resend.com/emails"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {
        "from": from_addr,
        "to": [email],
        "subject": subject,
        "text": body,
    }

    status, resp = _http_post(url, payload, headers)
    if status in (200, 201):
        LOG.info("  Email enviado -> %s", email)
        return True
    else:
        if status == 403 and "@" in from_addr and not from_addr.endswith("@resend.dev"):
            LOG.error(
                "  Falha Email -> %s | 403: o remetente '%s' usa um domínio não "
                "verificado na sua conta Resend. Verifique seu domínio em "
                "resend.com/domains ou use 'onboarding@resend.dev' como remetente "
                "(campo resend_from no config.json).",
                email, from_addr,
            )
        else:
            LOG.error("  Falha Email -> %s | status=%s | resp=%s", email, status, str(resp)[:200])
        return False


# ---------------------------------------------------------------------------
# Ações principais
# ---------------------------------------------------------------------------

def action_search(config: dict, limit: int) -> None:
    """Busca novos leads via Apify. apify_scraper.run_search() já trata
    normalização, deduplicação por telefone e inserção no SQLite."""
    LOG.info("=== BUSCA DE LEADS (Apify) ===")

    if apify_run_search is None:
        LOG.warning("apify_scraper.py não encontrado. Pulando busca.")
        return

    try:
        inserted = apify_run_search(config=config, limit=limit)
    except Exception as exc:
        LOG.error("Erro ao executar busca Apify: %s", exc)
        return

    LOG.info("Busca concluída: %d lead(s) novo(s) inserido(s).", inserted)


# ---------------------------------------------------------------------------
# Copy personalizada por lead (Groq + auditoria real) — geração on-demand
# ---------------------------------------------------------------------------

def _load_lead_copy(business_name: str):
    """Le a copy já gerada para esta lead (Etapa 4 ou geração automática
    anterior). None se ainda não existir ou estiver incompleta."""
    path = PROSPECTING_TEMPLATES_DIR / f"{safe_filename(business_name)}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not data.get("whatsapp") or not (data.get("email") or {}).get("body"):
        return None
    return data


def _ensure_lead_copy(row: sqlite3.Row, profile: dict):
    """Garante que existe copy Groq real para esta lead antes do 1o contacto.
    Leads sem website não podem ser auditadas com dados reais — por isso não
    recebem copy nem são contactadas automaticamente (regra Harteg: nunca
    contactar sem analise real)."""
    business_name = row["business_name"]

    existing = _load_lead_copy(business_name)
    if existing:
        return existing

    website = row["website"] if "website" in row.keys() else None
    if not website:
        LOG.info("  Sem website para auditar — não gera copy automaticamente.")
        return None

    LOG.info("  Sem copy gerada — a auditar %s (%s)...", business_name, website)

    firecrawl_result = {}
    if get_env("FIRECRAWL_API_KEY"):
        try:
            firecrawl_result = firecrawl_service.analyze_website(website)
        except firecrawl_service.FirecrawlError as exc:
            LOG.warning("  Firecrawl falhou: %s", exc)

    playwright_result = {}
    try:
        if playwright_service.is_installed():
            playwright_result = playwright_service.audit_website(website, lead_key=business_name)
    except Exception as exc:
        LOG.warning("  Playwright falhou: %s", exc)

    audit = {"firecrawl": firecrawl_result, "playwright": playwright_result}

    try:
        copy = groq_service.generate_lead_copy(
            lead={"business_name": business_name, "website": website},
            audit=audit,
            agency_name=profile.get("agency_name", "Harteg"),
            sender_name=profile.get("sender_name", ""),
            price_range=profile.get("price_range", ""),
        )
    except groq_service.GroqError as exc:
        LOG.warning("  Groq falhou ao gerar copy: %s", exc)
        return None

    PROSPECTING_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = PROSPECTING_TEMPLATES_DIR / f"{safe_filename(business_name)}.json"
    out_path.write_text(
        json.dumps({"business_name": business_name, **copy}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    LOG.info("  Copy gerada e guardada em %s", out_path)
    return copy


def action_send(config: dict, dry_run: bool, limit: int) -> None:
    """Envia o 1o (e único) contacto aos prospects ainda não contactados,
    usando a copy real gerada por lead via Groq (nunca templates fixos ou
    estatisticas inventadas). Sem sequência de dias — so um toque por lead;
    follow-up fica manual, a partir do dashboard."""
    mode = "[DRY-RUN] " if dry_run else ""
    LOG.info("=== %sENVIO DO 1o CONTACTO ===", mode)

    profile = load_profile()
    conn = _get_conn()
    _ensure_db(conn)
    prospects = _get_pending_prospects(conn, limit)

    if not prospects:
        LOG.info("Nenhum prospect pendente de 1o contacto.")
        conn.close()
        return

    LOG.info("Prospects na fila: %d", len(prospects))
    sent_count = 0
    skip_count = 0

    for row in prospects:
        pid = row["id"]
        business_name = row["business_name"]
        phone = row["phone"] or ""
        email = row["email"] or ""
        channel = row["channel"] or "whatsapp"

        LOG.info("--- Lead: %s | Canal: %s ---", business_name, channel)

        copy = _ensure_lead_copy(row, profile)
        if not copy:
            LOG.warning("  Sem copy personalizada disponível. Pulando (sem contacto sem analise real).")
            skip_count += 1
            continue

        # Verifica rate limiter
        if not can_send(channel=channel):
            LOG.warning("  Rate limit atingido para canal '%s'. Parando.", channel)
            break

        ok = False

        if channel == "whatsapp" and phone:
            ok = _send_whatsapp(phone, copy["whatsapp"], config, dry_run)
        elif channel == "email" and email:
            ok = _send_email(email, copy["email"]["subject"], copy["email"]["body"], config, dry_run)
        elif phone:
            # Fallback para WhatsApp se canal indefinido mas ha telefone
            ok = _send_whatsapp(phone, copy["whatsapp"], config, dry_run)
        elif email:
            ok = _send_email(email, copy["email"]["subject"], copy["email"]["body"], config, dry_run)
        else:
            LOG.warning("  Lead sem contacto valido (phone/email). Pulando.")
            skip_count += 1
            continue

        if ok:
            if not dry_run:
                _advance_step(conn, pid)
                record_send(channel=channel)  # incrementa contador diário do rate limiter
            sent_count += 1
            LOG.info("  1o contacto enviado.")
        else:
            LOG.error("  Falha no envio.")

        # Delay aleatorio entre envios reais (dry-run não precisa — não ha
        # rate limit real a respeitar quando nada e mesmo enviado)
        if not dry_run:
            delay = get_delay(channel=channel)
            LOG.debug("  Aguardando %.1fs antes do próximo envio...", delay)
            time.sleep(delay)

    conn.close()
    LOG.info("=== Resultado: %d enviados | %d pulados ===", sent_count, skip_count)


# ---------------------------------------------------------------------------
# Dashboard HTML builder (dados embutidos inline — funciona em file://)
# ---------------------------------------------------------------------------

_DASHBOARD_TEMPLATE = """\
<!DOCTYPE html>
<html lang="pt-PT">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="300">
<title>Dashboard — __AGENCY_NAME__</title>
<style>
:root{--bg:#0a0a0f;--bg2:#111118;--bg3:#18181f;--border:#2a2a38;--accent:#8b5cf6;--accent2:#a855f7;--green:#10b981;--yellow:#f59e0b;--red:#ef4444;--text:#e2e8f0;--muted:#64748b;--card:#13131a}
*{margin:0;padding:0;box-sizing:border-box}
body{background:var(--bg);color:var(--text);font-family:'Inter',system-ui,sans-serif;min-height:100vh;padding:24px}
h1{font-size:20px;font-weight:800;color:white;margin-bottom:4px}
.sub{font-size:13px;color:var(--muted);margin-bottom:24px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:16px;margin-bottom:28px}
.card{background:var(--card);border:1px solid var(--border);border-radius:12px;padding:20px;border-top:3px solid var(--accent)}
.card.green{border-top-color:var(--green)}.card.yellow{border-top-color:var(--yellow)}
.clabel{font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}
.cval{font-size:28px;font-weight:800;color:white;margin:6px 0 2px}
table{width:100%;border-collapse:collapse;background:var(--card);border-radius:12px;overflow:hidden;border:1px solid var(--border)}
th{background:var(--bg3);padding:12px 16px;text-align:left;font-size:11px;color:var(--muted);text-transform:uppercase;letter-spacing:.5px}
td{padding:12px 16px;font-size:13px;border-top:1px solid var(--border)}
.seg{background:rgba(139,92,246,.15);color:#c4b5fd;padding:2px 8px;border-radius:12px;font-size:11px}
select.status-select{background:var(--bg3);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:4px 8px;font-size:12px;cursor:pointer}
.temp-quente{background:rgba(16,185,129,.15);color:#6ee7b7;padding:2px 8px;border-radius:12px;font-size:11px}
.temp-morno{background:rgba(245,158,11,.15);color:#fcd34d;padding:2px 8px;border-radius:12px;font-size:11px}
.temp-frio{background:rgba(100,116,139,.15);color:#94a3b8;padding:2px 8px;border-radius:12px;font-size:11px}
.score{font-weight:700}.score.high{color:#6ee7b7}.score.mid{color:#fcd34d}.score.low{color:#f87171}
.step-badge{background:rgba(139,92,246,.2);color:#c4b5fd;padding:2px 8px;border-radius:8px;font-size:11px}
</style>
</head>
<body>
<h1>Painel de Prospeção — __AGENCY_NAME__</h1>
<p class="sub" id="subtitle">Atualizado em __UPDATED__</p>
<div class="cards">
  <div class="card"><div class="clabel">Total</div><div class="cval" id="c-total">-</div></div>
  <div class="card green"><div class="clabel">Quentes</div><div class="cval" id="c-quente">-</div></div>
  <div class="card yellow"><div class="clabel">Mornos</div><div class="cval" id="c-morno">-</div></div>
  <div class="card"><div class="clabel">Frios</div><div class="cval" id="c-frio">-</div></div>
  <div class="card"><div class="clabel">Contactados</div><div class="cval" id="c-seq">-</div></div>
  <div class="card green"><div class="clabel">Responderam</div><div class="cval" id="c-resp">-</div></div>
</div>
<table id="leads-table">
  <thead><tr>
    <th>#</th><th>Nome</th><th>Segmento</th><th>Telefone</th><th>Email</th>
    <th>Score</th><th>Temperatura</th><th>Potencial</th><th>Contacto</th><th>Status</th>
  </tr></thead>
  <tbody id="leads-tbody"></tbody>
</table>
<script>
const LEADS_DATA = __LEADS_JSON__;
const STATUS_KEY = 'prospecting_status';
const STATUS_OPTIONS = ['Novo','Contactado','Respondeu','Sem Interesse','Convertido'];
function loadStatuses(){try{return JSON.parse(localStorage.getItem(STATUS_KEY)||'{}');}catch(e){return{};}}
function saveStatus(id,value){const all=loadStatuses();all[id]=value;localStorage.setItem(STATUS_KEY,JSON.stringify(all));}
function maskPhone(p){if(!p)return'-';const s=String(p);return s.length>=10?s.slice(0,4)+'***'+s.slice(-3):s;}
function scoreClass(s){return s>=7?'high':s>=4?'mid':'low';}
function tempBadge(t){const v=(t||'').toLowerCase();if(v==='quente')return'<span class="temp-quente">Quente</span>';if(v==='morno')return'<span class="temp-morno">Morno</span>';return'<span class="temp-frio">Frio</span>';}
(function(){
  const leads=LEADS_DATA;
  const statuses=loadStatuses();
  const sorted=[...leads].sort((a,b)=>(b.score||0)-(a.score||0));
  let totals={quente:0,morno:0,frio:0,seq:0,resp:0};
  sorted.forEach(l=>{const t=(l.temperature||'').toLowerCase();if(t==='quente')totals.quente++;else if(t==='morno')totals.morno++;else totals.frio++;});
  const tbody=document.getElementById('leads-tbody');
  sorted.forEach((lead,idx)=>{
    const id=lead.phone||idx;
    const cur=statuses[id]||lead.status||'Novo';
    if(cur==='Contactado')totals.seq++;
    if(cur==='Respondeu')totals.resp++;
    const contactado=(lead.current_step||0)>0;
    const opts=STATUS_OPTIONS.map(o=>`<option value="${o}"${o===cur?' selected':''}>${o}</option>`).join('');
    const tr=document.createElement('tr');
    tr.innerHTML=`<td>${idx+1}</td><td style="font-weight:600">${lead.business_name||'-'}</td><td><span class="seg">${lead.segment||'-'}</span></td><td>${maskPhone(lead.phone)}</td><td style="color:var(--muted)">${lead.email||'-'}</td><td><span class="score ${scoreClass(lead.score||0)}">${lead.score||0}</span></td><td>${tempBadge(lead.temperature)}</td><td style="color:var(--muted);font-size:12px">${lead.potential||'-'}</td><td><span class="step-badge">${contactado?'Contactado':'Por contactar'}</span></td><td><select class="status-select" onchange="saveStatus('${id}',this.value)">${opts}</select></td>`;
    tbody.appendChild(tr);
  });
  document.getElementById('c-total').textContent=sorted.length;
  document.getElementById('c-quente').textContent=totals.quente;
  document.getElementById('c-morno').textContent=totals.morno;
  document.getElementById('c-frio').textContent=totals.frio;
  document.getElementById('c-seq').textContent=totals.seq;
  document.getElementById('c-resp').textContent=totals.resp;
  document.getElementById('subtitle').textContent='Atualizado em __UPDATED__ — '+sorted.length+' leads';
})();
</script>
</body>
</html>"""


def _build_dashboard_html(agency_name: str, leads_data: list) -> str:
    """Gera HTML do dashboard com leads embutidos inline (sem fetch — funciona em file://)."""
    from datetime import datetime as _dt
    updated = _dt.now().strftime("%d/%m/%Y %H:%M")
    leads_json = (
        json.dumps(leads_data, ensure_ascii=False)
        .replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("]]>", "]\\]>")
    )
    html = _DASHBOARD_TEMPLATE.replace("__AGENCY_NAME__", agency_name)
    html = html.replace("__UPDATED__", updated)
    html = html.replace("__LEADS_JSON__", leads_json)
    return html


def action_dashboard(config: dict) -> None:
    """Gera leads.json e HTML com dados embutidos inline; abre no browser."""
    LOG.info("=== GERANDO DASHBOARD ===")

    conn = _get_conn()
    _ensure_db(conn)
    rows = _get_all_prospects(conn)
    conn.close()

    profile = load_profile()
    default_price = profile.get("price_range", "")

    leads = []
    for row in rows:
        last_sent = row["step1_sent_at"] or ""
        if row["converted"]:
            status = "Convertido"
        elif row["responded"]:
            status = "Respondeu"
        elif (row["current_step"] or 0) > 0:
            status = "Contactado"
        else:
            status = "Novo"

        leads.append({
            "business_name": row["business_name"],
            "phone": row["phone"] or "",
            "email": row["email"] or "",
            "segment": row["segment"] or "",
            "score": float(row["score"] or 0),
            "temperature": row["temperature"] or "frio",
            "potential": row["potential"] or "",
            "current_step": int(row["current_step"] or 0),
            "responded": bool(row["responded"]),
            "status": status,
            "price": row["price"] or default_price,
            "last_sent_at": last_sent,
            "created_at": row["created_at"] or "",
            "channel": row["channel"] or "whatsapp",
        })

    LEADS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    LEADS_JSON_PATH.write_text(
        json.dumps(leads, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _chmod_owner_only(LEADS_JSON_PATH)
    LOG.info("leads.json gerado: %d prospects | %s", len(leads), LEADS_JSON_PATH)

    # Regenera HTML com dados embutidos (sem fetch — funciona em file://)
    agency_name = profile.get("agency_name", "Agência IA")
    html = _build_dashboard_html(agency_name, leads)
    DASHBOARD_HTML_PATH.parent.mkdir(parents=True, exist_ok=True)
    DASHBOARD_HTML_PATH.write_text(html, encoding="utf-8")
    _chmod_owner_only(DASHBOARD_HTML_PATH)
    LOG.info("Dashboard HTML regenerado: %d leads embutidos | %s", len(leads), DASHBOARD_HTML_PATH)

    LOG.info("Abrindo dashboard no browser: %s", DASHBOARD_HTML_PATH)
    open_in_browser(DASHBOARD_HTML_PATH)


def action_mark_responded(phone: str) -> None:
    """Marca um lead como respondido pelo número de telefone."""
    LOG.info("=== MARCAR COMO RESPONDIDO ===")
    conn = _get_conn()
    _ensure_db(conn)
    found = _mark_responded(conn, phone)
    conn.close()

    if found:
        LOG.info("Lead %s marcado como respondido.", mask_phone(phone))
        print(f"Confirmado: {mask_phone(phone)} marcado como respondido em {now_iso()}")
    else:
        LOG.warning("Nenhum lead encontrado com o telefone: %s", mask_phone(phone))
        print(f"Aviso: nenhum lead encontrado com o telefone {phone}")


def action_daily(config: dict, dry_run: bool, limit: int) -> None:
    """Rotina diária: busca + envio + dashboard."""
    LOG.info("======= ROTINA DIÁRIA =======")
    LOG.info("Inicio: %s | limit=%d | dry_run=%s", now_iso(), limit, dry_run)

    action_search(config, limit)
    action_send(config, dry_run, limit)
    action_dashboard(config)

    LOG.info("======= ROTINA CONCLUÍDA =======")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Motor de prospeção automatizada — Harteg Prospeção Automatizada"
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--search",
        action="store_true",
        help="Busca novos leads via Apify",
    )
    group.add_argument(
        "--send",
        action="store_true",
        help="Executa disparos (WhatsApp + Email)",
    )
    group.add_argument(
        "--dashboard",
        action="store_true",
        help="Gera leads.json e abre o dashboard",
    )
    group.add_argument(
        "--mark-responded",
        metavar="PHONE",
        dest="mark_responded",
        help="Marca um lead como respondido pelo telefone",
    )
    group.add_argument(
        "--daily",
        action="store_true",
        help="Rotina completa: busca + envio + dashboard",
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Simula sem enviar mensagens reais",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        metavar="N",
        help="Número máximo de leads por execução (default: 20)",
    )

    args = parser.parse_args()

    # Garante estrutura de diretorios
    ensure_structure()

    # Carrega config
    try:
        config = load_config()
    except FileNotFoundError as exc:
        LOG.error("%s", exc)
        LOG.error("Execute primeiro: python3 setup_config.py")
        sys.exit(1)

    # Roteia para a ação correta
    if args.search:
        action_search(config, args.limit)

    elif args.send:
        action_send(config, args.dry_run, args.limit)

    elif args.dashboard:
        action_dashboard(config)

    elif args.mark_responded:
        action_mark_responded(args.mark_responded)

    elif args.daily:
        action_daily(config, args.dry_run, args.limit)


if __name__ == "__main__":
    main()
