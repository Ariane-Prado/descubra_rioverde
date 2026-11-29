# Relatório de avaliação — macbook-air-de-rafaell

Gerado em 2026-11-29T18:53:33 pelo protocolo `scripts/avaliar_qualidade.py` v1.0 (commit `2c5a807`).

## 1. Especificações da máquina

| Item | Valor |
|---|---|
| Sistema | macOS 27.0 |
| CPU | Apple M2 |
| Núcleos | 8 |
| RAM (GB) | 16.0 |
| GPU | Apple M2 (8 núcleos de GPU) |
| Python | 3.12.16 |
| Ollama | 0.40.19 |
| OLLAMA_MODEL | llama3.2:3b |
| OLLAMA_MAX_TOKENS | 500 |
| GEMINI_MODEL | gemini/gemini-3.6-flash |
| GEMINI_RACIOCINIO | low |
| Chave do Gemini configurada | False |

## 2. Cenários do protocolo

| Cenário | Descrição | Perfil |
|---|---|---|
| C1 | 1 dia, sexta, manhã+tarde | `{"interesses": ["cachoeiras", "pesca"], "dias": 1, "dia_semana": "sex", "periodos": ["manha", "tarde"]}` |
| C2 | domingo, restrição de abertura | `{"interesses": ["historia", "parques", "cafes"], "dias": 1, "dia_semana": "dom", "periodos": ["manha", "tarde"]}` |
| C3 | noite + vida noturna | `{"interesses": ["barzinho", "jantar", "vida_noturna"], "dias": 1, "dia_semana": "sab", "periodos": ["noite"]}` |
| C4 | múltiplos dias, sem repetição | `{"interesses": ["gastronomia", "parques", "compras", "cafes"], "dias": 3, "dia_semana": "sex", "periodos": ["manha", "tarde", "noite"]}` |
| C5 | família + pedido livre | `{"interesses": ["familia", "parques"], "outro": "sorvete", "observacoes": "passeio tranquilo com crianças", "dias": 1, "dia_semana": "sab", "periodos": ["manha", "tarde"]}` |
| C6 | interesses vazios / genérico | `{"interesses": [], "dias": 1, "dia_semana": "qua", "periodos": ["manha", "tarde"]}` |

## 3. Comparativo Gemini × Llama local × Cache × Plano B

| Modo | Execuções (no modo esperado) | Tempo médio (s) | Mediana (s) | Mín (s) | Máx (s) | Consistência média | Paradas/roteiro | Alucinações (total / média) | JSON válido (CoVe) |
|---|---|---|---|---|---|---|---|---|---|
| Gemini | não executado | — | — | — | — | — | — | — | — |
| Llama local | 12 (12) | 30.58 | 27.18 | 16.71 | 51.19 | 98.3% | 8.6 | 95 / 7.92 | 41.7% |
| Cache | 2 (2) | 0.0 | 0.0 | 0.0 | 0.0 | 100.0% | 5 | não se aplica (sem LLM) | — |
| Plano B | 12 (12) | 0.0 | 0.0 | 0.0 | 0.01 | 97.8% | 10.8 | não se aplica (sem LLM) | — |

> **Gemini não executado nesta máquina** (sem `GEMINI_API_KEY` no `.env`). Preencha a chave e rode o script de novo para completar a coluna.

### 3.1 Tempo (s) e consistência por cenário

| Cenário | Gemini tempo | Gemini consist. | Llama local tempo | Llama local consist. | Plano B tempo | Plano B consist. |
|---|---|---|---|---|---|---|
| C1 | — | — | 17.31 | 100.0% | 0.01 | 100.0% |
| C2 | — | — | 29.25 | 100.0% | 0.0 | 100.0% |
| C3 | — | — | 23.85 | 90.0% | 0.0 | 86.7% |
| C4 | — | — | 48.92 | 100.0% | 0.01 | 100.0% |
| C5 | — | — | 26.12 | 100.0% | 0.0 | 100.0% |
| C6 | — | — | 38.03 | 100.0% | 0.0 | 100.0% |

### 3.2 Tempo por agente (média em segundos)

| Modo | Pesquisador | Planejador | Verificador | Tokens de prompt por roteiro |
|---|---|---|---|---|
| Llama local | 9.2 | 9.6 | 11.75 | 4646 |

### 3.3 Detalhe das checagens

| Modo | Cenário | Horário | Períodos | Sem repetição | Cobertura interesses | Título | Observações |
|---|---|---|---|---|---|---|---|
| local | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:031, planejador:018, planejador:044, planejador:059, planejador:044, planejador:059; JSON inválido |
| local | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:1, pesquisador:2, pesquisador:3, pesquisador:4, pesquisador:5, pesquisador:6, planejador:031, planejador:018, planejador:044, planejador:007; JSON inválido |
| local | C3 | ✔ | ✔ | ✔ | 33% | ✔ | sem: jantar, vida_noturna; ids fora: planejador:031, planejador:018, planejador:044, planejador:007, planejador:044; remoção indevida: 61 |
| local | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:11, pesquisador:14, pesquisador:20, pesquisador:10, pesquisador:12, pesquisador:10, pesquisador:13, planejador:018, planejador:007, planejador:44, planejador:44; JSON inválido |
| local | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:018, planejador:031, planejador:044, planejador:007, planejador:007; JSON inválido |
| local | C6 | ✔ | ✔ | ✔ | — | ✔ | JSON inválido |
| local | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:031, planejador:018, planejador:044; JSON inválido |
| local | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:031, planejador:018, planejador:044, planejador:007, planejador:032, planejador:039, planejador:007, planejador:044, planejador:018, planejador:031, planejador:039; JSON inválido |
| local | C3 | ✔ | ✔ | ✔ | 67% | ✔ | sem: jantar; nomes?: Gramadinho Bar e Restaurante e Privilège Lounge |
| local | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:082, planejador:084, planejador:085, planejador:086, planejador:087, planejador:088, planejador:089, planejador:090, planejador:091, planejador:092, planejador:093, planejador:094, planejador:095, planejador:096, planejador:097, planejador:098, planejador:099, planejador:103, planejador:104, planejador:105, planejador:106, planejador:107, planejador:108, planejador:109, planejador:110, planejador:111, planejador:112, planejador:113, planejador:114 |
| local | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:018, planejador:031, planejador:044, planejador:007; remoção indevida: 117 |
| local | C6 | ✔ | ✔ | ✔ | — | ✔ | remoção indevida: 60 |
| offline | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C3 | ✔ | ✔ | ✔ | 33% | ✔ | sem: jantar, vida_noturna |
| offline | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C6 | ✔ | ✔ | ✔ | — | ✔ | — |
| offline | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C3 | ✔ | ✔ | ✔ | 33% | ✔ | sem: jantar, vida_noturna |
| offline | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| offline | C6 | ✔ | ✔ | ✔ | — | ✔ | — |

## 4. Teste de contingência (modo automático `agentes`)

| Cenário | Condição | Esperado | Obtido | Resultado | Tempo (s) | Observação |
|---|---|---|---|---|---|---|
| C1 | 1_com_internet | local | local | ✔ | 21.99 | sem GEMINI_API_KEY: o sistema pula o Gemini direto (esperado = local); cache gravado: sim |
| C1 | 2_sem_internet_com_cache | cache | cache | ✔ | 0.0 | — |
| C1 | 3_sem_internet_sem_cache | local | local | ✔ | 20.43 | — |
| C1 | 4_sem_internet_sem_ollama | offline | offline | ✔ | 0.0 | — |
| C5 | 1_com_internet | local | local | ✔ | 43.98 | sem GEMINI_API_KEY: o sistema pula o Gemini direto (esperado = local); cache gravado: sim |
| C5 | 2_sem_internet_com_cache | cache | cache | ✔ | 0.0 | — |
| C5 | 3_sem_internet_sem_cache | local | local | ✔ | 39.35 | — |
| C5 | 4_sem_internet_sem_ollama | offline | offline | ✔ | 0.01 | — |

## 5. Experimento de latência do modo local (antes × depois)

Mesmos 6 cenários, execução intercalada (todas as variantes em cada cenário, ordem rotativa), modelo aquecido antes de cronometrar.

| Variante | Modelo | Max tokens | No modo esperado | Tempo médio (s) | Máx (s) | Δ vs padrão | Pesq. | Plan. | Verif. | Consistência | Alucinações (média) | JSON válido |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| padrao | llama3.2:3b | 500 | 12/12 | 36.25 | 76.86 | +0% | 13.54 | 10.24 | 12.44 | 98.3% | 6.25 | 58.3% |
| max_tokens_300 | llama3.2:3b | 300 | 12/12 | 30.26 | 47.1 | -17% | 10.6 | 8.26 | 11.36 | 98.9% | 6.75 | 33.3% |
| llama3.2_1b | llama3.2:1b | 500 | 12/12 | 23.79 | 33.02 | -34% | 8.09 | 7.5 | 8.17 | 97.8% | 15.67 | 50.0% |
| qwen2.5_3b | qwen2.5:3b | 500 | 12/12 | 33.55 | 68.27 | -7% | 9.02 | 10.16 | 14.35 | 98.9% | 3.83 | 83.3% |
| qwen2.5_3b_300 | qwen2.5:3b | 300 | 12/12 | 29.47 | 45.21 | -19% | 8.16 | 8.71 | 12.57 | 98.3% | 1.67 | 33.3% |

**Conclusão automática:** nenhuma variante ficou ≥10% mais rápida sem piorar consistência, alucinação ou JSON válido. Manter a configuração padrão.

## 6. Auditoria da base `atrativos.csv`

- **Atrativos válidos:** 115 de 115 linhas; **incompletos:** 0.
- **Achados por gravidade:** {'alta': 0, 'media': 10, 'baixa': 80, 'info': 2}.
- **Categorias:** cafes (26), gastronomia (23), parques (13), compras (13), barzinho (11), pesca (8), historia (7), cachoeiras (5), vida_noturna (3), danca (2), leitura (2), cultura (1), esporte (1).

| Gravidade | Tipo | Achado |
|---|---|---|
| info | ids_com_lacuna | ids sem registro (removidos?): 98, 99 |
| media | coordenada_igual | mesma coordenada (-17.7892, -50.9268): Praça Morada do Sol x Feira Livre Morada do Sol |
| media | coordenada_igual | mesma coordenada (-17.7932, -50.9178): Praça da Matriz (Plácido de Castro) x Igreja Matriz de Nossa Senhora das Dores |
| media | categoria_fora_do_formulario | categoria 'cultura' (1 lugares) não corresponde a nenhum bloco do formulário |
| media | categoria_fora_do_formulario | categoria 'danca' (2 lugares) não corresponde a nenhum bloco do formulário |
| media | categoria_fora_do_formulario | categoria 'leitura' (2 lugares) não corresponde a nenhum bloco do formulário |
| media | cobertura_baixa | interesse 'Jantar especial' tem só 0 lugar(es) |
| media | cobertura_baixa | interesse 'Esporte' tem só 1 lugar(es) |
| media | cobertura_sem_dia | interesse 'Esporte' sem nenhum lugar aberto em: segunda-feira |
| media | cobertura_sem_dia | interesse 'Vida noturna' sem nenhum lugar aberto em: segunda-feira, terça-feira |
| media | tag_refeicao_sem_campo | The Best Açaí Rio Verde (Jardim Goiás): tags citam refeição mas serve_refeicao=nao |
| info | tags_sem_virgula | tags separadas por espaço (README pede vírgula): 'ar livre' e 'pôr do sol' viram palavras soltas |

Achados de gravidade baixa (resumo): campo_opcional_vazio: 11, descricao_com_nota_interna: 8, coordenada_aproximada: 61. Lista completa: `python scripts/auditar_base.py`.

## 7. Análise e recomendações (escrita à mão)

### 7.1 Como ler os números desta máquina

- **MacBook Air M2 não tem ventoinha.** Em baterias longas ele reduz o clock (throttling). Na 1ª rodada, a mesma
  configuração padrão levou 30,6 s na fase 1 e 36,1 s no fim da bateria (+18%), sem mudar nada. Por isso o
  experimento da seção 5 foi refeito **intercalado** (todas as variantes rodam em cada cenário, em ordem rotativa,
  com o modelo carregado antes de cronometrar) e a comparação abaixo é **pareada** (mesmo cenário e repetição).
- O desvio-padrão do tempo no modo local fica entre 6 e 15 s. Diferenças menores que ~10% não são conclusivas com
  12 execuções por variante.
- **Gemini não foi medido** nesta máquina (sem `GEMINI_API_KEY`). A contingência com internet caiu, como esperado,
  direto no Llama local e gravou o cache.

### 7.2 Experimento de latência — comparação pareada com o padrão (llama3.2:3b, 500 tokens)

| Variante | Mediana (s) | Δ pareado (mediana) | Mais rápida em | Alucinações/roteiro | JSON válido | Ids copiados do exemplo |
|---|---|---|---|---|---|---|
| padrão (llama3.2:3b, 500) | 31,7 | — | — | 6,25 | 58% | 44 |
| llama3.2:3b, 300 tokens | 29,2 | −16% | 8/12 | 6,75 | 33% | 50 |
| llama3.2:1b, 500 tokens | 24,1 | −33% | 11/12 | 15,67 | 50% | 155 |
| qwen2.5:3b, 500 tokens | 30,9 | −10% | 8/12 | 3,83 | **83%** | 14 |
| qwen2.5:3b, 300 tokens | 27,8 | −14% | 10/12 | **1,67** | 33% | 4 |

Na 1ª rodada (não intercalada), `OLLAMA_MAX_TOKENS=200` deixou 10 de 12 respostas do Verificador com JSON inválido.

**Conclusões:**

1. **Onde está o tempo:** os 3 agentes pesam parecido (≈9–13 s cada). O Verificador é o mais lento porque escreve
   a resposta mais longa (≈650 tokens de saída). O prompt total chega a ≈4.600 tokens por roteiro, boa parte vinda
   do texto que o próprio CrewAI acrescenta a cada agente.
2. **Reduzir `OLLAMA_MAX_TOKENS` corta tempo, mas quebra o JSON do Verificador**: a resposta é cortada no meio
   (truncamento foi a causa de quase todos os JSON inválidos). Com JSON inválido, o resumo, as verificações e os
   avisos da IA somem e o sistema usa textos padrão. **Não recomendado** como mudança isolada.
3. **llama3.2:1b é o mais rápido (−33%), mas alucina 2,5× mais** (copia os ids do exemplo do prompt em quase todas
   as respostas). **Não recomendado.**
4. **qwen2.5:3b é a melhor troca qualidade × tempo**: mesmo tempo ou um pouco menos (−10%, não conclusivo),
   **40% menos alucinações** e **83% de JSON válido** (contra 58%). Fica como recomendação para a dupla decidir,
   porque o projeto e a apresentação citam o Llama como modelo local.
5. **Nenhuma configuração padrão foi alterada** no código ou no `.env.example`. `pytest -v` continua 12/12.

### 7.3 Problemas de qualidade encontrados no modo local

- **Cópia do exemplo few-shot:** o Planejador do Llama repete as linhas do `EXEMPLO_PLANO` (ids `031`, `018`,
  `044`, `007`). Como esses ids existem na base (31, 18, 44, 7), o código aceita alguns deles se estiverem entre os
  escolhidos. A trava determinística (`agendar` só usa ids da lista) impede que entrem lugares fora dos candidatos,
  mas a ordem de prioridade fica contaminada.
  *Sugestão:* trocar os ids do exemplo por ids que não existem (ex.: `901`, `902`…) ou por marcadores (`<id>`).
- **Remoções indevidas:** o Verificador propõe remover paradas que estão abertas (dia e horário conferidos). No modo
  local isso já é ignorado pelo código; no Gemini a remoção é aceita até metade das paradas — vale medir com a chave.
- **Nome inventado detectado:** em uma execução o Verificador citou "Belo Horizonte" no resumo.

### 7.4 Próximos passos sugeridos (não aplicados)

1. Rodar o protocolo com `GEMINI_API_KEY` para completar a coluna Gemini e o teste "com internet → gemini".
2. Testar, com o mesmo protocolo, um Verificador mais enxuto no modo local (no máximo 2 verificações e 1 aviso,
   já que título e `remover` são descartados no modo local): deve reduzir o tempo **e** o truncamento.
3. Trocar os ids do `EXEMPLO_PLANO` (item 7.3) e medir de novo as alucinações.
4. Base: cadastrar lugares na categoria `jantar` (hoje 0 — o cenário C3 nunca cobre "Jantar especial"),
   mapear `danca`, `leitura` e `cultura` para algum bloco do formulário e incluir opções de vida noturna para
   segunda e terça.

### 7.5 Principais achados da auditoria do `atrativos.csv`

- 115 atrativos, **0 incompletos**, **nenhum achado de gravidade alta** (sem coordenadas fora de Rio Verde, sem
  horários inválidos, sem dias mal formatados, sem duplicatas de id).
- **Cobertura:** "Jantar especial" tem **0** lugares; "Esporte" tem 1 (fechado na segunda); "Vida noturna" tem 3 e
  nenhum abre segunda ou terça.
- **Categorias fora do formulário:** `danca` (2), `leitura` (2), `cultura` (1) — só aparecem por busca de texto.
- **Coordenadas repetidas:** Praça Morada do Sol × Feira Livre Morada do Sol; Praça da Matriz × Igreja Matriz
  (prováveis aproximações, não duplicatas). 61 lugares têm coordenada com só 3 casas decimais (~100 m).
- **Textos internos visíveis:** 8 descrições começam com "Ativo e aberto (…)", nota de auditoria que aparece para o
  visitante.
- **Tags:** separadas por espaço (o README pede vírgula); "The Best Açaí" tem tag de refeição com `serve_refeicao=nao`.
- Ids 98 e 99 não existem mais (removidos no commit `2c5a807`).
