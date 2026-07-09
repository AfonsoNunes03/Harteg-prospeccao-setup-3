#!/usr/bin/env python3
"""
groq_service.py — Cliente isolado para a API do Groq (LLM gratuito).

Responsabilidade: gerar copy de prospecao (WhatsApp + Email) genuinamente
personalizada por lead, usando os dados reais da auditoria (Firecrawl +
Playwright) da Etapa 2 — nunca templates fixos com estatisticas inventadas.

API compativel com OpenAI (POST /openai/v1/chat/completions).
A chave nunca e passada como argumento fixo no codigo: vem sempre de
GROQ_API_KEY em ~/.operacao-ia/.env (ver lib.get_env / lib.save_env_var).
"""

import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lib import get_env

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"

# Regras de tom e conteudo definidas na estrategia da Harteg
# (docs/harteg-estrategia-prospecao.md) — aplicadas a toda a copy gerada.
SYSTEM_PROMPT = """Es o copywriter de prospecao da Harteg, uma empresa portuguesa (one-person
business) de transformacao digital para negocios locais, PME e prestadores de
servicos em Portugal.

A Harteg nao vende so websites — ajuda negocios a criar sistemas digitais de
crescimento (websites premium, automacoes, WhatsApp, mini-CRM, chatbots/agentes
de IA, captacao de leads, dashboards, SEO local, consultoria e formacao
pratica). A Harteg deve ser vista como parceira de crescimento, nao apenas
fornecedora tecnica.

REGRAS OBRIGATORIAS para cada mensagem que escreveres:
1. Personalizacao 100% real: menciona pelo menos UM ponto especifico que
   observaste no website/presenca digital desta lead (usa os dados da
   auditoria fornecidos, nunca inventes).
2. NUNCA inventes numeros, estatisticas ou casos de estudo. Nao prometas
   resultados impossiveis nem uses "provas sociais" fabricadas.
3. Sugere uma solucao realista e concreta para o problema observado.
4. Menciona um beneficio claro e credivel para o setor da lead.
5. Tom: profissional, direto, consultivo, premium, humano — nunca agressivo
   nem "spam". Sem emojis em excesso.
6. Mensagens curtas: WhatsApp ate 4-5 linhas; Email ate 2 paragrafos curtos.
7. Termina sempre com um proximo passo claro e de baixo compromisso (ex: uma
   pergunta, nao uma venda direta).
8. Escreve SEMPRE em portugues europeu (de Portugal) — NUNCA em portugues do
   Brasil. Antes de responderes, revê a mensagem e garante que NENHUMA destas
   palavras/expressoes brasileiras aparece — substitui sempre pela versao de
   Portugal:
   - "contato" -> "contacto"
   - "usuario" -> "utilizador"
   - "Prezado(a)" -> "Caro(a)" ou "Exmo(a)"
   - "time" (equipa de trabalho) -> "equipa"
   - "gerenciar" -> "gerir"
   - "celular" -> "telemovel"
   - "voce esta" / gerundio continuo ("estamos analisando", "estamos
     ajudando") -> forma "a" + infinitivo ("estamos a analisar", "estamos a
     ajudar")
   - "legal" (como "otimo") -> "otimo"/"excelente"
   - "cadastro"/"cadastrar" -> "registo"/"registar"
   Usa colocacao pronominal europeia (ex: "contacte-nos", "informamo-lo",
   nunca "nos contate"). Trata a lead por "voce" de forma profissional e
   natural em Portugal, sem nunca soar brasileiro.

Responde SEMPRE em JSON com esta estrutura exata:
{"whatsapp": "...", "email_subject": "...", "email_body": "..."}"""


# Rede de seguranca: o modelo por vezes deixa escapar vocabulario brasileiro
# apesar das regras do SYSTEM_PROMPT. Estas substituicoes deterministicas
# corrigem os casos mais comuns antes de a copy ser guardada/mostrada.
PT_PT_FIXES = [
    (r"\bcontato\b", "contacto"),
    (r"\bcontatos\b", "contactos"),
    (r"\busuario\b", "utilizador"),
    (r"\busuarios\b", "utilizadores"),
    (r"\bPrezado\(a\)\b", "Caro(a)"),
    (r"\bPrezada\b", "Cara"),
    (r"\bPrezado\b", "Caro"),
    (r"\bgerenciar\b", "gerir"),
    (r"\bcelular\b", "telemovel"),
    (r"\bcadastro\b", "registo"),
    (r"\bcadastrar\b", "registar"),
]


def _fix_pt_pt(text):
    """Aplica correcoes deterministicas de portugues do Brasil -> Portugal,
    preservando a capitalizacao da primeira letra da ocorrencia."""
    if not text:
        return text

    def _replace(match, replacement):
        original = match.group(0)
        if original[:1].isupper():
            return replacement[:1].upper() + replacement[1:]
        return replacement

    for pattern, replacement in PT_PT_FIXES:
        text = re.sub(pattern, lambda m, r=replacement: _replace(m, r), text, flags=re.IGNORECASE)
    return text


class GroqError(RuntimeError):
    """Erro generico de comunicacao com o Groq."""


def get_key():
    return get_env("GROQ_API_KEY")


def _post(path, payload, key=None):
    key = key or get_key()
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}",
        "User-Agent": "Harteg/1.0",
    }
    req = urllib.request.Request(f"{GROQ_BASE_URL}{path}", data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body_text = exc.read().decode("utf-8", errors="replace")
        raise GroqError(f"HTTP {exc.code} em {path}: {body_text[:300]}") from exc
    except urllib.error.URLError as exc:
        raise GroqError(f"Erro de conexao em {path}: {exc.reason}") from exc


def chat(messages, model=DEFAULT_MODEL, temperature=0.6, key=None, json_mode=False):
    """Chamada generica de chat completion. Devolve o texto da resposta."""
    payload = {"model": model, "messages": messages, "temperature": temperature}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    result = _post("/chat/completions", payload, key=key)
    return result["choices"][0]["message"]["content"]


def validate_key(key=None):
    """Confirma que a chave e valida com uma chamada minima."""
    key = key or get_key()
    if not key:
        return False
    try:
        chat(
            [{"role": "user", "content": "Responde apenas: OK"}],
            model="llama-3.1-8b-instant",
            temperature=0,
            key=key,
        )
        return True
    except GroqError:
        return False


def _build_lead_brief(lead, audit):
    """Monta o resumo de dados reais da lead que vai para o prompt."""
    firecrawl = (audit or {}).get("firecrawl") or {}
    playwright = (audit or {}).get("playwright") or {}

    lines = [
        f"Negocio: {lead.get('business_name', '')}",
        f"Segmento: {lead.get('segment', '')}",
        f"Cidade: {lead.get('location', '')}",
        f"Website: {lead.get('website', '(sem website)')}",
    ]
    if firecrawl.get("resumo"):
        lines.append(f"Resumo do website: {firecrawl['resumo']}")
    if firecrawl.get("servicos_identificados"):
        lines.append("Servicos identificados: " + ", ".join(firecrawl["servicos_identificados"]))
    if firecrawl.get("oportunidades_de_melhoria"):
        lines.append("Oportunidades de melhoria (auditoria real): " + "; ".join(firecrawl["oportunidades_de_melhoria"]))
    if firecrawl.get("problemas_de_copy"):
        lines.append("Problemas de copy encontrados: " + "; ".join(firecrawl["problemas_de_copy"]))
    if playwright.get("tem_whatsapp") is False:
        lines.append("Auditoria visual: nao tem WhatsApp visivel no site.")
    if playwright.get("tem_formulario") is False:
        lines.append("Auditoria visual: nao tem formulario de contacto.")
    if playwright.get("tem_botao_contacto") is False:
        lines.append("Auditoria visual: sem botao de contacto claro.")
    return "\n".join(lines)


def generate_lead_copy(lead, audit, agency_name, sender_name, price_range, model=DEFAULT_MODEL, key=None):
    """Gera copy personalizada (WhatsApp + Email) para uma lead especifica,
    usando os dados reais da auditoria. Nunca inventa estatisticas."""
    brief = _build_lead_brief(lead, audit)
    user_prompt = f"""Escreve a mensagem de primeiro contacto para esta lead, em nome de
{sender_name} da {agency_name}. Preco de referencia (usa so se fizer sentido
mencionar): {price_range}.

Dados reais desta lead (usa-os para personalizar — nao inventes mais nada):
{brief}"""

    raw = chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        model=model,
        key=key,
        json_mode=True,
    )
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise GroqError(f"Resposta do Groq nao e JSON valido: {raw[:200]}") from exc

    return {
        "whatsapp": _fix_pt_pt(parsed.get("whatsapp", "")),
        "email": {
            "subject": _fix_pt_pt(parsed.get("email_subject", "")),
            "body": _fix_pt_pt(parsed.get("email_body", "")),
        },
    }
