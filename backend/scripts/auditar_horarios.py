"""Audita dias e horários de funcionamento (e status ativo/fechado) de todos os locais em dados/atrativos.csv via Google Maps.

Consulta a API Gemini com Google Maps Grounding em lotes, compara com os valores atuais
de `dias_funcionamento`, `horario_abertura` e `horario_fechamento`, salva o relatório
completo em `dados/auditoria_horarios.csv` e, opcionalmente (`--aplicar`), atualiza a planilha.

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/auditar_horarios.py            # gera relatório sem alterar atrativos.csv
    .venv/bin/python scripts/auditar_horarios.py --aplicar  # aplica horários divergentes em atrativos.csv
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import re
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
load_dotenv(BACKEND / ".env")

from app.base_conhecimento import CAMINHO_PADRAO, ler_dias, normalizar, para_minutos  # noqa: E402
from coletar_gastronomia import CENTRO, _extrair_json_lista, _formatar_hora  # noqa: E402


def norm_dias(s: str) -> str:
    s = normalizar(str(s or "")).strip()
    s = re.sub(r"\s+e\s+", ",", s)
    if s in ("seg a dom", "dom a sab", "todos", "diariamente"):
        return "todos os dias"
    return s


def consultar_lote(client, modelo: str, lote: list[dict]) -> dict[str, dict]:
    from google.genai import types

    lista = "\n".join(
        f"- ID {r['id']}: {r['nome']} ({r['categoria']}, {r['bairro'] or r['endereco']}) | atual: {r['dias_funcionamento']} {r['horario_abertura']}-{r['horario_fechamento']}"
        for r in lote
    )
    prompt = (
        "Verifique no Google Maps o status atual e o horário de funcionamento oficial em **Rio Verde, Goiás (GO)** "
        "de cada um dos locais abaixo.\n"
        "Regras:\n"
        "- Use dias curtos sem acento: `todos os dias`, `seg a sab`, `ter a dom`, `qui a dom`, `seg,qua a dom`, etc.\n"
        "- Use horário no formato 24h `HH:MM`. Para locais 24 horas (parques/praças), use `00:00` e `23:59`.\n"
        "- Se o local tiver dois turnos (ex.: almoço 11:00-14:00 e jantar 18:00-23:00), informe abertura do 1º turno e fechamento do último, e anote os turnos em `obs`.\n"
        "- Se o local estiver FECHADO PERMANENTEMENTE no Google Maps, marque `status` como `fechado_permanentemente`.\n\n"
        f"Locais:\n{lista}\n\n"
        "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por local:\n"
        '[{"id": "16", "status": "ativo | fechado_permanentemente | sem_horario", "dias_maps": "todos os dias", '
        '"abre_maps": "08:00", "fecha_maps": "22:00", "obs": "resumo curto"}]'
    )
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
    mapa = {}
    for it in _extrair_json_lista(resp.text or ""):
        i = str(it.get("id") or "").strip()
        if i:
            mapa[i] = it
    return mapa


def _diferenca_min(h1: str, h2: str) -> int:
    try:
        m1, m2 = para_minutos(h1), para_minutos(h2)
        d = abs(m1 - m2)
        return min(d, 1440 - d)
    except Exception:
        return 999


def main():
    from google import genai

    parser = argparse.ArgumentParser(description="Audita horários de atrativos.csv via Google Maps.")
    parser.add_argument("--base", default=str(CAMINHO_PADRAO), help="Caminho para dados/atrativos.csv")
    parser.add_argument("--saida", default=str(BACKEND / "dados" / "auditoria_horarios.csv"), help="Relatório CSV")
    parser.add_argument("--lote", type=int, default=10, help="Locais por chamada (padrão: 10)")
    parser.add_argument("--aplicar", action="store_true", help="Aplica horários divergentes em dados/atrativos.csv")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não encontrado em backend/.env.")
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").replace("gemini/", "").strip()
    client = genai.Client(api_key=api_key)

    caminho_base = Path(args.base)
    df = pd.read_csv(caminho_base, dtype=str, encoding="utf-8-sig").fillna("")
    registros = df.to_dict("records")
    total_lotes = math.ceil(len(registros) / args.lote)
    print(f"Auditando horários de {len(registros)} locais em {total_lotes} lotes (via {modelo} + Google Maps)...\n", flush=True)

    achados: dict[str, dict] = {}
    for idx in range(0, len(registros), args.lote):
        lote = registros[idx:idx + args.lote]
        num = idx // args.lote + 1
        try:
            res = consultar_lote(client, modelo, lote)
            achados.update(res)
            print(f"  Lote {num:02d}/{total_lotes}: {len(res)}/{len(lote)} verificados", flush=True)
        except Exception as e:
            print(f"  [AVISO] Lote {num:02d}/{total_lotes} falhou: {e}", flush=True)

    relatorio = []
    fechados, divergentes = [], []
    aplicados = 0
    for i, r in enumerate(registros):
        info = achados.get(r["id"], {})
        status_maps = str(info.get("status") or "sem_horario").strip().lower()
        dias_m = norm_dias(info.get("dias_maps", ""))
        abre_m = _formatar_hora(info.get("abre_maps", ""), "") if info.get("abre_maps") else ""
        fecha_m = _formatar_hora(info.get("fecha_maps", ""), "") if info.get("fecha_maps") else ""
        obs = str(info.get("obs") or "").strip()

        dias_dif = bool(dias_m) and ler_dias(r["dias_funcionamento"]) != ler_dias(dias_m)
        abre_dif = bool(abre_m) and _diferenca_min(r["horario_abertura"], abre_m) >= 30
        fecha_dif = bool(fecha_m) and _diferenca_min(r["horario_fechamento"], fecha_m) >= 30

        if status_maps == "fechado_permanentemente":
            situacao = "FECHADO"
        elif status_maps == "ativo" and (dias_dif or abre_dif or fecha_dif):
            situacao = "DIVERGENTE"
        elif status_maps == "ativo":
            situacao = "OK"
        else:
            situacao = "SEM_HORARIO"

        item = {
            "id": r["id"],
            "nome": r["nome"],
            "categoria": r["categoria"],
            "situacao": situacao,
            "dias_atual": r["dias_funcionamento"],
            "horario_atual": f"{r['horario_abertura']}-{r['horario_fechamento']}",
            "dias_maps": dias_m,
            "horario_maps": f"{abre_m}-{fecha_m}" if (abre_m and fecha_m) else "",
            "obs": obs,
        }
        relatorio.append(item)
        if situacao == "FECHADO":
            fechados.append(item)
        elif situacao == "DIVERGENTE":
            divergentes.append(item)
            if args.aplicar and dias_m and abre_m and fecha_m:
                df.at[i, "dias_funcionamento"] = dias_m
                df.at[i, "horario_abertura"] = abre_m
                df.at[i, "horario_fechamento"] = fecha_m
                aplicados += 1

    ordem_sit = {"FECHADO": 0, "DIVERGENTE": 1, "SEM_HORARIO": 2, "OK": 3}
    relatorio.sort(key=lambda x: (ordem_sit.get(x["situacao"], 9), int(x["id"]) if x["id"].isdigit() else 999))

    saida = Path(args.saida)
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(relatorio[0].keys()))
        w.writeheader()
        w.writerows(relatorio)

    print(f"\n=== RESUMO DA AUDITORIA DE HORÁRIOS ({len(relatorio)} locais) ===")
    print(f"  FECHADOS permanentemente: {len(fechados)}")
    print(f"  DIVERGENTES (>=30min ou dias): {len(divergentes)}")
    print(f"  OK: {sum(1 for x in relatorio if x['situacao'] == 'OK')}")
    print(f"  SEM_HORARIO no Maps: {sum(1 for x in relatorio if x['situacao'] == 'SEM_HORARIO')}")
    print(f"  Relatório salvo em: {saida}")

    if fechados:
        print("\n[FECHADOS PERMANENTEMENTE]")
        for x in fechados:
            print(f"  ID {x['id']:>3s} | {x['nome']} ({x['categoria']}) — {x['obs']}")
    if divergentes:
        print(f"\n[DIVERGENTES ({len(divergentes)})]")
        for x in divergentes:
            print(f"  ID {x['id']:>3s} | {x['nome']} | atual: {x['dias_atual']} {x['horario_atual']} -> maps: {x['dias_maps']} {x['horario_maps']} | {x['obs']}")

    if args.aplicar:
        df.to_csv(caminho_base, index=False, encoding="utf-8-sig")
        print(f"\nAplicadas {aplicados} atualizações de horário em {caminho_base}!")


if __name__ == "__main__":
    main()
