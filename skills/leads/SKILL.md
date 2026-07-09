---
name: leads
description: "Abre o dashboard de prospeção no browser. Usa quando o aluno escrever /leads"
model: haiku
effort: low
---

# /leads

Regenera o dashboard de prospeção com os dados atualizados e abre no browser.

## Execução

```bash
python3 ~/.operacao-ia/scripts/prospecting_engine.py --dashboard
```

O dashboard é aberto automaticamente no browser padrão depois da atualização.

## O que o dashboard mostra

- Total de leads captados
- Estado de cada lead: Novo / Contactado / Respondeu / Sem Interesse / Convertido
- Score, temperatura e potencial de cada lead
- Canal do 1o contacto (WhatsApp / Email)

## Caminho do ficheiro

`~/.operacao-ia/prospecting/dashboards/prospecting-dashboard.html`

## Observações

- O dashboard é atualizado automaticamente a cada 30 minutos pela automação diária
- Usa `/leads` para forçar uma atualização imediata
- Para marcar um lead como respondeu:
  `python3 ~/.operacao-ia/scripts/prospecting_engine.py --mark-responded TELEFONE`
