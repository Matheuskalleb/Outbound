# Outbound IA — Posicionamento e plano de produto (v2)

> Rascunho de trabalho. As hipóteses abaixo ainda NÃO foram validadas com clientes.
> Pesquisa de mercado de dez/2026 baseada em páginas públicas e blogs de fornecedores.

## 1. Em uma frase
Motor de prospecção e ativação de leads com IA para vendas consultivas no Brasil:
encontra ou recebe os leads, descobre quem está quente, prepara a abordagem
(e-mail, WhatsApp assistido, ligação) e só envia o que o vendedor aprova.

## 2. O que mantemos da base (modelo Explee)
Fluxo: site/ICP -> leads -> mensagem personalizada -> follow-up -> resposta -> reunião.
Cobrança por uso, sem mensalidade por vaga, e métrica de custo por lead quente.
(Reimplementamos FUNÇÕES, não copiamos textos, visual, imagens, depoimentos ou nome.)

## 3. Dois modos de uso
| Modo | Para quem | Origem dos leads |
|---|---|---|
| **A. Descobrir** | B2B: marketing, consultoria, tecnologia | IA acha empresas/decisores (Apollo, depois dados BR) |
| **B. Ativar sua base** | consórcio, imobiliária, autos, investimentos | CSV/CRM do próprio cliente (anúncios, portais, indicações) |

Por que o modo B existe: vendedores dessas áreas já têm leads. A dor costuma ser
responder rápido, saber quem está quente e fazer follow-up. Também reduz o risco de LGPD
(não compramos lista de pessoa física).

## 4. Playbooks por vertical (motor único, pacotes configuráveis)
Cada vertical traz ICP-modelo, tom, roteiro de ligação (30 s), objeções comuns e guardrails.
| Vertical | Comprador | Canal forte | Guardrail de exemplo (validar com jurídico) |
|---|---|---|---|
| Consórcio | PF e PJ | WhatsApp, ligação | nunca prometer contemplação garantida |
| Imobiliária | PF | WhatsApp, ligação | não afirmar preço/condição sem confirmação |
| Autos | PF e frotistas | WhatsApp | não prometer taxa/aprovação |
| Investimentos | PF e PJ | e-mail, reunião | não prometer rentabilidade; regras CVM/ANBIMA |
| Marketing / Consultoria / Tecnologia | PJ | e-mail, LinkedIn | sem promessas de resultado |

Lançamento: motor horizontal, MAS começar com 1 vertical (consórcio, onde há conhecimento
do domínio) para ter mensagem de venda clara. Abrir as demais depois do 1º pagante.

## 5. Diferenciais próprios
1. **Direto ao decisor, sem intermediário** e com discrição por padrão.
2. **Aprovação humana + explicação**: o sistema mostra por que escolheu cada lead e cada gancho.
3. **Temperatura do lead** (frio, morno, quente, curioso) com próximo passo sugerido.
4. **Roteiro de ligação de 30 s** + abordagem de secretária/porteiro.
5. **Guardrails de compliance por vertical** (lista de promessas proibidas, opt-out obrigatório).
6. **WhatsApp assistido**: mensagem pronta com link wa.me, o humano envia (sem disparo em massa).
7. **Preço em reais, Pix, sem IOF**, cobrança por uso.
8. **Parceria com contadoras/agências: opcional**, só como canal de aquisição do app.

## 6. Melhorias vindas de ferramentas consolidadas
| Origem | Ideia a reimplementar |
|---|---|
| Instantly / Smartlead | várias caixas de envio, rede de warm-up, caixa de entrada unificada |
| Meetime | cadências multicanal (ligação, e-mail, WhatsApp) e métricas por etapa |
| Salesforge / Explee | agente que decide o próximo passo e responde com aprovação |
| Econodata / Speedio | dados brasileiros por CNAE, porte e cidade |
| Ramper | agenda inteligente de reuniões |
| RD Station / Pipedrive | integração com CRM |
| Explee | orçamento diário, custo por lead quente, prévia grátis pelo domínio |

## 7. Backlog priorizado
- **P0** Verificador de DNS (SPF, DKIM, DMARC) — necessário para o teste de 30 envios.
- ~~P1 Modo B: importar CSV -> classificar temperatura -> gerar roteiro de ligação e mensagem.~~ **Feito (v0.5, falta validar com leads reais).**
- **P1** Classificar respostas + sequência de follow-up (com aprovação).
- **P1** Guardrails por vertical (primeiro: consórcio).
- **P1** Métrica de custo por lead quente + orçamento diário por campanha.
- **P2** Prévia grátis por domínio; link de agendamento automático na resposta positiva.
- **P2** WhatsApp assistido; agenda (Cal.com); custo por lead quente; integração RD/Pipedrive.
- **P3** Dados por CNAE/CNPJ (lembrar: e-mail do CNPJ costuma ser do contador); painel web.

## 8. Riscos
- LGPD: pessoa física exige base legal e opt-out claros. Consulte um advogado.
- WhatsApp: mensagens frias em massa arriscam banimento; por isso o modo é assistido.
- Verticais reguladas (consórcio, investimentos, imobiliária): confirmar regras de publicidade.
- Posicionamento largo demais vira genérico: por isso playbooks e lançamento em 1 vertical.
- Marca: verificar disponibilidade do nome antes de lançar.

## 9. Benchmarks de preço e funções do Explee
Veja `BENCHMARKS.md` (valores convertidos para reais ao câmbio de R$ 5,77).
Referência: ~R$ 0,23 por e-mail, com leads incluídos. Nosso preço-alvo inicial: R$ 0,22 a R$ 0,29.

## 10. Critério de decisão
3 clientes dispostos a pagar na vertical inicial antes de investir em painel e novas verticais.
