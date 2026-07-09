# Harteg Prospeção Automatizada — Visão Geral do Sistema

## O que faz

Prospeta automaticamente negócios locais via Apify (Google Maps), audita o
website real de cada lead (Firecrawl + Playwright), gera copy 100%
personalizada por IA (Groq, com base na auditoria real — nunca templates
fixos nem estatísticas inventadas) e envia o 1o contacto por WhatsApp e
Email, respeitando limites diários.

---

## Como funciona

    Apify Scraper
      |
      v
    Score & Filtro          (pontua por segmento, localização, dados reais)
      |
      v
    Firecrawl + Playwright  (audita o conteúdo e a experiência do website)
      |
      v
    Groq (groq_service.py) (gera copy personalizada por lead, a partir da auditoria)
      |
      v
    Rate Limiter            (controla o limite diário: 30 WhatsApp / 200 email)
      |
      v
    Dispatcher (1o contacto, um único toque por lead)
      |-- Evolution API -> WhatsApp
      |-- Resend API    -> Email

---

## Fluxo diário automatizado

    08:00  LaunchAgent aciona prospecting_engine.py --daily
    08:00  Apify busca novos leads e guarda-os em prospects.db
    08:05  Leads novas sem copy são auditadas (Firecrawl + Playwright) e
           recebem copy personalizada via Groq
    08:10  1o contacto é enviado (WhatsApp/Email) dentro do rate limit —
           sem sequência automática de dias
    08:15  Dashboard HTML atualizado com os resultados
    A cada 30 min  Dashboard é atualizado de novo (LaunchAgent separado, nunca envia nada)

> A automação diária fica instalada mas **inativa** por defeito (ver Etapa 7
> do CLAUDE.md) — só passa a enviar mensagens reais depois de confirmada
> explicitamente com `/retomar-prospeccao`.

---

## Ficheiros principais

| Ficheiro                                              | Papel                                    |
|--------------------------------------------------------|-------------------------------------------|
| ~/.operacao-ia/scripts/prospecting_engine.py            | Motor principal (orquestra tudo)          |
| ~/.operacao-ia/scripts/apify_scraper.py                 | Recolhe, pontua e guarda leads via Apify  |
| ~/.operacao-ia/scripts/rate_limiter.py                  | Controlo dos limites de disparo diários   |
| ~/.operacao-ia/scripts/services/apify_service.py        | Cliente isolado da API Apify              |
| ~/.operacao-ia/scripts/services/firecrawl_service.py     | Cliente isolado da API Firecrawl          |
| ~/.operacao-ia/scripts/services/playwright_service.py    | Auditoria visual/técnica (screenshots)    |
| ~/.operacao-ia/scripts/services/groq_service.py          | Geração de copy personalizada por lead    |
| ~/.operacao-ia/data/prospects.db                         | Base de dados SQLite de prospects         |
| ~/.operacao-ia/data/rate_limits.json                     | Contadores diários de disparo             |
| ~/.operacao-ia/prospecting/templates/*.json              | Copy (WhatsApp + Email) gerada por lead   |
| ~/.operacao-ia/prospecting/audits/<lead>/                | Screenshots da auditoria Playwright       |
| ~/.operacao-ia/prospecting/dashboards/*.html             | Dashboard de acompanhamento               |
| ~/.operacao-ia/config/prospecting_profile.json           | Perfil: agência, segmentos, região, preço |
| ~/.operacao-ia/config/config.json                        | Configurações partilhadas (WhatsApp/Email) |
| ~/.operacao-ia/.env                                      | Tokens Apify/Firecrawl/Groq (nunca em config.json) |
