# ZX Control — Semana 3: Prospeccao Automatizada

Sistema de prospeccao automatizada de leads via WhatsApp e email,
integrado com Apify (busca), Firecrawl (analise de websites), Playwright
(auditoria visual/tecnica), Groq (copy personalizada por IA), Evolution API
e Resend.

---

## Pre-requisitos

- Semanas 1 e 2 do ZX Control concluidas
- `~/.operacao-ia/config/config.json` configurado
- Chaves de API: Apify, Firecrawl, Groq (gratuito), Evolution API (WhatsApp),
  Resend (email) — Apify, Firecrawl e Groq ficam em `~/.operacao-ia/.env`
  (nunca em config.json)

---

## Como iniciar

1. Abra o terminal na pasta do projeto:

   cd ~/zx-control-semana3

2. Inicie o Claude Code:

   claude

3. Digite no chat:

   INICIAR SETUP SEMANA 3

O assistente vai guiar voce pelas 9 etapas de configuracao.

---

## O que e instalado

- Motor de prospeccao (prospecting_engine.py)
- Scraper Apify para coleta de leads no Google Maps (apify_scraper.py)
- Servicos isolados em `scripts/services/`: Apify, Firecrawl (analise de
  websites), Playwright (screenshots e auditoria visual/tecnica) e Groq
  (copy personalizada por IA)
- Rate limiter de disparos (rate_limiter.py)
- Gerador de copy personalizada por lead (setup_copy.py + groq_service.py) —
  usa a auditoria real de cada lead, nunca templates fixos
- Dashboard HTML de acompanhamento
- Automacao diaria agendada (LaunchAgent no macOS)
- Banco SQLite de prospects (prospects.db)

---

## Comandos diarios

| Comando                 | O que faz                              |
|-------------------------|----------------------------------------|
| /prospectar             | Inicia nova rodada de busca de leads   |
| /leads                  | Exibe leads coletados e status         |
| /pausar-prospeccao      | Pausa o agendamento automatico         |
| /retomar-prospeccao     | Retoma o agendamento automatico        |

---

## Estrutura de arquivos

    zx-control-semana3/
    |-- CLAUDE.md                      Instrucoes do projeto para o Claude
    |-- README.md                      Este arquivo
    |-- .env.example                   Template das variaveis de ambiente (sem valores reais)
    |-- setup/
    |   |-- setup_prospecting_engine.py  Etapa 2: Apify + Firecrawl + Playwright
    |   |-- setup_audit.py             Etapa 8: auditoria tecnica (13 checks)
    |   |-- setup_final_s3.py          Etapa 9: finalizacao e primeira busca
    |-- scripts/
    |   |-- lib.py                     Utilitarios, constantes e loader do .env
    |   |-- apify_scraper.py           Busca, pontua e guarda leads no SQLite
    |   |-- services/
    |       |-- apify_service.py       Cliente isolado da API Apify
    |       |-- firecrawl_service.py   Cliente isolado da API Firecrawl
    |       |-- playwright_service.py  Auditoria visual/tecnica (screenshots, sinais)
    |       |-- groq_service.py        Copy personalizada por lead via IA (gratuito)
    |-- docs/
        |-- visao-geral.md    Arquitetura e fluxo do sistema

Dados e scripts (incluindo o `.env` real, com os tokens) ficam em:
~/.operacao-ia/
