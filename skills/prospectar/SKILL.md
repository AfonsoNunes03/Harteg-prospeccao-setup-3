---
name: prospectar
description: "Busca novos leads e executa disparos. Use quando o aluno digitar /prospectar"
model: haiku
effort: low
---

# /prospectar

Executa busca de novos leads via APIFY e envia o 1o contacto (WhatsApp + Email).

## Execucao

```bash
python3 ~/.operacao-ia/scripts/prospecting_engine.py --daily --limit 20
```

## O que acontece

1. APIFY busca leads qualificados no mercado (limite: 20 por execucao)
2. Cada lead nova e auditada (Firecrawl + Playwright) e recebe copy 100%
   personalizada via Groq — nunca templates fixos nem estatisticas inventadas
3. E enviado o 1o (e unico) contacto via WhatsApp ou Email, com rate limiter
   ativo — sem sequencia automatica de dias; follow-up fica manual no dashboard
4. Resultados registrados no banco de dados (prospects.db)
5. Dashboard atualizado automaticamente

## Observacoes

- Use `--limit N` para controlar quantos leads sao processados
- O rate limiter garante intervalos seguros entre disparos
- `--search` e `--send` sao mutuamente exclusivos (nao podem ser combinados
  na mesma chamada) — `--daily` e que faz busca + envio + dashboard em sequencia
- Para apenas buscar sem contactar: `--search`
- Para apenas contactar leads ja buscadas: `--send`
- Para simular sem enviar: adicionar `--dry-run` (so funciona junto de
  `--send`, `--daily`)
