#!/usr/bin/env python3
"""
playwright_service.py — Auditoria visual/técnica de websites com Playwright.

Responsabilidade: abrir a URL de uma lead, tirar screenshots (desktop e
mobile), verificar sinais basicos de contacto (WhatsApp, botoes, formulários)
e detetar erros visíveis simples (página em branco, título vazio, HTTP não-OK).

Não faz scraping de conteudo nem analise de copy — isso e o Firecrawl
(services/firecrawl_service.py). Este modulo e so o "olho" técnico/visual.

O import do playwright e feito dentro das funções (não no topo do ficheiro)
para que o modulo possa ser importado e usado para `is_installed()` mesmo
antes de o pacote/browsers estarem instalados na máquina do aluno.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import BASE_DIR

AUDITS_DIR = BASE_DIR / "prospecting" / "audits"

DESKTOP_VIEWPORT = {"width": 1440, "height": 900}
MOBILE_VIEWPORT = {"width": 390, "height": 844}  # tamanho tipo iPhone

WHATSAPP_PATTERNS = [r"wa\.me", r"api\.whatsapp\.com", r"whatsapp"]
CONTACT_KEYWORDS = [
    "contacto", "contactar", "contacte-nos", "fale connosco", "ligue",
    "telefone", "marcar", "marcação", "agendar", "reservar", "orcamento",
]


class PlaywrightServiceError(RuntimeError):
    """Erro genérico do serviço de auditoria visual."""


def is_installed():
    """Confirma que o pacote playwright e o browser Chromium estão prontos."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            browser.close()
        return True
    except Exception:
        return False


def ensure_browsers_installed():
    """Corre `playwright install chromium`. Devolve (ok, output)."""
    import subprocess
    result = subprocess.run(
        [sys.executable, "-m", "playwright", "install", "chromium"],
        capture_output=True, text=True, timeout=600,
    )
    ok = result.returncode == 0
    return ok, (result.stdout + result.stderr)


def _lead_dir(lead_key):
    """Pasta de screenshots organizada por lead/empresa (nome seguro para ficheiros)."""
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", str(lead_key)).strip("_") or "lead"
    lead_dir = AUDITS_DIR / safe_name
    lead_dir.mkdir(parents=True, exist_ok=True)
    return lead_dir


def audit_website(url, lead_key="lead", timeout_ms=20000):
    """Abre a URL, tira screenshots desktop+mobile, verifica contacto/WhatsApp/
    formulários e deteta erros visíveis basicos. Guarda os screenshots em
    ~/.operacao-ia/prospecting/audits/<lead_key>/."""
    from playwright.sync_api import sync_playwright

    lead_dir = _lead_dir(lead_key)
    result = {
        "url": url,
        "acessivel": False,
        "erro": "",
        "screenshot_desktop": "",
        "screenshot_mobile": "",
        "tem_whatsapp": False,
        "tem_botao_contacto": False,
        "tem_formulario": False,
        "erros_visiveis": [],
    }

    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            # --- Desktop ---
            desktop_page = browser.new_page(viewport=DESKTOP_VIEWPORT)
            try:
                response = desktop_page.goto(url, timeout=timeout_ms, wait_until="load")
                result["acessivel"] = bool(response and response.ok)
                if response and not response.ok:
                    result["erros_visiveis"].append(f"HTTP {response.status} ao carregar a página")
            except Exception as exc:
                result["erro"] = str(exc)
                desktop_page.close()
                return result

            desktop_shot = lead_dir / "desktop.png"
            desktop_page.screenshot(path=str(desktop_shot), full_page=True)
            result["screenshot_desktop"] = str(desktop_shot)

            html_lower = desktop_page.content().lower()
            result["tem_whatsapp"] = any(re.search(pat, html_lower) for pat in WHATSAPP_PATTERNS)
            result["tem_formulario"] = desktop_page.locator("form").count() > 0

            body_text = desktop_page.locator("body").inner_text().lower()
            has_contact_link = desktop_page.locator("a[href^='tel:'], a[href^='mailto:']").count() > 0
            result["tem_botao_contacto"] = has_contact_link or any(kw in body_text for kw in CONTACT_KEYWORDS)

            title = desktop_page.title().strip()
            if not title:
                result["erros_visiveis"].append("Página sem título (<title> vazio)")
            if len(body_text.strip()) < 50:
                result["erros_visiveis"].append("Página com muito pouco conteudo visível")

            desktop_page.close()

            # --- Mobile ---
            mobile_page = browser.new_page(viewport=MOBILE_VIEWPORT, is_mobile=True)
            try:
                mobile_page.goto(url, timeout=timeout_ms, wait_until="load")
                mobile_shot = lead_dir / "mobile.png"
                mobile_page.screenshot(path=str(mobile_shot), full_page=True)
                result["screenshot_mobile"] = str(mobile_shot)
            except Exception as exc:
                result["erros_visiveis"].append(f"Erro ao abrir versão mobile: {exc}")
            finally:
                mobile_page.close()
        finally:
            browser.close()

    return result
