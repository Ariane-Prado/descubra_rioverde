"""Audita e corrige coordenadas (latitude/longitude) e endereços de dados/atrativos.csv via Google Maps.

Consulta a API Gemini com Google Maps Grounding em lotes para todos os locais da base,
calcula o desvio (em metros/km) entre a coordenada atual da planilha e a coordenada real
no Google Maps, gera um relatório em `dados/auditoria_coordenadas.csv` ordenado pelos
maiores erros e, opcionalmente (`--aplicar`), corrige automaticamente `dados/atrativos.csv`.

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/auditar_coordenadas.py             # gera relatório sem alterar a base
    .venv/bin/python scripts/auditar_coordenadas.py --aplicar   # aplica correções com desvio >= 150 m
No Windows:
    .venv\\Scripts\\python scripts\\auditar_coordenadas.py --aplicar
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
load_dotenv(BACKEND / ".env")

from app.base_conhecimento import CAMINHO_PADRAO  # noqa: E402
from coletar_gastronomia import CENTRO, _extrair_json_lista  # noqa: E402


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def consultar_lote(client, modelo: str, lote: list[dict]) -> dict[str, dict]:
    from google.genai import types

    lista = "\n".join(
        f"- ID {r['id']}: {r['nome']} | bairro atual: {r['bairro']} | end atual: {r['endereco']}"
        for r in lote
    )
    prompt = (
        "Pesquise no Google Maps as coordenadas geográficas EXATAS (latitude e longitude com 5 ou 6 casas decimais) "
        "e o endereço oficial em **Rio Verde, Goiás (GO)** para cada um dos locais abaixo.\n"
        "Se não tiver certeza da coordenada exata de algum local, devolva latitude e longitude como null.\n\n"
        f"Locais:\n{lista}\n\n"
        "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por local:\n"
        '[{"id": "16", "latitude": -17.772345, "longitude": -50.951234, "endereco_maps": "endereço oficial no Google Maps", "bairro_maps": "bairro"}]'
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


def main():
    from google import genai

    parser = argparse.ArgumentParser(description="Audita e corrige coordenadas de atrativos.csv via Google Maps.")
    parser.add_argument("--base", default=str(CAMINHO_PADRAO), help="Caminho para dados/atrativos.csv")
    parser.add_argument("--saida", default=str(BACKEND / "dados" / "auditoria_coordenadas.csv"), help="Relatório CSV")
    parser.add_argument("--lote", type=int, default=10, help="Locais por chamada (padrão: 10)")
    parser.add_argument("--limiar-m", type=int, default=150, help="Desvio mínimo em metros para corrigir (padrão: 150)")
    parser.add_argument("--aplicar", action="store_true", help="Aplica as correções diretamente em dados/atrativos.csv")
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
    print(f"Auditando coordenadas de {len(registros)} locais em {total_lotes} lotes (via {modelo} + Google Maps)...\n", flush=True)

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
    corrigidos = 0
    for i, r in enumerate(registros):
        info = achados.get(r["id"], {})
        lat_old = float(r["latitude"]) if r["latitude"] else None
        lon_old = float(r["longitude"]) if r["longitude"] else None
        lat_new, lon_new = None, None
        try:
            if info.get("latitude") is not None and info.get("longitude") is not None:
                lv, lov = float(info["latitude"]), float(info["longitude"])
                # Valida que cai dentro do município de Rio Verde (GO)
                if -18.5 < lv < -17.2 and -51.8 < lov < -50.2:
                    lat_new, lon_new = lv, lov
        except (TypeError, ValueError):
            pass

        desvio_m = None
        if lat_old is not None and lon_old is not None and lat_new is not None and lon_new is not None:
            desvio_m = round(haversine_m(lat_old, lon_old, lat_new, lon_new))

        precisa_fix = desvio_m is not None and desvio_m >= args.limiar_m
        # Também melhora precisão se tinha <= 3 casas decimais e Maps deu 4+ casas
        casas_old = min(len(r["latitude"].split(".")[1]) if "." in r["latitude"] else 0,
                        len(r["longitude"].split(".")[1]) if "." in r["longitude"] else 0)
        melhoria_precisao = (desvio_m is not None and casas_old <= 3 and desvio_m < args.limiar_m)

        relatorio.append({
            "id": r["id"],
            "nome": r["nome"],
            "categoria": r["categoria"],
            "desvio_m": desvio_m if desvio_m is not None else -1,
            "lat_antiga": r["latitude"],
            "lon_antiga": r["longitude"],
            "lat_maps": f"{lat_new:.6f}" if lat_new is not None else "",
            "lon_maps": f"{lon_new:.6f}" if lon_new is not None else "",
            "endereco_antigo": r["endereco"],
            "endereco_maps": str(info.get("endereco_maps") or "").strip(),
            "status": "ERRADA (>500m)" if (desvio_m or 0) >= 500 else ("DESVIADA" if precisa_fix else ("PRECISAO" if melhoria_precisao else "OK")),
        })

        if args.aplicar and (precisa_fix or melhoria_precisao) and lat_new is not None and lon_new is not None:
            df.at[i, "latitude"] = f"{lat_new:.6f}"
            df.at[i, "longitude"] = f"{lon_new:.6f}"
            corrigidos += 1

    relatorio.sort(key=lambda x: x["desvio_m"], reverse=True)
    saida = Path(args.saida)
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(relatorio[0].keys()))
        w.writeheader()
        w.writerows(relatorio)

    graves = [x for x in relatorio if x["desvio_m"] >= 500]
    medios = [x for x in relatorio if args.limiar_m <= x["desvio_m"] < 500]
    print(f"\n=== RESUMO DA AUDITORIA DE COORDENADAS ({len(relatorio)} locais) ===")
    print(f"  Desvio >= 500 m (ERRO GRAVE): {len(graves)}")
    print(f"  Desvio {args.limiar_m}–499 m: {len(medios)}")
    print(f"  Relatório salvo em: {saida}")

    if graves:
        print("\nTop 20 maiores desvios encontrados:")
        for x in graves[:20]:
            print(f"  ID {x['id']:>3s} | {x['desvio_m']/1000:5.2f} km | {x['nome']} | ({x['lat_antiga']},{x['lon_antiga']}) -> ({x['lat_maps']},{x['lon_maps']})")

    if args.aplicar:
        df.to_csv(caminho_base, index=False, encoding="utf-8-sig")
        print(f"\nAplicadas {corrigidos} correções de coordenadas em {caminho_base}!")


if __name__ == "__main__":
    main()
