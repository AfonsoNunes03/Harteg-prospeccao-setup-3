#!/usr/bin/env python3
"""
Etapa 0 — Base do Harteg Prospecção Automatizada
Boas-vindas, diagnóstico do ambiente e criação da estrutura de diretórios.
"""

import json
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from lib import (
    CONFIG_PATH,
    PLATFORM,
    ensure_structure,
    load_config,
    mark_checkpoint,
    now_iso,
    save_config,
)


def ask(prompt, secret=False):
    import getpass
    try:
        if secret:
            value = getpass.getpass(f"  {prompt}: ").strip()
        else:
            value = input(f"  {prompt}: ").strip()
        return value
    except (KeyboardInterrupt, EOFError):
        print()
        print("  Setup cancelado.")
        sys.exit(0)


def check_prerequisites(config):
    """Verifica se o Harteg Atendimento IA e o Harteg Operação Robusta
    foram concluídos. phase_completed é o contador de progresso do próprio
    Atendimento IA (0-9, definido como concluído em 9 pelo seu último
    passo); week2.completed é o marcador de conclusão da Operação Robusta."""
    phase = config.get("phase_completed", 0)
    week2_done = bool(config.get("week2", {}).get("completed"))

    missing = []
    if phase < 9:
        missing.append(f"Harteg Atendimento IA incompleto (phase_completed={phase}, esperado >= 9)")
    if not week2_done:
        missing.append("Harteg Operação Robusta incompleto (week2.completed não é true)")

    if missing:
        print()
        print("  ATENÇÃO: pré-requisitos em falta.")
        for item in missing:
            print(f"    - {item}")
        print()
        print("  Conclui os produtos anteriores antes de continuar:")
        print("    Harteg Atendimento IA")
        print("    Harteg Operação Robusta")
        print()
        sys.exit(1)


def detect_scheduler():
    """Deteta se launchctl (macOS) ou schtasks (Windows) estão disponíveis."""
    if PLATFORM == "Darwin":
        path = shutil.which("launchctl")
        if path:
            print(f"  [OK] launchctl encontrado: {path}")
        else:
            print("  [AVISO] launchctl não encontrado (incomum no macOS).")
        return "launchctl"
    elif PLATFORM == "Windows":
        path = shutil.which("schtasks")
        if path:
            print(f"  [OK] schtasks encontrado: {path}")
        else:
            print("  [AVISO] schtasks não encontrado no PATH.")
        return "schtasks"
    else:
        path = shutil.which("cron") or shutil.which("crontab")
        if path:
            print(f"  [OK] cron encontrado: {path}")
        else:
            print("  [AVISO] cron não encontrado. Instala com: sudo apt install cron")
        return "cron"


def print_plan():
    steps = [
        ("Etapa 0", "Base            — Ambiente e estrutura de diretórios (este script)"),
        ("Etapa 1", "Perfil          — Perfil de prospeção e cliente ideal"),
        ("Etapa 2", "Motor           — Apify + Firecrawl + Playwright (busca e auditoria)"),
        ("Etapa 3", "Canais          — WhatsApp (Evolution) + Email (Resend) + rate limiter"),
        ("Etapa 4", "Copy            — Copy personalizada por lead (Groq)"),
        ("Etapa 5", "Dashboard       — Painel visual de prospeção"),
        ("Etapa 6", "Motor           — Motor de campanhas (1o contacto automatizado)"),
        ("Etapa 7", "Automação       — Automação diária + skills Claude Code"),
        ("Etapa 8", "Auditoria       — Revisão técnica automática do sistema"),
        ("Etapa 9", "Finalização     — Primeira busca real e encerramento"),
    ]
    print()
    print("  Plano completo — 9 etapas:")
    print()
    for label, desc in steps:
        print(f"    {label}: {desc}")
    print()


def read_claude_settings():
    """Lê model e effort de .claude/settings.local.json se existir."""
    settings_path = ROOT_DIR / ".claude" / "settings.local.json"
    if not settings_path.exists():
        return None
    try:
        data = json.loads(settings_path.read_text(encoding="utf-8"))
        return data
    except Exception:
        return None


def main():
    print()
    print("=" * 50)
    print("  Harteg Prospeção Automatizada")
    print("=" * 50)
    print()
    print("  [░░░░░░░░░░] Etapa 0 de 9")
    print()
    print("  Bem-vindo(a) ao setup da Prospeção Automatizada!")
    print()
    print("  Vais montar um sistema completo de prospeção: busca de")
    print("  leads, auditoria de website, copy personalizada por IA,")
    print("  disparo via WhatsApp e Email, e dashboard de acompanhamento.")
    print()

    # --- Carrega config e válida produtos anteriores ---
    print("  A verificar pré-requisitos...")
    try:
        config = load_config()
    except FileNotFoundError:
        print()
        print("  ERRO: config.json não encontrado.")
        print("  Executa primeiro o Harteg Atendimento IA e o Harteg Operação Robusta.")
        sys.exit(1)

    check_prerequisites(config)
    print("  [OK] Harteg Atendimento IA e Harteg Operação Robusta concluídos.")
    print()

    # --- Deteta e guarda plataforma ---
    print(f"  Sistema operativo: {PLATFORM}")
    config["platform"] = PLATFORM
    save_config(config)
    print("  [OK] Plataforma guardada no config.json")
    print()

    # --- Versão do Python ---
    pv = sys.version.split()[0]
    print(f"  Python: {pv}")
    print("  [OK] Python disponível.")
    print()

    # --- Verifica agendador do sistema ---
    print("  A verificar agendador de tarefas...")
    scheduler = detect_scheduler()
    config["scheduler"] = scheduler
    save_config(config)
    print()

    # --- Cria estrutura de diretórios ---
    print("  A criar estrutura de diretórios...")
    ensure_structure()
    print("  [OK] Diretórios criados em ~/.operacao-ia/")
    print()

    # --- Plano das 9 etapas ---
    print_plan()

    # --- Configuração Claude detetada ---
    settings = read_claude_settings()
    if settings:
        model = settings.get("model", "não definido")
        effort = settings.get("effort", "não definido")
        print(f"  Configuração Claude detetada:")
        print(f"    model:  {model}")
        print(f"    effort: {effort}")
        print()

    # --- Checkpoint ---
    mark_checkpoint("step_0_base_s3", "done", f"Platform: {PLATFORM}, Python: {pv}")

    print("  [OK] Etapa 0 concluída!")
    print()
    print("  Próximo passo: Etapa 1 — Perfil de Prospeção")
    print("  Executa: python3 setup/setup_profile.py")
    print()


if __name__ == "__main__":
    main()
