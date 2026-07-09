#!/usr/bin/env python3
"""
Etapa 4 — Gerador de Copy Personalizada por Lead
Harteg Operacao Robusta — Setup 3

Gera mensagens de WhatsApp e Email genuinamente personalizadas por lead,
usando os dados reais da auditoria (Firecrawl + Playwright) da Etapa 2 e um
modelo de IA (Groq, gratuito). Nunca usa templates fixos por segmento nem
estatisticas/casos de estudo inventados — cada mensagem menciona um ponto
especifico observado no website real da lead.
"""

import getpass
import json
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from lib import (
    PROSPECTING_LEADS_DIR,
    PROSPECTING_TEMPLATES_DIR,
    SCRIPTS_DIR,
    get_env,
    load_profile,
    mark_checkpoint,
    save_env_var,
)
from services import groq_service

ENRICHED_LEADS_PATH = PROSPECTING_LEADS_DIR / "leads_enriquecidas_teste.json"


def ask(prompt, default=None):
    display = prompt if default is None else f"{prompt} [default: {default}]"
    try:
        value = input(f"  {display}: ").strip()
        return value if value else (default or "")
    except (KeyboardInterrupt, EOFError):
        print()
        print("  Setup cancelado.")
        sys.exit(0)


def ask_yn(prompt, default="s"):
    return ask(f"{prompt} (s/n)", default).lower() in ("s", "sim", "y", "yes")


# ---------------------------------------------------------------------------
# 1. Groq API Key
# ---------------------------------------------------------------------------

def setup_groq_key():
    print("O Groq e o motor de IA (gratuito) que escreve a copy personalizada —")
    print("le a auditoria real de cada lead e escreve uma mensagem a medida,")
    print("sem estatisticas inventadas.")
    print()

    existing = get_env("GROQ_API_KEY")
    if existing:
        print(f"  Chave Groq ja configurada (***{existing[-4:]})")
        if ask_yn("  Manter a chave atual?"):
            return existing
    else:
        print("  Passos para criar a tua conta gratuita no Groq:")
        print("    1. Acede a https://console.groq.com")
        print("    2. Cria conta com email ou Google")
        print("    3. Vai a API Keys > Create API Key")
        print("    4. Copia a chave e cola abaixo")
        print()

    key = ""
    while not key:
        key = getpass.getpass("  Cola a tua Groq API Key (oculto): ").strip()
        if not key:
            print("  A chave nao pode ser vazia.")
            continue
        print("  A validar chave...")
        if groq_service.validate_key(key):
            print("  ✅ Chave valida!")
        else:
            print("  ❌ Chave invalida ou sem ligacao. Verifica e tenta de novo.")
            key = ""

    save_env_var("GROQ_API_KEY", key)
    print("  ✅ GROQ_API_KEY guardado em ~/.operacao-ia/.env")
    return key


# ---------------------------------------------------------------------------
# 2. Instalar servico no ~/.operacao-ia/scripts/ (para o Motor de Campanhas)
# ---------------------------------------------------------------------------

def install_groq_service():
    services_src = ROOT_DIR / "scripts" / "services"
    services_dest = SCRIPTS_DIR / "services"
    if services_src.exists():
        SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        shutil.copytree(services_src, services_dest, dirs_exist_ok=True)
    print(f"  ✅ Servico Groq instalado em {services_dest}")


# ---------------------------------------------------------------------------
# 3. Gerar copy real por lead
# ---------------------------------------------------------------------------

def load_enriched_leads():
    if not ENRICHED_LEADS_PATH.exists():
        return []
    try:
        return json.loads(ENRICHED_LEADS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []


def safe_filename(name):
    return "".join(c if c.isalnum() else "_" for c in name).strip("_") or "lead"


def generate_copy_for_leads(enriched_leads, profile):
    agency_name = profile.get("agency_name", "Harteg")
    sender_name = profile.get("sender_name", "")
    price_range = profile.get("price_range", "")

    PROSPECTING_TEMPLATES_DIR.mkdir(parents=True, exist_ok=True)
    generated = []

    for lead in enriched_leads:
        business_name = lead.get("business_name", "Lead")
        print(f"\n  A gerar copy para \"{business_name}\"...")
        try:
            copy = groq_service.generate_lead_copy(
                lead={"business_name": business_name, "website": lead.get("website", "")},
                audit=lead,
                agency_name=agency_name,
                sender_name=sender_name,
                price_range=price_range,
            )
        except groq_service.GroqError as exc:
            print(f"    ❌ Falha ao gerar copy: {exc}")
            continue

        out_path = PROSPECTING_TEMPLATES_DIR / f"{safe_filename(business_name)}.json"
        out_path.write_text(
            json.dumps({"business_name": business_name, **copy}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"    ✅ Copy guardada em {out_path}")
        generated.append((business_name, copy, out_path))

    return generated


def show_preview(generated):
    if not generated:
        return
    business_name, copy, _ = generated[0]
    print()
    print("  " + "-" * 50)
    print(f"  PREVIEW — {business_name}")
    print("  " + "-" * 50)
    print()
    print("  [WhatsApp]")
    print(f"  {copy['whatsapp']}")
    print()
    print(f"  [Email] Assunto: {copy['email']['subject']}")
    print(f"  {copy['email']['body']}")
    print()
    print("  " + "-" * 50)
    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print()
    print("[████░░░░░░] Etapa 4 de 9 — Gerador de Copy Personalizada")
    print()

    profile = load_profile()
    if not profile:
        print("  ERRO: Perfil nao encontrado. Executa primeiro: python3 setup/setup_profile.py")
        sys.exit(1)

    setup_groq_key()
    install_groq_service()

    enriched_leads = load_enriched_leads()
    if not enriched_leads:
        print()
        print("  ⚠️  Nao ha leads com auditoria (Firecrawl/Playwright) da Etapa 2.")
        print("     Executa primeiro: python3 setup/setup_prospecting_engine.py")
        print("     A copy sera gerada automaticamente para leads futuras pelo")
        print("     Motor de Campanhas (Etapa 6).")
        mark_checkpoint("step_4_copy", "partial", "sem leads auditadas para gerar copy de exemplo")
        return

    print(f"\n  A gerar copy personalizada para {len(enriched_leads)} lead(s) auditada(s)...")
    generated = generate_copy_for_leads(enriched_leads, profile)
    show_preview(generated)

    if generated:
        ask_yn("  A copy esta aprovada?")

    mark_checkpoint(
        "step_4_copy",
        "done",
        f"{len(generated)} copy(s) personalizada(s) gerada(s) via Groq",
    )

    print("  [OK] Etapa 4 concluida!")
    print()
    print("  Proximo passo: Etapa 5 — Dashboard de Prospecao")
    print("  Execute: python3 setup/setup_prospecting_crm.py")
    print()


if __name__ == "__main__":
    main()
