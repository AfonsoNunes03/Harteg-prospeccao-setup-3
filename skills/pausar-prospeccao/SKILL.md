---
name: pausar-prospeccao
description: "Pausa a automação diária de prospeção. Usa quando o aluno escrever /pausar-prospeccao"
model: haiku
effort: low
---

# /pausar-prospeccao

Pausa a automação diária de prospeção (busca + disparos automáticos).

## Execução

### macOS

```bash
launchctl unload ~/Library/LaunchAgents/com.operacao-ia.prospecting-daily.plist
launchctl unload ~/Library/LaunchAgents/com.operacao-ia.prospecting-dashboard-refresh.plist
```

### Windows

```cmd
schtasks /change /tn "OperacaoIA-Prospecting-Daily" /disable
schtasks /change /tn "OperacaoIA-Dashboard-Refresh" /disable
```

## O que acontece

- A automação diária das 08:00 fica suspensa
- O refresh do dashboard de 30 em 30 minutos também fica pausado
- Nenhum lead novo é buscado ou contactado enquanto estiver pausado
- Os dados existentes na base ficam preservados

## Observações

- Usa `/retomar-prospeccao` para reativar a automação
- Ainda podes executar o motor manualmente a qualquer momento:
  `python3 ~/.operacao-ia/scripts/prospecting_engine.py --daily`
- Útil quando vais viajar ou queres pausar os disparos temporariamente
