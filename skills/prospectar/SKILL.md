---
name: prospectar
description: "Busca novos leads e envia o 1o contacto. Usa quando o aluno escrever /prospectar"
model: haiku
effort: low
---

# /prospectar

Executa a busca de novos leads via Apify e envia o 1o contacto (WhatsApp + Email).

## Execução

```bash
python3 ~/.operacao-ia/scripts/prospecting_engine.py --daily --limit 20
```

## O que acontece

1. Apify busca leads qualificados no mercado (limite: 20 por execução)
2. Cada lead nova é auditada (Firecrawl + Playwright) e recebe copy 100%
   personalizada via Groq — nunca templates fixos nem estatísticas inventadas
3. É enviado o 1o (e único) contacto via WhatsApp ou Email, com rate limiter
   ativo — sem sequência automática de dias; o follow-up fica manual no dashboard
4. Os resultados ficam registados na base de dados (prospects.db)
5. O dashboard é atualizado automaticamente

## Observações

- Usa `--limit N` para controlar quantos leads são processados
- O rate limiter garante intervalos seguros entre disparos
- `--search` e `--send` são mutuamente exclusivos (não podem ser combinados
  na mesma chamada) — é o `--daily` que faz busca + envio + dashboard em sequência
- Para apenas buscar sem contactar: `--search`
- Para apenas contactar leads já buscadas: `--send`
- Para simular sem enviar: adiciona `--dry-run` (só funciona junto de
  `--send`, `--daily`)
