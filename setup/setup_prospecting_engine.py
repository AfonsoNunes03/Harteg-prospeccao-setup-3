#!/usr/bin/env python3
"""
Etapa 2 — Motor de Prospecao e Auditoria Inicial (Apify + Firecrawl + Playwright)
Harteg Operacao Robusta — Setup 3

Pipeline preparado nesta etapa:
    Apify        -> encontra leads (Google Maps / listagens publicas)
    Firecrawl    -> analisa o conteudo dos websites encontrados
    Playwright   -> testa visual/tecnicamente os websites (screenshots, sinais)
    (IA + dashboard fazem o diagnostico/copy/score nas etapas seguintes)

Nesta fase NAO se dispara nenhuma mensagem para leads/clientes — so recolha,
analise e auditoria, sempre com aprovacao humana antes de qualquer contacto.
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
    SCRIPTS_DIR,
    ensure_structure,
    get_env,
    load_profile,
    mark_checkpoint,
    save_env_var,
)
from services import apify_service, firecrawl_service, playwright_service

TEST_LEADS_LIMIT = 10
MAX_AUDITS_IN_TEST = 2  # quantas leads (com website) sao auditadas no teste inicial


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def progress_bar():
    print("\n[██░░░░░░░░] Etapa 2 de 9 — Motor de Prospecao e Auditoria Inicial\n")


def ask(prompt, default=None):
    if default:
        answer = input(f"{prompt} [{default}]: ").strip()
        return answer or default
    return input(f"{prompt}: ").strip()


def ask_yn(prompt, default="s"):
    answer = ask(f"{prompt} (s/n)", default).strip().lower()
    return answer in ("s", "sim", "y", "yes")


# ---------------------------------------------------------------------------
# 1. Apify
# ---------------------------------------------------------------------------

def setup_apify_token():
    print("O Apify e o robo que procura leads (empresas locais) no Google Maps")
    print("e listagens publicas — nome, telefone, email, website, avaliacoes.")
    print()

    existing = get_env("APIFY_API_TOKEN")
    if existing:
        print(f"  Token Apify ja configurado (***{existing[-4:]})")
        if ask_yn("  Manter o token atual?"):
            return existing
    else:
        print("  Passos para criar a tua conta gratuita no Apify:")
        print("    1. Acede a https://console.apify.com/sign-up")
        print("    2. Cria conta com email ou Google")
        print("    3. Depois do login vai a Settings > Integrations > API token")
        print("    4. Copia o token e cola abaixo")
        print()

    token = ""
    while not token:
        token = getpass.getpass("  Cola o teu Apify API Token (oculto): ").strip()
        if not token:
            print("  O token nao pode ser vazio.")
            continue
        print("  A validar token...")
        if apify_service.validate_token(token):
            print("  ✅ Token valido!")
        else:
            print("  ❌ Token invalido ou sem ligacao. Verifica e tenta de novo.")
            token = ""

    save_env_var("APIFY_API_TOKEN", token)
    print("  ✅ APIFY_API_TOKEN guardado em ~/.operacao-ia/.env")
    return token


# ---------------------------------------------------------------------------
# 2. Firecrawl
# ---------------------------------------------------------------------------

def setup_firecrawl_key():
    print()
    print("O Firecrawl analisa o conteudo dos websites encontrados pelo Apify —")
    print("transforma a pagina em texto limpo e identifica servicos, CTAs,")
    print("problemas de copy e oportunidades de melhoria.")
    print()

    existing = get_env("FIRECRAWL_API_KEY")
    if existing:
        print(f"  Chave Firecrawl ja configurada (***{existing[-4:]})")
        if ask_yn("  Manter a chave atual?"):
            return existing
    else:
        print("  Passos para criar a tua conta gratuita no Firecrawl:")
        print("    1. Acede a https://www.firecrawl.dev")
        print("    2. Cria conta gratuita")
        print("    3. Vai ao dashboard e copia a tua API key")
        print()

    key = ""
    while not key:
        key = getpass.getpass("  Cola a tua Firecrawl API Key (oculto): ").strip()
        if not key:
            print("  A chave nao pode ser vazia.")
            continue
        print("  A validar chave...")
        if firecrawl_service.validate_key(key):
            print("  ✅ Chave valida!")
        else:
            print("  ❌ Chave invalida ou sem ligacao. Verifica e tenta de novo.")
            key = ""

    save_env_var("FIRECRAWL_API_KEY", key)
    print("  ✅ FIRECRAWL_API_KEY guardado em ~/.operacao-ia/.env")
    return key


# ---------------------------------------------------------------------------
# 3. Playwright
# ---------------------------------------------------------------------------

def setup_playwright():
    print()
    print("O Playwright abre os websites das leads num navegador real para")
    print("testar visual e tecnicamente: screenshots desktop/mobile, botoes")
    print("de contacto, WhatsApp, formularios e erros basicos.")
    print()

    if playwright_service.is_installed():
        print("  ✅ Playwright e o browser Chromium ja estao instalados.")
        return True

    print("  ⚠️  O Playwright precisa de descarregar um browser (Chromium,")
    print("     ~150-300MB). Isto pode demorar alguns minutos.")
    if not ask_yn("  Instalar agora?"):
        print("  Instalacao adiada — a auditoria visual fica pendente.")
        return False

    print("  A instalar o pacote playwright...")
    import subprocess
    pip_result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "playwright"],
        capture_output=True, text=True,
    )
    if pip_result.returncode != 0:
        print(f"  ❌ Falha a instalar o pacote: {pip_result.stderr[:300]}")
        return False

    print("  A descarregar o browser Chromium...")
    ok, output = playwright_service.ensure_browsers_installed()
    if not ok:
        print(f"  ❌ Falha a instalar o Chromium: {output[:300]}")
        return False

    print("  ✅ Playwright e Chromium instalados com sucesso!")
    return True


# ---------------------------------------------------------------------------
# 4. Instalar servicos no ~/.operacao-ia/scripts/ (para a automacao diaria)
# ---------------------------------------------------------------------------

def install_services():
    """Copia apify_scraper.py, lib.py e a pasta services/ para
    ~/.operacao-ia/scripts/, de onde a automacao diaria (Etapa 7) vai correr."""
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)

    for name in ("apify_scraper.py", "lib.py"):
        src = ROOT_DIR / "scripts" / name
        if src.exists():
            shutil.copy2(src, SCRIPTS_DIR / name)

    services_src = ROOT_DIR / "scripts" / "services"
    services_dest = SCRIPTS_DIR / "services"
    if services_src.exists():
        shutil.copytree(services_src, services_dest, dirs_exist_ok=True)

    print(f"  ✅ Scripts e servicos instalados em {SCRIPTS_DIR}")


# ---------------------------------------------------------------------------
# 5. Primeiro teste: busca + auditoria de leads reais
# ---------------------------------------------------------------------------

def run_first_test(playwright_ready):
    print()
    print(f"  A preparar o primeiro teste com {TEST_LEADS_LIMIT} leads reais...")

    profile = load_profile()
    segments = profile.get("target_segments") or []
    location_raw = profile.get("target_location", "")
    # target_location pode ser uma lista de cidades separadas por virgula —
    # o teste inicial usa so a primeira, para ficar rapido e focado.
    first_location = location_raw.split(",")[0].strip() if location_raw else ""
    first_segment = segments[0] if segments else ""

    if not first_segment or not first_location:
        print("  ⚠️  Perfil de prospecao incompleto (Etapa 1). A saltar teste.")
        return []

    query = f"{first_segment} em {first_location}"
    print(f"  Consulta: \"{query}\" (limite {TEST_LEADS_LIMIT})")

    try:
        items = apify_service.search_google_maps(query, limit=TEST_LEADS_LIMIT, country_code="pt", language="pt-PT")
    except apify_service.ApifyError as exc:
        print(f"  ❌ Falha na busca Apify: {exc}")
        return []

    if not items:
        print("  Nenhum lead encontrado nesta consulta de teste.")
        return []

    # Reaproveita o scoring/normalizacao ja existente em apify_scraper.py
    import apify_scraper as scraper
    conn = scraper.init_db(scraper.PROSPECTS_DB_PATH)
    saved_leads = []
    for item in items:
        lead = scraper.map_item_to_lead(item, first_segment, first_location)
        if not lead["phone"] or scraper.phone_exists(conn, lead["phone"]):
            continue
        if scraper.insert_lead(conn, lead):
            saved_leads.append(lead)
    conn.close()

    print(f"  ✅ {len(saved_leads)} lead(s) nova(s) guardada(s) em prospects.db")

    # Auditoria (Firecrawl + Playwright) de ate MAX_AUDITS_IN_TEST leads com website
    leads_with_site = [l for l in saved_leads if l.get("website")][:MAX_AUDITS_IN_TEST]
    if not leads_with_site:
        print("  Nenhuma lead do teste tem website para auditar.")
        return saved_leads

    PROSPECTING_LEADS_DIR.mkdir(parents=True, exist_ok=True)
    enriched_path = PROSPECTING_LEADS_DIR / "leads_enriquecidas_teste.json"
    enriched = []

    for lead in leads_with_site:
        website = lead["website"]
        print(f"\n  A analisar \"{lead['business_name']}\" ({website})...")

        firecrawl_result = {"erro": "FIRECRAWL_API_KEY nao configurada"}
        if get_env("FIRECRAWL_API_KEY"):
            try:
                firecrawl_result = firecrawl_service.analyze_website(website)
                print("    ✅ Firecrawl: conteudo analisado")
            except firecrawl_service.FirecrawlError as exc:
                firecrawl_result = {"erro": str(exc)}
                print(f"    ⚠️  Firecrawl falhou: {exc}")

        playwright_result = {"erro": "Playwright nao instalado"}
        if playwright_ready:
            try:
                playwright_result = playwright_service.audit_website(website, lead_key=lead["business_name"])
                print("    ✅ Playwright: auditoria visual concluida")
            except Exception as exc:
                playwright_result = {"erro": str(exc)}
                print(f"    ⚠️  Playwright falhou: {exc}")

        enriched.append({
            "business_name": lead["business_name"],
            "website": website,
            "score_inicial": lead["score"],
            "temperatura": lead["temperature"],
            "firecrawl": firecrawl_result,
            "playwright": playwright_result,
        })

    enriched_path.write_text(json.dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  ✅ Diagnostico de {len(enriched)} lead(s) guardado em {enriched_path}")
    print("  (o Dashboard da Etapa 5 vai consumir este ficheiro)")

    return saved_leads


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    progress_bar()
    ensure_structure()

    print("Subtarefas desta etapa:")
    print("  1. Conta Apify + API Token")
    print("  2. Conta Firecrawl + API Key")
    print("  3. Instalar/configurar Playwright")
    print("  4. Instalar servicos (Apify, Firecrawl, Playwright)")
    print("  5. Primeiro teste com leads reais + auditoria inicial")
    print()

    setup_apify_token()
    setup_firecrawl_key()
    playwright_ready = setup_playwright()
    install_services()

    executar_teste = ask_yn(f"\n  Executar busca de teste com {TEST_LEADS_LIMIT} leads agora?")
    leads = run_first_test(playwright_ready) if executar_teste else []

    mark_checkpoint(
        "step_2_prospecting_engine",
        "done",
        f"Apify+Firecrawl+Playwright configurados; {len(leads)} leads no teste",
    )

    print("\n[OK] Etapa 2 concluida — motor de prospecao e auditoria pronto!\n")
    print("  Proximo passo: Etapa 3 — Canais de Disparo (WhatsApp + Email)")
    print("  Execute: python3 setup/setup_channels.py\n")


if __name__ == "__main__":
    main()
