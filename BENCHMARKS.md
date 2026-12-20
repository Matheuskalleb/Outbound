# Benchmarks do Explee em reais

Câmbio de referência: **R$ 5,77 por US$ 1** (fechamento de 16/12/2026).
Para atualizar: ajuste `FX_USD_BRL` no `.env` (ou use `app/fx.py` com `live=True`) e refaça as contas.

Fonte: página pública do Explee (dez/2026). São números de comunicação da própria empresa,
não auditados. Os depoimentos são os melhores casos.

| Item | Explee (USD) | Em reais |
|---|---|---|
| Preço por e-mail enviado | US$ 0,04 | R$ 0,23 |
| Créditos de entrada | US$ 30 | R$ 173,10 |
| Esses créditos rendem | ~750 e-mails | ~750 e-mails |
| Lote mínimo de cobrança | US$ 5 | R$ 28,85 |
| Leads quentes por US$ 30 (claim) | 2 a 6 | 2 a 6 |
| Custo por lead quente (claim: US$ 30 / 2–6) | US$ 5 a 15 | R$ 28,85 a 86,55 |
| Custo por lead quente, mediana do FAQ | US$ 9 | R$ 51,93 |
| Custo por lead quente, faixa do FAQ | US$ 1 a 20 | R$ 5,77 a 115,40 |
| Custo por lead quente, depoimentos | US$ 1,71 a 6,67 | R$ 9,87 a 38,49 |

Comparativos (preços de listas públicas, podem estar desatualizados):
| Ferramenta | Preço | Em reais |
|---|---|---|
| Salesforge (plano anual, a partir de) | US$ 40/mês | R$ 230,80/mês |
| Speedio (a partir de) | R$ 1.149/mês | — |
| Reev (plano anual, a partir de) | R$ 99 | — |

## O que isso diz para o nosso preço
- O Explee inclui a busca de leads no preço e envia das caixas deles. Nosso custo real por e-mail
  ainda NÃO foi calculado.
- Os pacotes antigos (placeholder) custavam cerca de R$ 0,29/e-mail em dólar (US$ 0,29): quase
  7x o Explee. Foram rebaseados em reais: R$ 0,29, R$ 0,26 e R$ 0,22 por e-mail.
- Custo por e-mail = Claude (tokens) + dados de leads + caixa de envio (Workspace) + taxas do
  Stripe + custo de suporte. Calcule cada um antes de fixar o preço.
- Use "custo por lead quente" como métrica central, como o Explee, mas defina a conta:
  gasto total da campanha / respostas que avançam o negócio.

## Definição de "lead quente" (nossa, a validar)
Resposta que avança a venda: pede preço, proposta, material, ou aceita uma ligação/reunião.
Não conta: "remover", fora do escritório, curiosidade sem intenção.

## Funções do Explee que valem entrar no nosso backlog (reimplementar, sem copiar expressão)
- Prévia grátis a partir do domínio, antes do cadastro.
- Orçamento diário definido pelo cliente.
- Custo por lead quente como métrica principal.
- Link de agendamento enviado automaticamente na resposta positiva.
- Segmentos com nota de aderência ao ICP.
- Envio de CSV próprio (já planejado no Modo B).
- Cobrança por uso com lote mínimo.
- Programa de afiliados e documentação de API (fase posterior).

## Custo por e-mail e margem
Veja `custo-por-email.xlsx`. Todas as premissas de custo (preço de tokens, plano de dados, taxas do Stripe,
impostos) são PROVISÓRIAS e estão marcadas em amarelo na aba Premissas.
