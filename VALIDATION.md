# Roteiro de validação (antes de investir mais código)

## O que 30 envios provam — e o que não provam
Reply rate de cold email costuma ficar entre 1% e 5%. Com 30 envios você espera 0 a 2 respostas:
isso NÃO valida conversão. Serve para validar três coisas:
1. **Entregabilidade** — os e-mails chegam na caixa de entrada?
2. **Qualidade dos dados** — taxa de bounce dos leads da Apollo.
3. **Qualidade dos e-mails** — alguém responde "como conseguiu meu e-mail?" ou "isso é spam"?

Para decidir se o canal funciona, planeje **150–200 envios por segmento** (depois do teste de 30).

## Passo 0 — Infraestrutura (dia 0)
- Domínio dedicado (nunca o principal) + caixa Google Workspace.
- SPF, DKIM e DMARC configurados. Teste em mail-tester.com (meta: 9+/10).
- Site simples no domínio e perfil do LinkedIn coerentes com o remetente.
- Rode com `DRY_RUN=true` e leia a lista de "would_send".

## Passo 1 — Teste de caixa (dia 1–2)
- Envie 5 e-mails para contas SUAS (Gmail, Outlook, Yahoo) e veja: caixa de entrada, Promoções ou spam?
- Se cair em spam: pare, revise DNS e o texto, não escale.

## Passo 2 — 30 envios reais (dias 3–8)
- UM segmento estreito (ex.: SaaS B2B de 11–50 funcionários nos EUA com cargo CEO/Founder).
- ~6 por dia. Leia e aprove cada e-mail manualmente.
- `POST /inbox/check` todo dia; responda cada resposta na hora, pelo Gmail.

## Métricas e regras de parada
| Métrica | OK | Pare e investigue |
|---|---|---|
| Bounce | < 2% | > 5% (dados ruins ou domínio queimado) |
| Reclamação de spam | 0 | qualquer uma |
| E-mails em spam no teste | 0 | qualquer um |
| Respostas "remover" | poucas | > 10% |

## Passo 3 — A validação que importa: alguém PAGA?
A pergunta de negócio não é "o e-mail funciona", é "fundadores SaaS de $10–50k MRR pagam por isso?".
- Use a própria ferramenta para prospectar esses fundadores e ofereça o produto.
- Meta mínima antes da fase 5 completa: **3 pessoas dispostas a pagar** (pré-venda ou piloto pago).
- Concorrência existe (Explee, Apollo, Instantly, Smartlead, Clay). Defina em uma frase por que um
  fundador escolheria o seu. Se a resposta for só "é mais barato", é fraco.

## Decisão
- Entregabilidade ruim → corrija infraestrutura antes de qualquer feature.
- Entregabilidade boa + zero interesse após ~150 envios → mude o segmento ou a oferta.
- 3+ pagantes → continue a fase 5 (painel, follow-ups, onboarding).
