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
