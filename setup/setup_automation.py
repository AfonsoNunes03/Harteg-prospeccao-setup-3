#!/usr/bin/env python3
"""
Etapa 7 — Instalar automação diária cross-platform + 4 skills Claude Code.
Harteg Prospeção Automatizada
"""

import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))
from lib import (
    LOGS_DIR,
    PLATFORM,
    SCRIPTS_DIR,
    ensure_structure,
    mark_checkpoint,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def progress_bar():
    print("\n[███████░░░] Etapa 7 de 9 — Automação Diária + Skills\n")


def section(title):
    print(f"--- {title} ---\n")


def run(cmd, shell=False, check=False):
    """Executa comando e retorna (returncode, stdout, stderr)."""
    result = subprocess.run(
        cmd,
        shell=shell,
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


# ---------------------------------------------------------------------------
# Explicacao
# ---------------------------------------------------------------------------

def explain_automation():
    section("O que a Automação Diária faz")
    print("  Toda manha as 08:00 o sistema vai rodar automaticamente:")
    print()
    print("    1. Buscar novos leads no mercado (APIFY)")
    print("    2. Auditar o website de cada lead nova (Firecrawl + Playwright)")
    print("       e gerar copy 100% personalizada via IA (Groq) — nunca")
    print("       templates fixos nem estatisticas inventadas")
    print("    3. Enviar o 1o contacto via WhatsApp ou Email (um único toque")
    print("       por lead — follow-up fica manual, a partir do dashboard)")
    print("    4. Atualizar o dashboard com os resultados")
    print()
    print("  Você não precisa fazer nada — so abrir o dashboard e ver as respostas.")
    print()
    print("  Além disso, o dashboard será atualizado a cada 30 minutos")
    print("  para que você acompanhe o progresso em tempo real.\n")


# ---------------------------------------------------------------------------
# macOS — LaunchAgents
# ---------------------------------------------------------------------------

LAUNCHAGENTS_DIR = Path.home() / "Library" / "LaunchAgents"

DAILY_LABEL = "com.operacao-ia.prospecting-daily"
DASHBOARD_LABEL = "com.operacao-ia.prospecting-dashboard-refresh"

DAILY_PLIST_NAME = f"{DAILY_LABEL}.plist"
DASHBOARD_PLIST_NAME = f"{DASHBOARD_LABEL}.plist"
PYTHON_EXECUTABLE = sys.executable or shutil.which("python3") or "/usr/bin/python3"


def _plist_daily():
    scripts_dir = str(SCRIPTS_DIR)
    logs_dir = str(LOGS_DIR)
    engine = str(SCRIPTS_DIR / "prospecting_engine.py")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{DAILY_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{PYTHON_EXECUTABLE}</string>
    <string>{engine}</string>
    <string>--daily</string>
  </array>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key><integer>8</integer>
    <key>Minute</key><integer>0</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>{logs_dir}/prospecting-daily.log</string>
  <key>StandardErrorPath</key>
  <string>{logs_dir}/prospecting-daily-error.log</string>
</dict>
</plist>
"""


def _plist_dashboard():
    engine = str(SCRIPTS_DIR / "prospecting_engine.py")
    logs_dir = str(LOGS_DIR)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{DASHBOARD_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{PYTHON_EXECUTABLE}</string>
    <string>{engine}</string>
    <string>--dashboard</string>
  </array>
  <key>StartInterval</key>
  <integer>1800</integer>
  <key>StandardOutPath</key>
  <string>{logs_dir}/prospecting-dashboard-refresh.log</string>
  <key>StandardErrorPath</key>
  <string>{logs_dir}/prospecting-dashboard-refresh-error.log</string>
</dict>
</plist>
"""


def _write_plist(plist_name, content):
    plist_path = LAUNCHAGENTS_DIR / plist_name
    LAUNCHAGENTS_DIR.mkdir(parents=True, exist_ok=True)
    plist_path.write_text(content, encoding="utf-8")
    print(f"  Plist criado: {plist_path}")
    return plist_path


def _load_plist(label, plist_path):
    # Descarregar se já estava carregado (ignora erro)
    run(["launchctl", "unload", str(plist_path)])

    rc, out, err = run(["launchctl", "load", str(plist_path)])
    if rc == 0:
        print(f"  launchctl load: OK ({label})")
    else:
        print(f"  launchctl load: código {rc}")
        if err:
            print(f"  {err}")


def setup_macos():
    section("Automação macOS — LaunchAgents")

    ensure_structure()
    LOGS_DIR.mkdir(parents=True, exist_ok=True)

    # A automação diária ENVIA mensagens reais a leads reais sem supervisao.
    # O plist e sempre criado (fica pronto), mas so e carregado (ativado) se
    # o aluno confirmar explicitamente — nunca por defeito no primeiro setup.
    print("  Criando LaunchAgent: prospeção diária (08:00)...")
    daily_path = _write_plist(DAILY_PLIST_NAME, _plist_daily())
    print("  [não ativado] Este agente ENVIA mensagens reais a leads reais.")
    print("  Fica pronto mas inativo ate confirmares com /retomar-prospeccao.")

    print()
    print("  Criando LaunchAgent: dashboard refresh (a cada 30 min)...")
    dashboard_path = _write_plist(DASHBOARD_PLIST_NAME, _plist_dashboard())
    _load_plist(DASHBOARD_LABEL, dashboard_path)
    print("  (este agente so regenera o dashboard local — nunca envia nada)")

    print()
    _verify_macos()


def _verify_macos():
    print("  Verificando registro das automações...")
    rc, out, err = run(["launchctl", "list"])
    active = [line.strip() for line in out.splitlines() if "operacao-ia" in line]
    if active:
        for line in active:
            print(f"  [ativo] {line}")
    else:
        print("  [aviso] Nenhuma tarefa operacao-ia ativa no launchctl list.")

    if DASHBOARD_LABEL not in out:
        print("  [aviso] dashboard-refresh deveria estar ativo. Execute manualmente:")
        print(f"    launchctl load {LAUNCHAGENTS_DIR / DASHBOARD_PLIST_NAME}")
    print(f"  [inativo, por desenho] prospecting-daily — ativa com /retomar-prospeccao quando estiveres pronto.")
    print()


# ---------------------------------------------------------------------------
# Windows — Task Scheduler
# ---------------------------------------------------------------------------

def setup_windows():
    section("Automação Windows — Agendador de Tarefas")

    ensure_structure()

    script_path = str(SCRIPTS_DIR / "prospecting_engine.py")
    python_executable = sys.executable or shutil.which("python") or "python"

    # A automação diária ENVIA mensagens reais a leads reais sem supervisao.
    # A tarefa e sempre criada (fica pronta), mas e desativada de imediato —
    # so e ativada se o aluno confirmar explicitamente com /retomar-prospeccao.
    print("  Registrando tarefa: prospeção diária (08:00)...")
    cmd_daily = [
        "schtasks",
        "/create",
        "/tn",
        "OperacaoIA-Prospecting-Daily",
        "/tr",
        subprocess.list2cmdline([python_executable, script_path, "--daily"]),
        "/sc",
        "daily",
        "/st",
        "08:00",
        "/f",
    ]
    rc, out, err = run(cmd_daily)
    if rc == 0:
        print("  Tarefa diária registada: OK")
        run(["schtasks", "/change", "/tn", "OperacaoIA-Prospecting-Daily", "/disable"])
        print("  [não ativada] Este agente ENVIA mensagens reais a leads reais.")
        print("  Fica pronta mas inativa ate confirmares com /retomar-prospeccao.")
    else:
        print(f"  Erro ao registrar tarefa diária (código {rc}): {err or out}")

    print()
    print("  Registrando tarefa: dashboard refresh (a cada 30 min)...")
    cmd_dash = [
        "schtasks",
        "/create",
        "/tn",
        "OperacaoIA-Dashboard-Refresh",
        "/tr",
        subprocess.list2cmdline([python_executable, script_path, "--dashboard"]),
        "/sc",
        "minute",
        "/mo",
        "30",
        "/f",
    ]
    rc, out, err = run(cmd_dash)
    if rc == 0:
        print("  Tarefa dashboard registada: OK")
    else:
        print(f"  Erro ao registrar tarefa dashboard (código {rc}): {err or out}")

    print()
    _verify_windows()


def _verify_windows():
    print("  Verificando registro das tarefas...")
    rc, out, err = run(["schtasks", "/query", "/tn", "OperacaoIA-Prospecting-Daily"])
    if rc == 0:
        print("  [registada, inativa por desenho] OperacaoIA-Prospecting-Daily")
        print("  ativa com /retomar-prospeccao quando estiveres pronto.")
    else:
        print("  [aviso] OperacaoIA-Prospecting-Daily não encontrada.")

    rc, out, err = run(["schtasks", "/query", "/tn", "OperacaoIA-Dashboard-Refresh"])
    if rc == 0:
        print("  [registado] OperacaoIA-Dashboard-Refresh")
    else:
        print("  [aviso] OperacaoIA-Dashboard-Refresh não encontrada.")
    print()


# ---------------------------------------------------------------------------
# Skills — instalar
# ---------------------------------------------------------------------------

SKILLS_REPO_DIR = ROOT_DIR / "skills"
CLAUDE_SKILLS_DIR = Path.home() / ".claude" / "skills"

SKILL_DIRS = [
    "prospectar",
    "leads",
    "pausar-prospeccao",
    "retomar-prospeccao",
]


def install_skills():
    section("Instalando Skills no Claude Code")

    CLAUDE_SKILLS_DIR.mkdir(parents=True, exist_ok=True)

    installed = []
    skipped = []
    missing = []

    for skill_name in SKILL_DIRS:
        src_dir = SKILLS_REPO_DIR / skill_name
        dest_dir = CLAUDE_SKILLS_DIR / skill_name

        if not src_dir.exists():
            missing.append(skill_name)
            print(f"  [aviso] skills/{skill_name}/ não encontrado — pulando.")
            continue

        src_skill = src_dir / "SKILL.md"
        if not src_skill.exists():
            missing.append(skill_name)
            print(f"  [aviso] skills/{skill_name}/SKILL.md não encontrado — pulando.")
            continue

        dest_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_skill, dest_dir / "SKILL.md")
        installed.append(skill_name)
        print(f"  [instalada] /{skill_name} → {dest_dir / 'SKILL.md'}")

    print()
    if installed:
        print(f"  Skills instaladas ({len(installed)}): {', '.join('/' + s for s in installed)}")
    if missing:
        print(f"  Skills ausentes no repo: {', '.join(missing)}")
    if skipped:
        print(f"  Skills puladas: {', '.join(skipped)}")
    print()

    print("  Como usar as skills no Claude Code:")
    print("    /prospectar          — busca leads + audita + envia o 1o contacto agora")
    print("    /leads               — abre dashboard de prospeção")
    print("    /pausar-prospeccao   — pausa a automação diária")
    print("    /retomar-prospeccao  — ATIVA a automação diária (passa a enviar mensagens reais)")
    print()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    progress_bar()

    explain_automation()

    if PLATFORM == "Darwin":
        setup_macos()
    elif PLATFORM == "Windows":
        setup_windows()
    else:
        section("Automação Linux")
        print("  Linux detectado. Configure um cron job manualmente:")
        print("  (atenção: a linha --daily ENVIA mensagens reais a leads reais —")
        print("  so a adiciones quando estiveres pronto para contactar a serio)")
        engine = str(SCRIPTS_DIR / "prospecting_engine.py")
        print(f"    0 8 * * * python3 {engine} --daily")
        print(f"    */30 * * * * python3 {engine} --dashboard")
        print()

    install_skills()

    mark_checkpoint("step_7_automation", "done", f"platform={PLATFORM}")

    print("[OK] Etapa 7 concluída — Automação diária + skills instaladas!")
    print("  A automação diária ficou pronta mas INATIVA (não envia nada ainda).")
    print("  Usa /retomar-prospeccao quando estiveres pronto para ativar o envio real.\n")
    print("  Próxima etapa: setup (Etapa 8)")
    print("  Configurar dashboard e painel de acompanhamento.\n")


if __name__ == "__main__":
    main()
