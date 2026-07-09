---
name: retomar-prospeccao
description: "Reativa a automação diária de prospeção. Usa quando o aluno escrever /retomar-prospeccao"
model: haiku
effort: low
---

# /retomar-prospeccao

Reativa a automação diária de prospeção depois de uma pausa.

## Execução

### macOS

```bash
launchctl load ~/Library/LaunchAgents/com.operacao-ia.prospecting-daily.plist
launchctl load ~/Library/LaunchAgents/com.operacao-ia.prospecting-dashboard-refresh.plist
```

### Windows

```cmd
schtasks /change /tn "OperacaoIA-Prospecting-Daily" /enable
schtasks /change /tn "OperacaoIA-Dashboard-Refresh" /enable
```

## O que acontece

> **Atenção:** a partir daqui, a automação diária passa a ENVIAR mensagens
> reais (WhatsApp/Email) a leads reais, todas as manhãs às 08:00, sem pedir
> confirmação. Só ativa quando estiveres pronto para contactar leads a
> sério.

- A automação diária das 08:00 fica reativada
- O refresh do dashboard de 30 em 30 minutos volta a funcionar
- Na próxima execução agendada, o motor busca novos leads, audita, gera
  copy e envia o 1o contacto
- Tudo funciona como antes da pausa

## Verificar se está ativo

### macOS

```bash
launchctl list | grep operacao-ia
```

### Windows

```cmd
schtasks /query /tn "OperacaoIA-Prospecting-Daily"
```

## Observações

- Usa `/pausar-prospeccao` para suspender a automação novamente
- Se os plists não existirem (macOS), volta a executar: `python3 harteg-prospeccao-setup-3/setup/setup_automation.py`
- Para executar imediatamente sem esperar pelo horário agendado:
  `python3 ~/.operacao-ia/scripts/prospecting_engine.py --daily`
