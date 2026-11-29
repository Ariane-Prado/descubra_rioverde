"""Auditoria automática da base de atrativos (dados/atrativos.csv).

Somente leitura: lista os achados, não altera a planilha.

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/auditar_base.py            # relatório em texto
    .venv/bin/python scripts/auditar_base.py --json     # achados em JSON
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.base_conhecimento import (CAMINHO_PADRAO, DIAS, BaseAtrativos, distancia_km,  # noqa: E402
                                   ler_dias, normalizar, para_minutos)
from app.modelos import INTERESSES, NOMES_DIAS, PERIODOS  # noqa: E402

# Centro de Rio Verde (Praça da Matriz) e raio aceito para o município (zona rural incluída)
CENTRO = (-17.7923, -50.9192)
RAIO_MUNICIPIO_KM = 60      # já com o fator 1,3 de trajeto da distancia_km
RAIO_URBANO_KM = 12         # além disso, sem "precisa_carro=sim" é suspeito
VALORES_REFEICAO = {"nao", "almoco", "jantar", "almoco_e_jantar"}
PALAVRAS_DIAS = r"(seg|ter|qua|qui|sex|sab|dom|todos os dias|a|,|\s)+"


def _achado(tipo: str, gravidade: str, ids, mensagem: str) -> dict:
    return {"tipo": tipo, "gravidade": gravidade, "ids": [str(i) for i in ids], "mensagem": mensagem}


def auditar(caminho: Path | str = CAMINHO_PADRAO) -> dict:
    caminho = Path(caminho)
    base = BaseAtrativos(caminho)
    df = pd.read_csv(caminho, dtype=str, encoding="utf-8-sig").fillna("")
    df.columns = [c.strip() for c in df.columns]
    linhas = [{k: str(v).strip() for k, v in r.items()} for r in df.to_dict("records")]
    achados: list[dict] = []

    # ---------------------------------------------------------- ids e campos
    ids = [r["id"] for r in linhas]
    for i, n in Counter(ids).items():
        if n > 1:
            achados.append(_achado("id_duplicado", "alta", [i], f"id {i} aparece {n} vezes"))
    numericos = sorted(int(i) for i in ids if i.isdigit())
    lacunas = sorted(set(range(numericos[0], numericos[-1] + 1)) - set(numericos)) if numericos else []
    if lacunas:
        achados.append(_achado("ids_com_lacuna", "info", lacunas,
                               f"ids sem registro (removidos?): {', '.join(map(str, lacunas))}"))
    for r in linhas:
        if "[EXEMPLO]" in r["nome"] or "[EXEMPLO]" in r["descricao"]:
            achados.append(_achado("dado_ficticio", "alta", [r["id"]], f"{r['nome']}: linha de exemplo"))
        vazios = [c for c in ("endereco", "bairro", "tags", "nota_google", "total_avaliacoes") if not r.get(c)]
        if vazios:
            achados.append(_achado("campo_opcional_vazio", "baixa", [r["id"]], f"{r['nome']}: sem {', '.join(vazios)}"))

    # ---------------------------------------------------------- duplicatas
    nomes = [(r["id"], normalizar(re.sub(r"[^\w\s]", " ", r["nome"])).strip()) for r in linhas]
    for a in range(len(nomes)):
        for b in range(a + 1, len(nomes)):
            razao = difflib.SequenceMatcher(None, nomes[a][1], nomes[b][1]).ratio()
            if razao >= 0.85:
                achados.append(_achado("nome_parecido", "media", [nomes[a][0], nomes[b][0]],
                                       f"nomes {razao:.0%} parecidos: {linhas[a]['nome']} x {linhas[b]['nome']}"))
    por_endereco: dict[str, list] = {}
    for r in linhas:
        chave = normalizar(re.sub(r"cep\s*[\d-]+", "", r["endereco"], flags=re.I))
        chave = re.sub(r"[^\w]", "", chave)
        # endereço genérico (só bairro/cidade) não serve para detectar duplicata
        if chave and re.search(r"\d", chave) and "sn" not in chave:
            por_endereco.setdefault(chave, []).append(r)
    for grupo in por_endereco.values():
        if len(grupo) > 1:
            achados.append(_achado("endereco_igual", "media", [r["id"] for r in grupo],
                                   "mesmo endereço: " + " x ".join(r["nome"] for r in grupo)))
    vistos: dict[tuple, list] = {}
    for r in base.todos():
        vistos.setdefault((round(r["latitude"], 4), round(r["longitude"], 4)), []).append(r)
    for (lat, lon), grupo in vistos.items():
        if len(grupo) > 1:
            achados.append(_achado("coordenada_igual", "media", [r["id"] for r in grupo],
                                   f"mesma coordenada ({lat}, {lon}): " + " x ".join(r["nome"] for r in grupo)))

    # ---------------------------------------------------------- horários e dias
    for r in base.todos():
        abre, fecha = para_minutos(r["horario_abertura"]), para_minutos(r["horario_fechamento"])
        rotulo = f"{r['nome']} ({r['horario_abertura']}-{r['horario_fechamento']})"
        if abre == fecha:
            achados.append(_achado("horario_invalido", "alta", [r["id"]], f"{rotulo}: abre e fecha no mesmo horário"))
        elif fecha < abre and fecha > 6 * 60:  # fechar até 06h do dia seguinte é madrugada
            achados.append(_achado("horario_suspeito", "alta", [r["id"]],
                                   f"{rotulo}: fecha antes de abrir sem ser funcionamento de madrugada"))
        janela = (fecha - abre) % (24 * 60) or 24 * 60
        if r["duracao_visita_min"] > janela:
            achados.append(_achado("visita_maior_que_horario", "media", [r["id"]],
                                   f"{rotulo}: visita de {r['duracao_visita_min']} min não cabe no horário"))
        if "24h" in normalizar(r["tags"]) and not (abre == 0 and fecha >= 23 * 60 + 59):
            achados.append(_achado("tag_24h_incoerente", "media", [r["id"]], f"{rotulo}: tag 24h com horário restrito"))
        texto_dias = normalizar(r["dias_funcionamento"])
        if not re.fullmatch(PALAVRAS_DIAS, texto_dias):
            achados.append(_achado("dias_mal_formatados", "alta", [r["id"]],
                                   f"{r['nome']}: dias '{r['dias_funcionamento']}' fora do padrão"))
        elif ler_dias(r["dias_funcionamento"]) == set(range(7)) and "todos" not in texto_dias \
                and texto_dias.replace(" ", "") not in ("segadom", "seg-dom"):
            achados.append(_achado("dias_ambiguos", "media", [r["id"]],
                                   f"{r['nome']}: '{r['dias_funcionamento']}' foi lido como todos os dias"))
        # descrição que cita um intervalo de dias diferente do cadastrado (ex.: "Ativo e aberto (qua a dom)")
        m = re.search(r"\(((?:seg|ter|qua|qui|sex|sab|dom)[^)]*)\)", normalizar(r["descricao"]))
        if m and ler_dias(m.group(1)) != ler_dias(r["dias_funcionamento"]):
            achados.append(_achado("descricao_contradiz_dias", "media", [r["id"]],
                                   f"{r['nome']}: descrição diz '{m.group(1)}' e planilha diz '{r['dias_funcionamento']}'"))
        if normalizar(r["descricao"]).startswith("ativo e aberto"):
            achados.append(_achado("descricao_com_nota_interna", "baixa", [r["id"]],
                                   f"{r['nome']}: descrição começa com nota de auditoria ('Ativo e aberto...')"))

    # ---------------------------------------------------------- coordenadas
    for r in base.todos():
        km = distancia_km(CENTRO[0], CENTRO[1], r["latitude"], r["longitude"])
        if km > RAIO_MUNICIPIO_KM:
            achados.append(_achado("fora_da_regiao", "alta", [r["id"]],
                                   f"{r['nome']}: {km:.0f} km do centro, fora de Rio Verde (GO)"))
        elif km > RAIO_URBANO_KM and r["acesso"] != "carro":
            achados.append(_achado("longe_sem_carro", "media", [r["id"]],
                                   f"{r['nome']}: {km:.0f} km do centro e precisa_carro=nao"))
        casas = min(len(str(v).split(".")[-1]) if "." in str(v) else 0 for v in (r["latitude"], r["longitude"]))
        if casas <= 3:
            achados.append(_achado("coordenada_aproximada", "baixa", [r["id"]],
                                   f"{r['nome']}: coordenada com {casas} casas decimais (~100 m de precisão)"))

    # ---------------------------------------------------------- categorias e cobertura
    categorias_formulario = {c for v in INTERESSES.values() for c in v["categorias"]}
    contagem = Counter(r["categoria"] for r in base.todos())
    for cat, n in sorted(contagem.items()):
        if cat not in categorias_formulario:
            achados.append(_achado("categoria_fora_do_formulario", "media",
                                   [r["id"] for r in base.todos() if r["categoria"] == cat],
                                   f"categoria '{cat}' ({n} lugares) não corresponde a nenhum bloco do formulário"))
    cobertura = {}
    for chave, info in INTERESSES.items():
        if info["categorias"]:
            lugares = [r for r in base.todos() if r["categoria"] in info["categorias"]]
        else:  # 'familia' não tem categoria: conta pelas tags/descrição
            termos = ["familia", "crianca", "parquinho", "brinquedo"]
            lugares = [r for r in base.todos() if any(t in normalizar(r["tags"] + " " + r["descricao"]) for t in termos)]
        por_dia = {}
        for d in range(7):
            abertos = [r for r in lugares if d in base.obter(r["id"])["dias"]]
            por_periodo = {}
            for p, faixa in PERIODOS.items():
                ini, fim = para_minutos(faixa["inicio"]), para_minutos(faixa["fim"])
                por_periodo[p] = sum(1 for r in abertos if _abre_na_faixa(base.obter(r["id"]), ini, fim))
            por_dia[DIAS[d]] = por_periodo
        cobertura[chave] = {"total": len(lugares), "por_dia_periodo": por_dia}
        if len(lugares) < 3:
            achados.append(_achado("cobertura_baixa", "media", [r["id"] for r in lugares],
                                   f"interesse '{info['nome']}' tem só {len(lugares)} lugar(es)"))
        buracos = [f"{NOMES_DIAS[d].lower()}" for d in range(7) if sum(por_dia[DIAS[d]].values()) == 0]
        if lugares and buracos:
            achados.append(_achado("cobertura_sem_dia", "media", [],
                                   f"interesse '{info['nome']}' sem nenhum lugar aberto em: {', '.join(buracos)}"))

    # ---------------------------------------------------------- refeições e tags
    for linha in linhas:
        valor = normalizar(linha["serve_refeicao"]) or "nao"
        if valor not in VALORES_REFEICAO:
            achados.append(_achado("serve_refeicao_invalido", "alta", [linha["id"]],
                                   f"{linha['nome']}: serve_refeicao='{linha['serve_refeicao']}'"))
    for r in base.todos():
        ref = r["serve_refeicao"]
        abre, fecha = para_minutos(r["horario_abertura"]), para_minutos(r["horario_fechamento"])
        fecha = fecha + 24 * 60 if fecha <= abre else fecha
        if "almoco" in ref and (abre > 13 * 60 or fecha < 12 * 60):
            achados.append(_achado("almoco_fora_do_horario", "media", [r["id"]],
                                   f"{r['nome']}: serve_refeicao={ref} mas funciona {r['horario_abertura']}-{r['horario_fechamento']}"))
        if "jantar" in ref and fecha < 19 * 60 + 30:
            achados.append(_achado("jantar_fora_do_horario", "media", [r["id"]],
                                   f"{r['nome']}: serve_refeicao={ref} mas fecha às {r['horario_fechamento']}"))
        if r["categoria"] in ("gastronomia", "jantar") and not ref:
            achados.append(_achado("restaurante_sem_refeicao", "baixa", [r["id"]],
                                   f"{r['nome']}: categoria {r['categoria']} com serve_refeicao=nao"))
        tags = normalizar(r["tags"])
        if not ref and re.search(r"\b(almoco|jantar|jantinha|self.service|marmita)\b", tags):
            achados.append(_achado("tag_refeicao_sem_campo", "media", [r["id"]],
                                   f"{r['nome']}: tags citam refeição mas serve_refeicao=nao"))
        if r["categoria"] == "vida_noturna" and "maiores_18" not in tags:
            achados.append(_achado("vida_noturna_sem_maiores_18", "baixa", [r["id"]], f"{r['nome']}: sem tag maiores_18"))
    if any("," in r["tags"] for r in base.todos()) is False:
        achados.append(_achado("tags_sem_virgula", "info", [],
                               "tags separadas por espaço (README pede vírgula): 'ar livre' e 'pôr do sol' viram palavras soltas"))

    resumo = Counter(a["gravidade"] for a in achados)
    return {
        "arquivo": str(caminho.name),
        "total_linhas": len(linhas),
        "total_atrativos": len(base.todos()),
        "incompletos": base.incompletos,
        "categorias": dict(sorted(contagem.items(), key=lambda x: -x[1])),
        "cobertura_interesses": cobertura,
        "achados": achados,
        "resumo_por_gravidade": {g: resumo.get(g, 0) for g in ("alta", "media", "baixa", "info")},
        "resumo_por_tipo": dict(Counter(a["tipo"] for a in achados).most_common()),
    }


def _abre_na_faixa(r: dict, ini: int, fim: int) -> bool:
    """Algum trecho do horário de funcionamento cai dentro da faixa do período?"""
    abre, fecha = para_minutos(r["horario_abertura"]), para_minutos(r["horario_fechamento"])
    if fecha <= abre:
        fecha += 24 * 60
    return abre < fim and fecha > ini


def em_texto(aud: dict, gravidades=("alta", "media", "baixa", "info")) -> str:
    linhas = [f"Arquivo: {aud['arquivo']} | linhas: {aud['total_linhas']} | atrativos válidos: {aud['total_atrativos']} "
              f"| incompletos: {len(aud['incompletos'])} {aud['incompletos'] or ''}",
              f"Categorias: {aud['categorias']}",
              f"Achados por gravidade: {aud['resumo_por_gravidade']}", ""]
    for g in gravidades:
        for a in [x for x in aud["achados"] if x["gravidade"] == g]:
            linhas.append(f"[{g.upper():5}] {a['tipo']}: {a['mensagem']}")
    return "\n".join(linhas)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true", help="imprime os achados em JSON")
    parser.add_argument("--csv", default=str(CAMINHO_PADRAO), help="planilha a auditar")
    args = parser.parse_args()
    resultado = auditar(args.csv)
    print(json.dumps(resultado, ensure_ascii=False, indent=2) if args.json else em_texto(resultado))
