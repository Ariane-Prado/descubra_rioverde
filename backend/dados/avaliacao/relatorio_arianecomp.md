# Relatório de avaliação — arianecomp

Gerado em 2026-11-29T19:51:55 pelo protocolo `scripts/avaliar_qualidade.py` v1.0 (commit `5978170`).

## 1. Especificações da máquina

| Item | Valor |
|---|---|
| Sistema | Windows 11 (10.0.26300) |
| CPU | Intel(R) Core(TM) i7-9750H CPU @ 2.60GHz |
| Núcleos | 12 |
| RAM (GB) | 15.8 |
| GPU | NVIDIA GeForce RTX 2060, 6144 MiB, Intel(R) UHD Graphics 630, SuperDisplay Virtual Adapter, NVIDIA GeForce RTX 2060 |
| Python | 3.13.1 |
| Ollama | 0.40.18 |
| OLLAMA_MODEL | llama3.2:3b |
| OLLAMA_MAX_TOKENS | 500 |
| GEMINI_MODEL | gemini/gemini-3.6-flash |
| GEMINI_RACIOCINIO | low |
| Chave do Gemini configurada | True |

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
| Gemini | 12 (12) | 19.03 | 17.9 | 12.04 | 33.42 | 98.9% | 9.6 | 2 / 0.17 | 100.0% |
| Llama local | 12 (12) | 15.81 | 15.28 | 12.18 | 22.94 | 97.5% | 8.4 | 92 / 7.67 | 50.0% |
| Cache | 2 (2) | 0.0 | 0.0 | 0.0 | 0.0 | 100.0% | 5 | não se aplica (sem LLM) | — |
| Plano B | 12 (12) | 0.01 | 0.01 | 0.0 | 0.01 | 97.8% | 10.8 | não se aplica (sem LLM) | — |

### 3.1 Tempo (s) e consistência por cenário

| Cenário | Gemini tempo | Gemini consist. | Llama local tempo | Llama local consist. | Plano B tempo | Plano B consist. |
|---|---|---|---|---|---|---|
| C1 | 21.48 | 100.0% | 15.24 | 95.0% | 0.01 | 100.0% |
| C2 | 16.03 | 100.0% | 16.43 | 100.0% | 0.01 | 100.0% |
| C3 | 12.88 | 93.3% | 12.69 | 90.0% | 0.01 | 86.7% |
| C4 | 29.32 | 100.0% | 21.8 | 100.0% | 0.01 | 100.0% |
| C5 | 16.7 | 100.0% | 15.41 | 100.0% | 0.01 | 100.0% |
| C6 | 17.77 | 100.0% | 13.29 | 100.0% | 0.0 | 100.0% |

### 3.2 Tempo por agente (média em segundos)

| Modo | Pesquisador | Planejador | Verificador | Tokens de prompt por roteiro |
|---|---|---|---|---|
| Gemini | 4.81 | 6.52 | 6.51 | 7188 |
| Llama local | 6.17 | 2.77 | 5.17 | 4578 |

### 3.3 Detalhe das checagens

| Modo | Cenário | Horário | Períodos | Sem repetição | Cobertura interesses | Título | Observações |
|---|---|---|---|---|---|---|---|
| gemini | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | remoção indevida: 21 |
| gemini | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C3 | ✔ | ✔ | ✔ | 67% | ✔ | sem: jantar |
| gemini | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C6 | ✔ | ✔ | ✔ | — | ✔ | — |
| gemini | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | nomes?: Religioso e Natural Um |
| gemini | C3 | ✔ | ✔ | ✔ | 67% | ✔ | sem: jantar |
| gemini | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | — |
| gemini | C6 | ✔ | ✔ | ✔ | — | ✔ | — |
| local | C1 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:031, planejador:018, planejador:044, planejador:044, planejador:018; JSON inválido |
| local | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:1, pesquisador:2, pesquisador:3, pesquisador:4, pesquisador:5, pesquisador:6, planejador:031, planejador:018, planejador:044, planejador:007; JSON inválido |
| local | C3 | ✔ | ✔ | ✔ | 33% | ✔ | sem: jantar, vida_noturna; ids fora: planejador:031, planejador:018, planejador:044, planejador:007; remoção indevida: 61 |
| local | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:11, pesquisador:14, pesquisador:18, pesquisador:20, pesquisador:10, pesquisador:12, pesquisador:14, pesquisador:18, pesquisador:10, pesquisador:12, planejador:018, planejador:031, planejador:044, planejador:007, planejador:044, planejador:007; JSON inválido |
| local | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:031, planejador:018, planejador:044, planejador:007, planejador:007; JSON inválido |
| local | C6 | ✔ | ✔ | ✔ | — | ✔ | remoção indevida: 100 |
| local | C1 | ✔ | ✔ | ✔ | 50% | ✔ | sem: pesca; ids fora: planejador:031, planejador:018, planejador:044, planejador:044; remoção indevida: 5, 23, 3, 1 |
| local | C2 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:1, pesquisador:2, pesquisador:3, pesquisador:4, pesquisador:5, pesquisador:6, planejador:044, planejador:007; remoção indevida: 27, 29, 16, 17, 36, 53, 35, 15 |
| local | C3 | ✔ | ✔ | ✔ | 67% | ✔ | sem: jantar; ids fora: planejador:031, planejador:018, planejador:044, planejador:007 |
| local | C4 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: planejador:007, planejador:044, planejador:18; JSON inválido |
| local | C5 | ✔ | ✔ | ✔ | ✔ | ✔ | ids fora: pesquisador:1, pesquisador:2, pesquisador:3, pesquisador:4, pesquisador:5, planejador:018, planejador:031, planejador:044, planejador:007; JSON inválido |
| local | C6 | ✔ | ✔ | ✔ | — | ✔ | nomes?: Acesso Limitado Verifique; remoção indevida: 100 |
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
| C1 | 1_com_internet | gemini | gemini | ✔ | 15.29 | cache gravado: sim |
| C1 | 2_sem_internet_com_cache | cache | cache | ✔ | 0.0 | — |
| C1 | 3_sem_internet_sem_cache | local | local | ✔ | 14.92 | — |
| C1 | 4_sem_internet_sem_ollama | offline | offline | ✔ | 0.01 | — |
| C5 | 1_com_internet | gemini | gemini | ✔ | 17.34 | cache gravado: sim |
| C5 | 2_sem_internet_com_cache | cache | cache | ✔ | 0.0 | — |
| C5 | 3_sem_internet_sem_cache | local | local | ✔ | 16.77 | — |
| C5 | 4_sem_internet_sem_ollama | offline | offline | ✔ | 0.01 | — |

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
