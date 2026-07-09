# Harteg Prospeção Automatizada

> Repositório interno da Harteg.
> Pré-requisito: Harteg Atendimento IA e Harteg Operação Robusta concluídos.
> Ao final desta sessão vais ter um motor de prospeção completo — Apify, Firecrawl, Playwright, Groq, WhatsApp e Email — a encontrar, auditar e contactar leads reais, sem digitar um único comando.

---

## Pré-requisitos

- Harteg Atendimento IA e Harteg Operação Robusta concluídos
- `~/.operacao-ia/config/config.json` configurado
- Chaves de API: Apify, Firecrawl, Groq (gratuito), Evolution API (WhatsApp),
  Resend (email) — Apify, Firecrawl e Groq ficam em `~/.operacao-ia/.env`
  (nunca em config.json)

---

## Como começar

1. Abre o terminal na pasta do projeto:

   cd ~/harteg-prospeccao-setup-3

2. Inicia o Claude Code:

   claude

3. Escreve no chat:

   INICIAR SETUP PROSPEÇÃO AUTOMATIZADA

O assistente vai guiar-te pelas 9 etapas de configuração.

---

## O que vais ter no final

| O que | Detalhe |
|-------|---------|
| Motor de prospeção | Apify busca leads reais (Google Maps / listagens públicas) |
| Auditoria real | Firecrawl analisa o conteúdo, Playwright audita visual/tecnicamente cada website |
| Copy personalizada | Groq escreve WhatsApp + Email por lead, a partir da auditoria real — nunca templates fixos |
| Disparo do 1o contacto | WhatsApp (Evolution API) e Email (Resend), com rate limiter (30/dia e 200/dia) |
| Dashboard | Painel visual com score, temperatura e potencial de cada lead |
| Automação diária | Pronta mas inativa por defeito — só dispara mensagens reais depois de ativares |

---

## O que é instalado

- Motor de prospeção (prospecting_engine.py)
- Scraper Apify para recolha de leads no Google Maps (apify_scraper.py)
- Serviços isolados em `scripts/services/`: Apify, Firecrawl (análise de
  websites), Playwright (screenshots e auditoria visual/técnica) e Groq
  (copy personalizada por IA)
- Rate limiter de disparos (rate_limiter.py)
- Gerador de copy personalizada por lead (setup_copy.py + groq_service.py) —
  usa a auditoria real de cada lead, nunca templates fixos
- Dashboard HTML de acompanhamento
- Automação diária agendada (LaunchAgent no macOS / Task Scheduler no
  Windows), instalada inativa até ativares com /retomar-prospeccao
- Base de dados SQLite de prospects (prospects.db)

---

## Comandos do dia a dia

| Comando                 | O que faz                                          |
|--------------------------|----------------------------------------------------|
| /prospectar              | Busca, audita e envia o 1o contacto agora           |
| /leads                   | Mostra o dashboard de leads recolhidos               |
| /pausar-prospeccao       | Pausa a automação diária                            |
| /retomar-prospeccao      | Ativa a automação diária (passa a enviar mensagens reais) |

---

## Estrutura de ficheiros

    harteg-prospeccao-setup-3/
    |-- CLAUDE.md                      Instruções do projeto para o Claude
    |-- README.md                      Este ficheiro
    |-- .env.example                   Template das variáveis de ambiente (sem valores reais)
    |-- setup/
    |   |-- setup_base_s3.py           Etapa 0: base e pré-requisitos
    |   |-- setup_profile.py           Etapa 1: perfil de prospeção
    |   |-- setup_prospecting_engine.py  Etapa 2: Apify + Firecrawl + Playwright
    |   |-- setup_channels.py          Etapa 3: WhatsApp + Email
    |   |-- setup_copy.py              Etapa 4: copy personalizada (Groq)
    |   |-- setup_prospecting_crm.py   Etapa 5: dashboard
    |   |-- setup_campaign_engine.py   Etapa 6: motor de campanhas
    |   |-- setup_automation.py        Etapa 7: automação diária + skills
    |   |-- setup_audit.py             Etapa 8: auditoria técnica (16 checks)
    |   |-- setup_final_s3.py          Etapa 9: finalização e primeira busca
    |-- scripts/
    |   |-- lib.py                     Utilitários, constantes e loader do .env
    |   |-- apify_scraper.py           Busca, pontua e guarda leads no SQLite
    |   |-- prospecting_engine.py      Motor: busca, auditoria, copy e disparo
    |   |-- rate_limiter.py            Limites diários de disparo
    |   |-- services/
    |       |-- apify_service.py       Cliente isolado da API Apify
    |       |-- firecrawl_service.py   Cliente isolado da API Firecrawl
    |       |-- playwright_service.py  Auditoria visual/técnica (screenshots, sinais)
    |       |-- groq_service.py        Copy personalizada por lead via IA (gratuito)
    |-- skills/
    |   |-- prospectar/                /prospectar
    |   |-- leads/                     /leads
    |   |-- pausar-prospeccao/         /pausar-prospeccao
    |   |-- retomar-prospeccao/        /retomar-prospeccao
    |-- docs/
        |-- visao-geral.md             Arquitetura e fluxo do sistema
        |-- harteg-estrategia-prospecao.md  Estratégia de prospeção da Harteg

Dados e scripts (incluindo o `.env` real, com os tokens) ficam em:
~/.operacao-ia/
