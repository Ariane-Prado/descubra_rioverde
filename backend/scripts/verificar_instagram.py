"""Verifica o perfil/bio do Instagram de estabelecimentos via Google Search Grounding (Gemini).

Usa busca indexada no Google (sem raspagem direta nem login no Instagram) para:
  1. Encontrar o @instagram oficial de cada estabelecimento em Rio Verde (GO).
  2. Ler a bio/descrição indexada e identificar se o local afirma ser **só delivery / retirada**
     ou se confirma **atendimento presencial (salão/mesas)**.
  3. Atualizar a coluna `instagram` no CSV e mover os que são só delivery para
     `dados/coleta_delivery_descartados.csv` (com a evidência da bio).

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/verificar_instagram.py
    .venv/bin/python scripts/verificar_instagram.py --csv dados/coleta_gastronomia.csv
    .venv/bin/python scripts/verificar_instagram.py --csv dados/atrativos.csv --somente-relatorio
No Windows:
    .venv\\Scripts\\python scripts\\verificar_instagram.py
"""
from __future__ import annotations

import argparse
import csv
import difflib
import os
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))
load_dotenv(BACKEND / ".env")

from app.base_conhecimento import normalizar  # noqa: E402
from coletar_gastronomia import COLUNAS, _extrair_json_lista  # noqa: E402


def verificar_lote(client, modelo: str, lote: list[dict], modo: str = "gastronomia") -> list[dict]:
    from google.genai import types

    lista = "\n".join(
        f"- {r['nome']} | bairro: {r.get('bairro') or 'Rio Verde'} | insta atual: {r.get('instagram') or '(vazio)'}"
        for r in lote
    )
    if modo == "esporte":
        prompt = (
            "Pesquise no Google e no Instagram (`site:instagram.com`) cada espaço esportivo abaixo em "
            "**Rio Verde, Goiás (GO)** e verifique se um visitante/morador pode **alugar quadra/campo "
            "(locação avulsa / agendamento / day-use) ou frequentar livremente / assistir jogos**.\n"
            "Atenção: descarte se for APENAS escolinha infantil, exclusivo para sócios sem day-use, "
            "condomínio fechado ou fechado permanentemente.\n\n"
            f"Locais:\n{lista}\n\n"
            "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por local:\n"
            '[{"nome": "nome exato da lista", "instagram": "@perfil_encontrado_ou_vazio", '
            '"status_insta": "presencial | restrito_sem_aluguel | fechado | nao_encontrado", '
            '"evidencia_bio": "resumo curto (ex.: Aluguel de quadras de beach tennis/society pelo WhatsApp / Estádio público para jogos / Apenas escolinha ou sócios)"}]'
        )
    else:
        prompt = (
            "Pesquise no Google o perfil oficial no **Instagram** (`site:instagram.com`) de cada estabelecimento "
            "abaixo em **Rio Verde, Goiás (GO)** e analise o texto da **bio** e informações recentes.\n"
            "Atenção especial: muitos lugares dizem na bio do Instagram 'só delivery', 'apenas delivery', "
            "'exclusivamente delivery', 'delivery e retirada' ou 'não atendemos no local'.\n\n"
            f"Estabelecimentos:\n{lista}\n\n"
            "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por estabelecimento:\n"
            '[{"nome": "nome exato da lista", "instagram": "@perfil_encontrado_ou_vazio", '
            '"status_insta": "presencial | so_delivery | fechado | nao_encontrado", '
            '"evidencia_bio": "trecho curto da bio/info encontrada (ex.: Bio diz Apenas delivery e retirada / Bio informa salão aberto ter a dom)"}]'
        )
    resp = client.models.generate_content(
        model=modelo,
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.0,
            tools=[types.Tool(google_search=types.GoogleSearch())],
        ),
    )
    return _extrair_json_lista(resp.text or "")


def main():
    from google import genai

    parser = argparse.ArgumentParser(description="Verifica bios do Instagram via Google Search Grounding.")
    parser.add_argument("--csv", default=str(BACKEND / "dados" / "coleta_gastronomia.csv"), help="CSV a verificar")
    parser.add_argument("--descartados", default=str(BACKEND / "dados" / "coleta_delivery_descartados.csv"),
                        help="CSV onde salvar locais descartados")
    parser.add_argument("--modo", choices=["gastronomia", "esporte"], default="gastronomia",
                        help="Tipo de verificação: gastronomia (presencial vs delivery) ou esporte (aluguel/acesso público)")
    parser.add_argument("--lote", type=int, default=6, help="Quantidade por consulta (padrão: 6)")
    parser.add_argument("--somente-sem-insta", action="store_true",
                        help="Consulta apenas linhas que ainda estão com a coluna instagram vazia")
    parser.add_argument("--somente-relatorio", action="store_true",
                        help="Não altera o CSV original, apenas imprime o relatório")
    args = parser.parse_args()

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não encontrado em backend/.env.")
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").replace("gemini/", "").strip()
    client = genai.Client(api_key=api_key)

    caminho_csv = Path(args.csv)
    df = pd.read_csv(caminho_csv, dtype=str, encoding="utf-8-sig").fillna("")
    registros = df.to_dict("records")
    alvo = [r for r in registros if not r.get("instagram", "").strip()] if args.somente_sem_insta else registros
    print(f"Verificando [{args.modo}] (via Google Search / {modelo}) para {len(alvo)} locais em {caminho_csv.name}...\n")

    achados: dict[str, dict] = {}
    for i in range(0, len(alvo), args.lote):
        lote = alvo[i:i + args.lote]
        try:
            itens = verificar_lote(client, modelo, lote, args.modo)
            for it in itens:
                nm = normalizar(str(it.get("nome") or "")).strip()
                if nm:
                    achados[nm] = it
        except Exception as e:
            print(f"  [AVISO] Erro no lote {i // args.lote + 1}: {e}")

    mantidos, removidos = [], []
    for r in registros:
        nm = normalizar(r["nome"]).strip()
        info = achados.get(nm)
        if not info:
            for k, v in achados.items():
                if k in nm or nm in k or difflib.SequenceMatcher(None, nm, k).ratio() >= 0.75:
                    info = v
                    break
        if args.somente_sem_insta and r.get("instagram", "").strip() and not info:
            mantidos.append(r)
            continue
        info = info or {}
        insta = str(info.get("instagram") or "").strip()
        if insta and not insta.startswith("@") and "instagram.com/" in insta:
            insta = "@" + insta.rstrip("/").split("/")[-1]
        if insta and not insta.startswith("@"):
            insta = "@" + insta
        if insta and not r.get("instagram"):
            r["instagram"] = insta

        status = str(info.get("status_insta") or "nao_encontrado").strip().lower()
        evidencia = str(info.get("evidencia_bio") or "").strip()

        if status in ("so_delivery", "restrito_sem_aluguel", "fechado"):
            print(f"  [DESCARTADO - {status.upper()}] {r['nome']} ({r.get('instagram') or '-'}) — {evidencia}")
            r_desc = dict(r)
            r_desc["tipo_verificado"] = f"insta_{status}"
            r_desc["motivo_descarte"] = evidencia or f"Verificação indica {status}"
            removidos.append(r_desc)
        else:
            tag_st = "CONFIRMADO" if status == "presencial" else "REVISAR"
            print(f"  [{tag_st}] {r['nome']} ({r.get('instagram') or '-'}) — {evidencia or 'sem detalhe encontrado'}")
            mantidos.append(r)

    print(f"\nResumo Instagram:")
    print(f"  - Mantidos: {len(mantidos)}")
    print(f"  - Removidos (só delivery / fechados no Instagram): {len(removidos)}")

    if args.somente_relatorio:
        return

    # Atualiza o CSV principal mantendo apenas os não-descartados (com @instagram preenchido)
    colunas_orig = list(df.columns)
    with open(caminho_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=colunas_orig)
        w.writeheader()
        w.writerows(mantidos)

    # Anexa os removidos ao CSV de descartados (sem perder os que já estavam lá)
    desc_path = Path(args.descartados)
    existentes_desc = []
    if desc_path.exists():
        existentes_desc = pd.read_csv(desc_path, dtype=str, encoding="utf-8-sig").fillna("").to_dict("records")
    nomes_desc = {normalizar(x.get("nome", "")) for x in existentes_desc}
    for rem in removidos:
        if normalizar(rem["nome"]) not in nomes_desc:
            existentes_desc.append(rem)
    with open(desc_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS + ["tipo_verificado", "motivo_descarte"], extrasaction="ignore")
        w.writeheader()
        w.writerows(existentes_desc)

    print(f"\nCSVs atualizados:\n  - {caminho_csv}\n  - {desc_path}")


if __name__ == "__main__":
    main()
