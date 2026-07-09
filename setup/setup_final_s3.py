#!/usr/bin/env python3
"""
Etapa 9 — Finalização do Harteg Prospeção Automatizada
Executa a primeira busca real, gera o dashboard e marca a conclusão.
"""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from lib import (
    SCRIPTS_DIR,
    CONFIG_PATH,
    PROSPECTS_DB_PATH,
    DASHBOARD_HTML_PATH,
    ensure_structure,
    load_config,
    save_config,
    load_profile,
    mark_checkpoint,
    open_in_browser,
    now_iso,
)

PROGRESS_BAR = "[##########] Etapa 9 de 9"


def count_leads_in_db():
    """Retorna número de prospects no SQLite."""
    if not PROSPECTS_DB_PATH.exists():
        return 0
    try:
        conn = sqlite3.connect(str(PROSPECTS_DB_PATH))
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM prospects")
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except Exception:
        return 0


def run_first_search():
    """Executa primeira busca real via prospecting_engine.py."""
    engine = SCRIPTS_DIR / "prospecting_engine.py"
    if not engine.exists():
        print("  [AVISO] prospecting_engine.py não encontrado. Pulando busca inicial.")
        return False

    print("  Iniciando primeira busca de leads (limite: 20)...")
    result = subprocess.run(
        [sys.executable, str(engine), "--search", "--limit", "20"],
        capture_output=False,
    )
    if result.returncode == 0:
        print("  [OK] Busca inicial concluída.")
        return True
    else:
        print(f"  [AVISO] Busca retornou código {result.returncode}. Verifique os logs.")
        return False


def run_dashboard_generation():
    """Regenera o dashboard HTML."""
    engine = SCRIPTS_DIR / "prospecting_engine.py"
    if not engine.exists():
        print("  [AVISO] prospecting_engine.py não encontrado. Pulando geração do dashboard.")
        return False

    print("  Gerando dashboard atualizado...")
    result = subprocess.run(
        [sys.executable, str(engine), "--dashboard"],
        capture_output=False,
    )
    if result.returncode == 0:
        print("  [OK] Dashboard gerado.")
        return True
    else:
        print(f"  [AVISO] Dashboard retornou código {result.returncode}.")
        return False


def update_config_phase():
    """Marca o Harteg Prospeção Automatizada como concluído em config.json.

    NUNCA escreve em "phase_completed" — esse campo pertence ao Harteg
    Atendimento IA (harteg-atendimento-setup-1), que o usa como contador
    monótono do seu próprio progresso (0-9) e é lido como gate por outros
    produtos (ex: setup_base_s3.py e setup_base.py do Harteg Operação
    Robusta verificam phase_completed >= N). Escrever aqui sobreporia o
    valor real do Atendimento IA com um número sem relação, partindo esses
    gates nos outros produtos. Este produto usa o seu próprio campo
    "week3", no mesmo padrão já usado por "week2" (Harteg Operação Robusta).
    """
    try:
        config = load_config()
        config["week3"] = {
            "completed": True,
            "completed_at": now_iso(),
        }
        save_config(config)
        print("  [OK] config.json atualizado: week3.completed=true")
        return True
    except FileNotFoundError:
        print("  [AVISO] config.json não encontrado. Não foi possível atualizar fase.")
        return False
    except Exception as e:
        print(f"  [AVISO] Erro ao atualizar config: {e}")
        return False


def print_final_message(profile, lead_count):
    """Exibe mensagem final personalizada."""
    agency = profile.get("agency_name", "sua agência")
    sender = profile.get("sender_name", "você")
    segments = profile.get("target_segments", [])
    location = profile.get("target_location", "sua cidade")

    if isinstance(segments, list):
        segments_str = ", ".join(segments) if segments else "segmentos definidos"
    else:
        segments_str = str(segments)

    print()
    print("=" * 60)
    print("  HARTEG PROSPEÇÃO AUTOMATIZADA CONCLUÍDA COM SUCESSO!")
    print("=" * 60)
    print()
    print(f"  Agência  : {agency}")
    print(f"  Operador : {sender}")
    print(f"  Região   : {location}")
    print(f"  Segmentos: {segments_str}")
    print(f"  Leads    : {lead_count} prospect(s) na base")
    print()
    print("  O sistema de prospeção está instalado e pronto.")
    print("  A automação diária (8h) fica INATIVA até ativares com /retomar-prospeccao —")
    print("  só a partir daí passa a enviar mensagens reais sem supervisão.")
    print()
    print("  Comandos disponíveis:")
    print("    /prospectar            — Buscar, auditar e enviar o 1o contacto agora")
    print("    /leads                 — Ver leads coletados")
    print("    /pausar-prospeccao     — Pausar a automação diária")
    print("    /retomar-prospeccao    — ATIVAR a automação diária (envio real)")
    print()
    print("  O dashboard foi aberto no seu navegador.")
    print("  Se não abriu, acesse:")
    print(f"    {DASHBOARD_HTML_PATH}")
    print()
    print("=" * 60)


def main():
    print()
    print("=" * 60)
    print("  HARTEG PROSPEÇÃO AUTOMATIZADA")
    print(f"  {PROGRESS_BAR}")
    print("  Finalização e Primeira Execução Real")
    print("=" * 60)
    print()

    ensure_structure()

    # Step 1: First real search
    print("[1/5] Executando primeira busca real de leads...")
    run_first_search()
    print()

    # Step 2: Regenerate dashboard
    print("[2/5] Regenerando dashboard...")
    run_dashboard_generation()
    print()

    # Step 3: Open dashboard in browser
    print("[3/5] Abrindo dashboard no navegador...")
    if DASHBOARD_HTML_PATH.exists():
        open_in_browser(DASHBOARD_HTML_PATH)
        print("  [OK] Dashboard aberto.")
    else:
        print("  [AVISO] Dashboard HTML não encontrado. Execute /prospectar para gerar.")
    print()

    # Step 4: Update config
    print("[4/5] Atualizando config.json...")
    update_config_phase()
    print()

    # Step 5: Load profile and count leads for final message
    print("[5/5] Carregando perfil e contando leads...")
    profile = load_profile()
    lead_count = count_leads_in_db()
    print(f"  [OK] Perfil carregado. {lead_count} lead(s) no banco.")
    print()

    # Final message
    print_final_message(profile, lead_count)

    # Mark checkpoint
    mark_checkpoint("step_9_final", "done", f"Prospeção Automatizada concluída — {lead_count} leads")

    print("  Checkpoint step_9_final registado.")
    print()


if __name__ == "__main__":
    main()
