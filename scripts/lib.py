#!/usr/bin/env python3
"""
Utilitários compartilhados do Harteg Prospeção Automatizada.
Paths e configuração partilhados com o Atendimento IA e a Operação Robusta.
"""

import json
import os
import platform
from datetime import datetime
from pathlib import Path


PLATFORM = platform.system()  # "Darwin", "Windows", "Linux"

BASE_DIR = Path.home() / ".operacao-ia"

# .env de variaveis de ambiente (tokens de serviços: Apify, Firecrawl, etc.).
# Fica em BASE_DIR (~/.operacao-ia/.env), NÃO na pasta do repositorio: os
# scripts deste produto são copiados para ~/.operacao-ia/scripts/ e correm
# dali (LaunchAgents, automação diária), onde um .env relativo ao repositorio
# não seria encontrado. Guardar aqui garante o mesmo caminho quer o script
# corra a partir do repo (setup interativo) quer da copia instalada.
# Nunca vai para o git (fica fora da pasta do repositorio) e nunca e escrito
# em config.json.
ENV_PATH = BASE_DIR / ".env"
CONFIG_PATH = BASE_DIR / "config" / "config.json"
CHECKPOINT_PATH = BASE_DIR / "config" / "week3_checkpoint.json"
DATA_DIR = BASE_DIR / "data"
LOGS_DIR = BASE_DIR / "logs"
SCRIPTS_DIR = BASE_DIR / "scripts"
MISSION_CONTROL_DIR = BASE_DIR / "mission-control"
HEARTBEAT_DIR = LOGS_DIR / "heartbeat"

# Prospecting paths (Harteg Prospeção Automatizada)
PROSPECTING_DIR = BASE_DIR / "prospecting"
PROSPECTING_LEADS_DIR = PROSPECTING_DIR / "leads"
PROSPECTING_CAMPAIGNS_DIR = PROSPECTING_DIR / "campaigns"
PROSPECTING_DASHBOARDS_DIR = PROSPECTING_DIR / "dashboards"
PROSPECTING_TEMPLATES_DIR = PROSPECTING_DIR / "templates"
PROSPECTING_LOGS_DIR = LOGS_DIR / "prospecting"
PROSPECTING_PROFILE_PATH = BASE_DIR / "config" / "prospecting_profile.json"
PROSPECTS_DB_PATH = DATA_DIR / "prospects.db"
LEADS_JSON_PATH = PROSPECTING_DASHBOARDS_DIR / "leads.json"
DASHBOARD_HTML_PATH = PROSPECTING_DASHBOARDS_DIR / "prospecting-dashboard.html"
RATE_LIMITS_PATH = DATA_DIR / "rate_limits.json"


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def ensure_structure():
    for path in [
        DATA_DIR, LOGS_DIR, SCRIPTS_DIR, MISSION_CONTROL_DIR, HEARTBEAT_DIR,
        PROSPECTING_DIR, PROSPECTING_LEADS_DIR, PROSPECTING_CAMPAIGNS_DIR,
        PROSPECTING_DASHBOARDS_DIR, PROSPECTING_TEMPLATES_DIR, PROSPECTING_LOGS_DIR,
        BASE_DIR / "config",
    ]:
        path.mkdir(parents=True, exist_ok=True)


def load_config():
    if not CONFIG_PATH.exists():
        raise FileNotFoundError("config.json não encontrado em ~/.operacao-ia/config/")
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def save_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# .env do projeto (tokens de serviços externos: Apify, Firecrawl, etc.)
# Formato simples KEY=VALUE, sem dependências externas (sem python-dotenv).
# Nunca guardar estes tokens em config.json — o .env fica so no projeto,
# gitignored, e e escrito automaticamente pelos scripts de setup.
# ---------------------------------------------------------------------------

def _parse_dotenv(path):
    values = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_dotenv():
    """Le o .env do projeto e injeta as chaves em os.environ (sem sobrepor
    variaveis já definidas no ambiente real, que tem sempre prioridade)."""
    for key, value in _parse_dotenv(ENV_PATH).items():
        os.environ.setdefault(key, value)
    return _parse_dotenv(ENV_PATH)


def get_env(key, default=""):
    """Le uma variavel: primeiro do ambiente real, depois do .env do projeto."""
    if key in os.environ:
        return os.environ[key]
    return _parse_dotenv(ENV_PATH).get(key, default)


def save_env_var(key, value):
    """Escreve/atualiza uma variavel no .env do projeto, preservando as
    restantes linhas. Cria o ficheiro se não existir."""
    values = _parse_dotenv(ENV_PATH)
    values[key] = value
    lines = [f"{k}={v}" for k, v in values.items()]
    ENV_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.environ[key] = value
    if PLATFORM != "Windows":
        os.chmod(ENV_PATH, 0o600)


def load_checkpoint():
    if not CHECKPOINT_PATH.exists():
        return {"steps": {}, "updated_at": None}
    try:
        return json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"steps": {}, "updated_at": None}


def save_checkpoint(checkpoint):
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    checkpoint["updated_at"] = now_iso()
    CHECKPOINT_PATH.write_text(json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8")


def mark_checkpoint(step, status, detail=""):
    checkpoint = load_checkpoint()
    checkpoint.setdefault("steps", {})
    checkpoint["steps"][step] = {
        "status": status,
        "detail": detail,
        "updated_at": now_iso(),
    }
    save_checkpoint(checkpoint)


def load_profile():
    if not PROSPECTING_PROFILE_PATH.exists():
        return {}
    try:
        return json.loads(PROSPECTING_PROFILE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_profile(profile):
    PROSPECTING_PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROSPECTING_PROFILE_PATH.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def open_in_browser(filepath):
    """Abre arquivo no browser de forma cross-platform."""
    import subprocess
    path_str = str(filepath)
    if PLATFORM == "Darwin":
        subprocess.run(["open", path_str])
    elif PLATFORM == "Windows":
        subprocess.run(["start", path_str], shell=True)
    else:
        subprocess.run(["xdg-open", path_str])


def safe_filename(name):
    """Converte um nome de negócio num nome de ficheiro seguro (usado para
    guardar/ler a copy Groq de cada lead em PROSPECTING_TEMPLATES_DIR)."""
    return "".join(c if c.isalnum() else "_" for c in name).strip("_") or "lead"


def mask_phone(phone):
    """Mascara telefone: 3519***689"""
    if len(phone) >= 10:
        return phone[:4] + "***" + phone[-3:]
    return phone


def latest_heartbeat_snapshot():
    snapshots = {}
    for layer_name in ["watchdog", "heartbeat", "last_resort"]:
        path = HEARTBEAT_DIR / f"{layer_name}.json"
        if not path.exists():
            snapshots[layer_name] = None
            continue
        try:
            snapshots[layer_name] = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            snapshots[layer_name] = None
    return snapshots
