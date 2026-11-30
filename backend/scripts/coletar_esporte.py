"""Coleta automática de locais de ESPORTE em Rio Verde (GO) via Google Maps Grounding (Gemini).

Busca arenas de beach tennis/futevôlei, quadras e campos society para alugar, estádio municipal,
ginásios e clubes esportivos ativos em Rio Verde (GO), filtra locais abertos ao público/aluguel
e salva em `dados/coleta_esporte.csv` (com descartados em `dados/coleta_esporte_descartados.csv`).

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/coletar_esporte.py
No Windows:
    .venv\\Scripts\\python scripts\\coletar_esporte.py
"""
from __future__ import annotations

import argparse
import csv
import difflib
import os
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
load_dotenv(BACKEND / ".env")

from app.base_conhecimento import CAMINHO_PADRAO, distancia_km, normalizar  # noqa: E402
from coletar_gastronomia import (  # noqa: E402
    CENTRO,
    COLUNAS,
    _carregar_existentes,
    _extrair_json_lista,
    _formatar_hora,
    _geocodificar_nominatim,
    _ja_existe,
    _validar_no_grounding,
)

SUBTIPOS_ESPORTE = {
    "arenas_areia": {
        "consulta": "arena de beach tennis, futevôlei ou vôlei de areia com quadras para alugar",
        "tags_base": ["esporte", "arena", "beach tennis", "futevôlei", "aluguel de quadra"],
        "duracao": "90",
    },
    "quadras_society": {
        "consulta": "quadra de futebol society, campo society ou complexo de quadras esportivas para alugar",
        "tags_base": ["esporte", "futebol", "society", "quadra", "aluguel de quadra"],
        "duracao": "90",
    },
    "estadio_ginasios": {
        "consulta": "estádio de futebol (como Estádio Mozart Veloso do Carmo), ginásio municipal ou complexo esportivo público",
        "tags_base": ["esporte", "estádio", "ginásio", "jogos", "futebol"],
        "duracao": "120",
    },
    "clubes_esportivos": {
        "consulta": "clube esportivo, quadra de tênis, padel ou centro esportivo aberto a visitantes ou aluguel",
        "tags_base": ["esporte", "clube", "quadra", "tênis", "lazer"],
        "duracao": "120",
    },
}


def buscar_google_maps(client, modelo: str, chave: str, limite: int) -> tuple[list[dict], list[str]]:
    from google.genai import types

    info = SUBTIPOS_ESPORTE[chave]
    prompt = (
        f"Pesquise no Google Maps até {limite} locais reais e ATIVOS de {info['consulta']} em **Rio Verde, Goiás (GO)**.\n"
        f"Inclua apenas locais abertos ao público, para jogos/eventos ou com aluguel de quadra/campo "
        f"(evite condomínios fechados, escolas particulares fechadas ao público ou locais de outras cidades).\n"
        f"Se não houver nenhum lugar real e ativo, responda [].\n\n"
        f"Responda SOMENTE com um array JSON válido (sem markdown), onde cada objeto tem:\n"
        f'{{"nome": "...", "descricao": "1 frase objetiva em português sobre o espaço esportivo", '
        f'"endereco": "Rua/Av, nº - Bairro, Rio Verde - GO", "bairro": "...", '
        f'"latitude": -17.79, "longitude": -50.92, '
        f'"dias_funcionamento": "ex: seg a dom ou todos os dias", '
        f'"horario_abertura": "HH:MM", "horario_fechamento": "HH:MM", '
        f'"nota_google": 4.7, "total_avaliacoes": 120, "instagram": ""}}'
    )
    resp = client.models.generate_content(
        model=modelo,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.1,
            tools=[types.Tool(google_maps=types.GoogleMaps())],
            tool_config=types.ToolConfig(
                retrieval_config=types.RetrievalConfig(
                    lat_lng=types.LatLng(latitude=CENTRO[0], longitude=CENTRO[1])
                )
            ),
        ),
    )
    gm = resp.candidates[0].grounding_metadata if resp.candidates else None
    chunks = getattr(gm, "grounding_chunks", None) or []
    titulos_maps = [getattr(c.maps, "title", "") for c in chunks if getattr(c, "maps", None)]
    return _extrair_json_lista(resp.text or ""), titulos_maps


def filtrar_abertos_publico(registros: list[dict], client, modelo: str,
                            proximo_id: int) -> tuple[list[dict], list[dict]]:
    from google.genai import types

    print(f"\nVerificando acesso ao público/aluguel no Google Maps para {len(registros)} locais...\n")
    classificacao: dict[str, tuple[str, str]] = {}
    for i in range(0, len(registros), 8):
        lote = registros[i:i + 8]
        lista_txt = "\n".join(f"- {r['nome']} ({r['endereco'] or r['bairro']})" for r in lote)
        prompt = (
            "Verifique no Google Maps cada espaço esportivo abaixo em **Rio Verde, Goiás (GO)** e classifique "
            "se ele está **ATIVO e aberto ao público / permite aluguel de quadra / recebe jogos ou visitantes**.\n\n"
            f"Locais:\n{lista_txt}\n\n"
            "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por local:\n"
            '[{"nome": "nome exato", "tipo": "aprovado | privado_ou_fechado", '
            '"motivo": "motivo curto baseado no Google Maps"}]'
        )
        try:
            resp = client.models.generate_content(
                model=modelo,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    tools=[types.Tool(google_maps=types.GoogleMaps())],
                    tool_config=types.ToolConfig(
                        retrieval_config=types.RetrievalConfig(
                            lat_lng=types.LatLng(latitude=CENTRO[0], longitude=CENTRO[1])
                        )
                    ),
                ),
            )
            for item in _extrair_json_lista(resp.text or ""):
                nm = normalizar(str(item.get("nome") or "")).strip()
                tipo = str(item.get("tipo") or "").strip().lower()
                motivo = str(item.get("motivo") or "").strip()
                if nm:
                    classificacao[nm] = (tipo, motivo)
        except Exception as e:
            print(f"  [AVISO] Erro no lote {i // 8 + 1}: {e}")

    aprovados, descartados = [], []
    for r in registros:
        nm = normalizar(r["nome"]).strip()
        tipo, motivo = classificacao.get(nm, ("", ""))
        if not tipo:
            for k, v in classificacao.items():
                if k in nm or nm in k or difflib.SequenceMatcher(None, nm, k).ratio() >= 0.75:
                    tipo, motivo = v
                    break
        if tipo == "aprovado":
            r["id"] = str(proximo_id)
            proximo_id += 1
            r["fonte"] = "Google Maps (esporte confirmado)"
            aprovados.append(r)
            print(f"  [APROVADO] {r['nome']} — {motivo}")
        else:
            r_desc = dict(r)
            r_desc["tipo_verificado"] = tipo or "nao_confirmado"
            r_desc["motivo_descarte"] = motivo or "sem confirmação de acesso ao público/aluguel"
            descartados.append(r_desc)
            print(f"  [DESCARTADO: {r_desc['tipo_verificado']}] {r['nome']} — {r_desc['motivo_descarte']}")
    return aprovados, descartados


def main():
    from google import genai

    parser = argparse.ArgumentParser(description="Coleta locais de esporte em Rio Verde (GO) via Google Maps.")
    parser.add_argument("--limite", type=int, default=6, help="Máximo por subtipo (padrão: 6)")
    parser.add_argument("--base", default=str(CAMINHO_PADRAO), help="Caminho para dados/atrativos.csv")
    parser.add_argument("--saida", default=str(BACKEND / "dados" / "coleta_esporte.csv"), help="CSV de saída")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não encontrado em backend/.env.")
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").replace("gemini/", "").strip()
    client = genai.Client(api_key=api_key)

    caminho_base = Path(args.base)
    saida = Path(args.saida)
    descartados_path = saida.parent / "coleta_esporte_descartados.csv"

    proximo_id, nomes_ex, coords_ex = _carregar_existentes(caminho_base)
    print(f"Base atual: {len(nomes_ex)} atrativos | próximo ID sugerido: {proximo_id}")
    print(f"Consultando espaços esportivos no Google Maps (via {modelo}) em Rio Verde - GO...\n")

    hoje = date.today().isoformat()
    coletados: list[dict] = []
    nomes_vistos = list(nomes_ex)
    coords_vistos = set(coords_ex)

    for chave, info in SUBTIPOS_ESPORTE.items():
        print(f"-> Buscando {chave}...")
        try:
            itens, titulos_maps = buscar_google_maps(client, modelo, chave, args.limite)
        except Exception as e:
            print(f"   [ERRO] {chave}: {e}")
            continue

        for item in itens:
            nome = str(item.get("nome") or "").strip()
            if not nome or not _validar_no_grounding(nome, titulos_maps):
                continue

            lat, lon = None, None
            try:
                if item.get("latitude") not in (None, "") and item.get("longitude") not in (None, ""):
                    lat_v, lon_v = float(item["latitude"]), float(item["longitude"])
                    if -18.5 < lat_v < -17.0 and -51.8 < lon_v < -50.2:
                        lat, lon = lat_v, lon_v
            except (TypeError, ValueError):
                pass

            endereco = str(item.get("endereco") or "").strip()
            bairro = str(item.get("bairro") or "").strip()
            if lat is None or lon is None:
                lat, lon = _geocodificar_nominatim(endereco, bairro)

            if _ja_existe(nome, lat, lon, nomes_vistos, coords_vistos):
                print(f"   [já existe] {nome}")
                continue

            abre = _formatar_hora(item.get("horario_abertura", ""), "07:00")
            fecha = _formatar_hora(item.get("horario_fechamento", ""), "22:00")
            dias = str(item.get("dias_funcionamento") or "todos os dias").strip().lower()
            dist = distancia_km(CENTRO[0], CENTRO[1], lat, lon) if (lat is not None and lon is not None) else 0.0
            precisa_carro = "sim" if dist > 8.0 else "nao"

            nota = item.get("nota_google")
            nota_str = f"{float(nota):.1f}" if nota not in (None, "") else ""
            tot = item.get("total_avaliacoes")
            tot_str = str(int(float(tot))) if tot not in (None, "") else ""

            coletados.append({
                "id": "0",
                "nome": nome,
                "categoria": "esporte",
                "descricao": str(item.get("descricao") or "Espaço esportivo em Rio Verde.").strip(),
                "endereco": endereco,
                "bairro": bairro,
                "latitude": f"{lat:.6f}" if lat is not None else "",
                "longitude": f"{lon:.6f}" if lon is not None else "",
                "dias_funcionamento": dias,
                "horario_abertura": abre,
                "horario_fechamento": fecha,
                "duracao_visita_min": info["duracao"],
                "tags": ", ".join(info["tags_base"]),
                "precisa_carro": precisa_carro,
                "serve_refeicao": "nao",
                "nota_google": nota_str,
                "total_avaliacoes": tot_str,
                "instagram": str(item.get("instagram") or "").strip(),
                "fonte": "Google Maps (coleta automática)",
                "verificado_em": hoje,
            })
            print(f"   + {nome} | nota={nota_str or '-'} ({tot_str or '-'} aval.) | {dias} {abre}-{fecha}")
            nomes_vistos.append(normalizar(re.sub(r"[^\w\s]", " ", nome)).strip())
            if lat is not None and lon is not None:
                coords_vistos.add((round(lat, 4), round(lon, 4)))

    aprovados, descartados = filtrar_abertos_publico(coletados, client, modelo, proximo_id)

    saida.parent.mkdir(parents=True, exist_ok=True)
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(aprovados)

    with open(descartados_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS + ["tipo_verificado", "motivo_descarte"])
        w.writeheader()
        w.writerows(descartados)

    print(f"\nResumo final (esporte):")
    print(f"  - Aprovados (abertos/aluguel): {len(aprovados)} -> {saida}")
    print(f"  - Descartados: {len(descartados)} -> {descartados_path}")


if __name__ == "__main__":
    main()
