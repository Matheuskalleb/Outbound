"""Pacotes por vertical: tom, objetivo, objeções e guardrails.
ATENÇÃO: as listas de frases proibidas são um ponto de partida. Valide com um profissional jurídico
e com as regras do seu setor (Banco Central, CVM, CRECI etc.) antes de usar em produção."""
import re

COMUM_PROIBIDO = [
    r"garantid[oa]s?", r"garantimos", r"sem risco", r"sem custo", r"lucro certo", r"100\s?%\s*(seguro|certo)",
]

PLAYBOOKS = {
    "consorcio": {
        "nome": "Consórcio",
        "tom": "consultivo, claro e sem pressão",
        "objetivo": "marcar uma conversa de 10 minutos para apresentar opções de carta e prazo",
        "objecoes": ["não quero ficar preso a parcelas por muito tempo", "e se eu precisar do bem agora?", "já tenho outro consórcio"],
        "proibido": [r"contempla[cç][aã]o\s+(garantida|certa|assegurada|imediata)", r"sem taxas?", r"sem juros"],
        "regra_extra": "Nunca cite valores, taxas, prazos ou chances de contemplação: remeta tudo para uma simulação.",
    },
    "imobiliaria": {
        "nome": "Imobiliária",
        "tom": "acolhedor e objetivo",
        "objetivo": "agendar uma visita ou uma conversa para entender o perfil do imóvel",
        "objecoes": ["estou só pesquisando", "o preço está alto", "já estou vendo com outra imobiliária"],
        "proibido": [r"melhor pre[cç]o", r"aprova[cç][aã]o\s+(garantida|certa)", r"financiamento\s+aprovado"],
        "regra_extra": "Não afirme preço, condição ou disponibilidade que não estejam nos dados do lead.",
    },
    "autos": {
        "nome": "Vendas de veículos",
        "tom": "direto e amigável",
        "objetivo": "levar o lead para um test drive ou uma simulação",
        "objecoes": ["vou pensar", "achei mais barato em outro lugar", "preciso vender o meu carro antes"],
        "proibido": [r"cr[eé]dito\s+aprovado", r"aprova[cç][aã]o\s+(garantida|certa)", r"sem consulta"],
        "regra_extra": "Não prometa taxa, aprovação de crédito ou valor de avaliação do usado.",
    },
    "investimentos": {
        "nome": "Investimentos",
        "tom": "sóbrio, transparente e educativo",
        "objetivo": "marcar uma conversa para entender o perfil e os objetivos do cliente",
        "objecoes": ["já tenho assessor", "tenho receio de risco", "não tenho muito para investir"],
        "proibido": [r"rentabilidade\s+garantida", r"retorno\s+garantido", r"ganhe\s+\d+\s?%", r"sem\s+risco"],
        "regra_extra": "Nunca prometa ou sugira rentabilidade; não recomende produto específico por mensagem.",
    },
    "marketing": {
        "nome": "Marketing",
        "tom": "profissional e direto",
        "objetivo": "marcar um diagnóstico rápido de 15 minutos",
        "objecoes": ["já temos agência", "não temos orçamento", "tentamos e não funcionou"],
        "proibido": [r"dobre\s+(suas\s+)?vendas", r"resultados?\s+garantidos?"],
        "regra_extra": "Não prometa resultado; fale de diagnóstico e de processo.",
    },
    "consultoria": {
        "nome": "Consultoria",
        "tom": "profissional e curioso sobre o problema do cliente",
        "objetivo": "marcar uma conversa de descoberta de 15 minutos",
        "objecoes": ["não temos tempo agora", "fazemos isso internamente", "já contratamos outra consultoria"],
        "proibido": [r"resultados?\s+garantidos?"],
        "regra_extra": "Não prometa resultado; foque no problema que o lead mencionou.",
    },
    "tecnologia": {
        "nome": "Tecnologia",
        "tom": "técnico e objetivo",
        "objetivo": "agendar uma demonstração curta de 20 minutos",
        "objecoes": ["já usamos outra ferramenta", "não é prioridade agora", "preocupação com segurança dos dados"],
        "proibido": [r"100\s?%\s*seguro", r"sem\s+falhas"],
        "regra_extra": "Não prometa disponibilidade ou segurança absolutas.",
    },
}


def get(vertical: str) -> dict:
    if vertical not in PLAYBOOKS:
        raise ValueError(f"vertical inválida: {vertical}. Use: {', '.join(PLAYBOOKS)}")
    return PLAYBOOKS[vertical]


def check_guardrails(vertical: str, texts: dict[str, str]) -> list[str]:
    """Retorna lista de avisos 'campo: trecho proibido'. Vazia = nada encontrado."""
    pats = COMUM_PROIBIDO + get(vertical)["proibido"]
    flags = []
    for field, text in texts.items():
        for pat in pats:
            m = re.search(pat, text or "", re.IGNORECASE)
            if m:
                flags.append(f"{field}: '{m.group(0)}'")
    return flags
