#!/usr/bin/env python3
"""
Etapa 3 — Verificar e configurar canais de disparo: WhatsApp (Evolution API)
e Email (Resend) + instalar rate limiter.
Harteg Prospeção Automatizada
"""

import getpass
import json
import os
import shutil
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))
from lib import (
    CONFIG_PATH,
    PLATFORM,
    RATE_LIMITS_PATH,
    SCRIPTS_DIR,
    ensure_structure,
    load_config,
    mark_checkpoint,
    now_iso,
    save_config,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def progress_bar():
    print("\n[███░░░░░░░] Etapa 3 de 9 — Configurar Canais de Disparo\n")


def ask(prompt, default=None):
    if default:
        answer = input(f"{prompt} [{default}]: ").strip()
        return answer or default
    answer = input(f"{prompt}: ").strip()
    return answer


def _get(url, headers=None):
    """GET request; retorna (status_code, body_dict).

    Inclui sempre um User-Agent: sem ele, APIs atras da Cloudflare (como a
    Resend) bloqueiam o pedido com 403 "error code: 1010" (deteção de bot
    pelo User-Agent por omissao do urllib) antes mesmo de chegar ao serviço —
    o erro real (ex: chave restrita) fica escondido atras desse bloqueio.
    """
    merged_headers = {"User-Agent": "Harteg/1.0"}
    merged_headers.update(headers or {})
    req = urllib.request.Request(url, headers=merged_headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
            return resp.status, body
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode())
        except Exception:
            body = {}
        return e.code, body
    except Exception as e:
        return None, {"error": str(e)}


# ---------------------------------------------------------------------------
# WhatsApp — Evolution API
# ---------------------------------------------------------------------------

def test_evolution(url, key):
    """Testa conexão com Evolution API. Retorna True se 200."""
    url = url.rstrip("/")
    status, body = _get(
        f"{url}/instance/fetchInstances",
        headers={"apikey": key},
    )
    return status == 200, body


def _detect_instance(instances_body):
    """Detecta ou solicita o nome da instancia Evolution API."""
    if isinstance(instances_body, list):
        instances = instances_body
    elif isinstance(instances_body, dict):
        raw = instances_body.get("data") or instances_body.get("instances") or []
        instances = raw if isinstance(raw, list) else []
    else:
        instances = []

    names = []
    for inst in instances:
        if isinstance(inst, dict):
            name = (
                inst.get("name")
                or inst.get("instanceName")
                or (inst.get("instance") or {}).get("instanceName", "")
            )
            if name:
                names.append(str(name))

    if not names:
        print("  Não foi possível detectar instancias automaticamente.")
        return ask("  Nome da instancia Evolution API (ex: andressa)").strip()

    if len(names) == 1:
        print(f"  Instancia detectada automaticamente: {names[0]}")
        return names[0]

    print("\n  Instancias disponíveis:")
    for i, name in enumerate(names, 1):
        print(f"    {i}. {name}")

    while True:
        choice = ask(f"  Número da instancia (1-{len(names)})", "1")
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(names):
                return names[idx]
        except ValueError:
            pass
        print("  Opção inválida. Tente novamente.")


def setup_whatsapp(config):
    print("--- WhatsApp (Evolution API) ---\n")

    # Mesma estrutura aninhada usada pelo Setup 1 (install_evolution.py) e pelo
    # Guardian do Setup 2: config["evolution"] = {base_url, api_key, instance_name}.
    # NUNCA usar chaves soltas (evolution_api_url/evolution_api_key) — quebrava
    # a deteção de credenciais já configuradas nas etapas anteriores.
    evolution = config.setdefault("evolution", {})
    url = evolution.get("base_url", "")
    key = evolution.get("api_key", "")

    if url and key:
        print(f"  Credenciais já encontradas no config.json.")
        print(f"  URL: {url}")
        print(f"  Key: ***{key[-4:]}")
        print("  Testando conexão...")
        ok, body = test_evolution(url, key)
        if ok:
            print("  WhatsApp conectado!\n")
            if not evolution.get("instance_name"):
                instance = _detect_instance(body)
                if instance:
                    evolution["instance_name"] = instance
                    print(f"  Instancia selecionada: {instance}\n")
            return config
        else:
            print(f"  Falha na conexão: {body}")
            reconfig = ask("  Deseja reconfigurar? (s/n)", "s").lower()
            if reconfig != "s":
                print("  Mantendo configuração atual.\n")
                return config
    else:
        print("  Credenciais da Evolution API não encontradas.\n")
        print("  Você precisa de uma instancia da Evolution API rodando.")
        print("  Exemplo de URL: http://localhost:8080 ou https://sua-api.com\n")

    # Coletar dados
    while True:
        url = ask("  URL da Evolution API (ex: http://localhost:8080)").rstrip("/")
        key = getpass.getpass("  API Key da Evolution API (oculto): ").strip()

        if not url or not key:
            print("  URL e Key são obrigatórios.")
            continue

        print("  Testando conexão...")
        ok, body = test_evolution(url, key)
        if ok:
            print("  WhatsApp conectado!\n")
            evolution["base_url"] = url
            evolution["api_key"] = key
            instance = _detect_instance(body)
            if instance:
                evolution["instance_name"] = instance
                print(f"  Instancia selecionada: {instance}\n")
            return config
        else:
            print(f"  Falha na conexão: {body}")
            retry = ask("  Tentar novamente? (s/n)", "s").lower()
            if retry != "s":
                print("  Pulando configuração do WhatsApp.\n")
                return config


# ---------------------------------------------------------------------------
# Email — Resend
# ---------------------------------------------------------------------------

def test_resend(key):
    """Testa a chave Resend. Retorna True se 200.

    Chaves Resend com permissão "so enviar" (a prática recomendada, já usada
    no Setup 1) devolvem 401 "restricted_api_key" em QUALQUER endpoint de
    leitura como /domains, mesmo com a chave correta. Tratamos esse caso
    específico como sucesso (a chave e válida, so não tem essa permissão) —
    qualquer outro erro (ex: chave inválida/revogada) continua a falhar.
    """
    status, body = _get(
        "https://api.resend.com/domains",
        headers={"Authorization": f"Bearer {key}"},
    )
    if status == 200:
        return True, body
    if status == 401 and isinstance(body, dict) and body.get("name") == "restricted_api_key":
        return True, body
    return False, body


def _prompt_resend_from(config):
    """Coleta e salva o remetente verificado do aluno.

    Mesma estrutura aninhada usada pelo Setup 1 (setup_email.py):
    config["email"] = {provider, api_key, from_email, ...}. NUNCA usar
    chaves soltas (resend_api_key/resend_from).

    A Resend rejeita (403) qualquer envio de domínio não verificado. Se o aluno
    ainda não tem domínio próprio verificado, usamos 'onboarding@resend.dev' —
    o único remetente que a Resend libera sem verificação. NUNCA um domínio de
    terceiros.
    """
    email = config.setdefault("email", {})
    current = email.get("from_email", "")
    if current:
        print(f"  Remetente de email atual: {current}\n")
        return config

    print("  Qual remetente aparecera nos seus emails?")
    print("  - Se você já verificou um domínio próprio na Resend, use algo como")
    print("    'contato@seudominio.com' ou 'Seu Nome <contato@seudominio.com>'.")
    print("  - Se ainda NÃO tem domínio verificado, deixe em branco para usar")
    print("    'onboarding@resend.dev' (remetente de teste liberado pela Resend).\n")
    from_addr = ask("  Remetente verificado (Enter = onboarding@resend.dev)").strip()
    if not from_addr:
        from_addr = "onboarding@resend.dev"
    email["from_email"] = from_addr
    print(f"  Remetente configurado: {from_addr}\n")
    return config


def setup_email(config):
    print("--- Email (Resend) ---\n")

    email = config.setdefault("email", {})
    key = email.get("api_key", "")

    if key:
        print(f"  Chave Resend já encontrada no config.json (***{key[-4:]})")
        print("  Testando conexão...")
        ok, body = test_resend(key)
        if ok:
            print("  Email conectado!\n")
            return _prompt_resend_from(config)
        else:
            print(f"  Falha na conexão: {body}")
            reconfig = ask("  Deseja reconfigurar? (s/n)", "s").lower()
            if reconfig != "s":
                print("  Mantendo configuração atual.\n")
                return config
    else:
        print("  Chave Resend não encontrada.\n")
        print("  Crie sua conta gratuita em https://resend.com")
        print("  Va em API Keys > Create API Key\n")

    # Coletar dados
    while True:
        key = getpass.getpass("  Cole sua Resend API Key (oculto): ").strip()

        if not key:
            print("  A chave não pode ser vazia.")
            continue

        print("  Testando conexão...")
        ok, body = test_resend(key)
        if ok:
            print("  Email conectado!\n")
            email["provider"] = "resend"
            email["api_key"] = key
            return _prompt_resend_from(config)
        else:
            print(f"  Falha na conexão: {body}")
            retry = ask("  Tentar novamente? (s/n)", "s").lower()
            if retry != "s":
                print("  Pulando configuração do Email.\n")
                return config


# ---------------------------------------------------------------------------
# Rate Limiter
# ---------------------------------------------------------------------------

def install_rate_limiter():
    print("--- Rate Limiter ---\n")

    # Copiar script
    src = ROOT_DIR / "scripts" / "rate_limiter.py"
    if src.exists():
        SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        dest = SCRIPTS_DIR / "rate_limiter.py"
        shutil.copy2(src, dest)
        print(f"  rate_limiter.py copiado para {dest}")
    else:
        print("  [aviso] scripts/rate_limiter.py não encontrado — pulando copia.")

    # Criar rate_limits.json inicial se não existir
    RATE_LIMITS_PATH.parent.mkdir(parents=True, exist_ok=True)

    if RATE_LIMITS_PATH.exists():
        print(f"  rate_limits.json já existe em {RATE_LIMITS_PATH}")
    else:
        today_str = date.today().isoformat()
        # Formato esperado pelo rate_limiter.py (_default_state)
        rate_limits = {
            "channels": {
                "whatsapp": {"limit": 30, "sent_today": 0, "date": today_str},
                "email": {"limit": 200, "sent_today": 0, "date": today_str},
            },
            "updated_at": today_str,
        }
        RATE_LIMITS_PATH.write_text(
            json.dumps(rate_limits, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"  rate_limits.json criado em {RATE_LIMITS_PATH}")

    print("  Limites configurados:")
    print("    WhatsApp : 30 msgs/dia | intervalo 60-120s")
    print("    Email    : 200 msgs/dia | intervalo 15-30s\n")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    progress_bar()

    ensure_structure()

    # Carregar config existente
    try:
        config = load_config()
    except FileNotFoundError:
        config = {}

    # Configurar canais
    config = setup_whatsapp(config)
    config = setup_email(config)

    # Salvar config atualizado
    save_config(config)
    if os.name != "nt" and CONFIG_PATH.exists():
        os.chmod(CONFIG_PATH, 0o600)
    print("  config.json atualizado.\n")

    # Instalar rate limiter
    install_rate_limiter()

    # Checkpoint
    evolution = config.get("evolution", {})
    has_wpp = bool(evolution.get("base_url") and evolution.get("api_key"))
    has_email = bool(config.get("email", {}).get("api_key"))
    detail = f"whatsapp={'ok' if has_wpp else 'skip'} email={'ok' if has_email else 'skip'}"
    mark_checkpoint("step_3_channels", "done", detail)

    print("[OK] Etapa 3 concluída — Canais de disparo configurados!\n")


if __name__ == "__main__":
    main()
