"""Coleta automática de restaurantes em Rio Verde (GO) via Google Maps Grounding (Gemini).

Usa o `GEMINI_API_KEY` já configurado em `backend/.env` com a ferramenta oficial
Google Maps Grounding da API Gemini para buscar restaurantes ATIVOS no Google Maps
em Rio Verde (GO), trazendo:
  - nome, endereço, bairro e coordenadas
  - dias e horários de funcionamento
  - nota_google e total_avaliacoes reais do Google Maps
  - validação cruzada com os chunks retornados pelo Google Maps (descarta lugares não verificados)

Remove duplicatas já presentes em `dados/atrativos.csv` e gera `dados/coleta_gastronomia.csv`
com exatamente as 20 colunas da base oficial, pronto para revisar e incorporar.

Rodar (dentro da pasta backend):
    .venv/bin/python scripts/coletar_gastronomia.py
    .venv/bin/python scripts/coletar_gastronomia.py --culinarias mexicana,japonesa,portuguesa
    .venv/bin/python scripts/coletar_gastronomia.py --limite 8
No Windows:
    .venv\\Scripts\\python scripts\\coletar_gastronomia.py
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
load_dotenv(BACKEND / ".env")

from app.base_conhecimento import CAMINHO_PADRAO, distancia_km, normalizar  # noqa: E402

CENTRO = (-17.7923, -50.9192)
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "DescubraRioVerde/1.0 (coleta-gastronomia-academica)"

COLUNAS = [
    "id", "nome", "categoria", "descricao", "endereco", "bairro",
    "latitude", "longitude", "dias_funcionamento", "horario_abertura",
    "horario_fechamento", "duracao_visita_min", "tags", "precisa_carro",
    "serve_refeicao", "nota_google", "total_avaliacoes", "instagram",
    "fonte", "verificado_em",
]

CULINARIAS = {
    "mexicana": {
        "consulta": "comida mexicana ou restaurante tex-mex",
        "tags_base": ["gastronomia", "mexicana", "tex-mex", "jantar"],
    },
    "japonesa": {
        "consulta": "restaurante japonês ou sushi",
        "tags_base": ["gastronomia", "japonesa", "sushi", "jantar"],
    },
    "hamburguer": {
        "consulta": "hamburgueria artesanal",
        "tags_base": ["gastronomia", "hambúrguer", "hamburgueria", "artesanal", "jantar"],
    },
    "pizza": {
        "consulta": "pizzaria",
        "tags_base": ["gastronomia", "pizza", "pizzaria", "jantar"],
    },
    "portuguesa": {
        "consulta": "comida portuguesa ou restaurante de bacalhau",
        "tags_base": ["gastronomia", "portuguesa", "bacalhau", "jantar"],
    },
    "pastelaria": {
        "consulta": "pastelaria ou casa de pastéis e caldo de cana",
        "tags_base": ["gastronomia", "pastelaria", "pastel", "lanche"],
    },
    "vinhos": {
        "consulta": "casa de vinhos, adega, wine bar ou empório onde é possível sentar e degustar vinhos no local",
        "tags_base": ["gastronomia", "vinho", "wine bar", "adega", "jantar"],
    },
    "italiana": {
        "consulta": "restaurante italiano, cantina ou casa de massas",
        "tags_base": ["gastronomia", "italiana", "massas", "jantar"],
    },
    "arabe": {
        "consulta": "restaurante de comida árabe, esfiharia ou culinária libanesa",
        "tags_base": ["gastronomia", "árabe", "esfiha", "jantar"],
    },
    "frutos_do_mar": {
        "consulta": "restaurante de frutos do mar, peixaria ou culinária com peixes",
        "tags_base": ["gastronomia", "frutos do mar", "peixe", "almoço", "jantar"],
    },
    "churrascaria": {
        "consulta": "churrascaria, parrilla ou steakhouse",
        "tags_base": ["gastronomia", "churrascaria", "parrilla", "carne", "almoço", "jantar"],
    },
}


def _carregar_existentes(caminho: Path) -> tuple[int, list[str], set[tuple[float, float]]]:
    if not caminho.exists():
        return 1, [], set()
    df = pd.read_csv(caminho, dtype=str, encoding="utf-8-sig").fillna("")
    ids = [int(i) for i in df["id"] if str(i).strip().isdigit()]
    proximo_id = (max(ids) + 1) if ids else 1
    nomes = [normalizar(re.sub(r"[^\w\s]", " ", n)).strip() for n in df["nome"]]
    coords = set()
    for _, row in df.iterrows():
        try:
            coords.add((round(float(row["latitude"]), 4), round(float(row["longitude"]), 4)))
        except ValueError:
            pass
    return proximo_id, nomes, coords


def _ja_existe(nome: str, lat: float | None, lon: float | None,
               nomes: list[str], coords: set[tuple[float, float]]) -> bool:
    if lat is not None and lon is not None and (round(lat, 4), round(lon, 4)) in coords:
        return True
    n = normalizar(re.sub(r"[^\w\s]", " ", nome)).strip()
    n_base = normalizar(re.sub(r"[^\w\s]", " ", nome.split("-")[0].split("|")[0])).strip()
    for ex in nomes:
        if not ex:
            continue
        if difflib.SequenceMatcher(None, n, ex).ratio() >= 0.82:
            return True
        if len(n_base) >= 7 and (n_base in ex or ex in n_base):
            return True
    return False


def _geocodificar_nominatim(endereco: str, bairro: str) -> tuple[float | None, float | None]:
    rua = endereco.split("-")[0].strip() if endereco else ""
    consultas = [q for q in [f"{rua}, Rio Verde, GO, Brasil" if rua else "",
                             f"{bairro}, Rio Verde, GO, Brasil" if bairro else ""] if q]
    for q in consultas:
        params = urllib.parse.urlencode({"q": q, "format": "jsonv2", "limit": 1})
        req = urllib.request.Request(f"{NOMINATIM_URL}?{params}", headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                res = json.loads(r.read().decode("utf-8"))
            if res:
                return float(res[0]["lat"]), float(res[0]["lon"])
        except Exception:
            pass
        time.sleep(1.1)
    return None, None


def _extrair_json_lista(texto: str) -> list[dict]:
    if not texto:
        return []
    m = re.search(r"\[.*\]", texto, flags=re.S)
    if not m:
        return []
    try:
        dados = json.loads(m.group(0))
        return dados if isinstance(dados, list) else []
    except json.JSONDecodeError:
        return []


def _formatar_hora(valor: str, padrao: str) -> str:
    m = re.search(r"(\d{1,2})\s*[:h]\s*(\d{2})?", str(valor or ""))
    if not m:
        return padrao
    h = int(m.group(1)) % 24
    mn = int(m.group(2) or "0") % 60
    return f"{h:02d}:{mn:02d}"


def _inferir_refeicao(abre: str, fecha: str, informado: str = "") -> str:
    if informado in ("almoco", "jantar", "almoco_e_jantar"):
        return informado
    h_abre = int(abre.split(":")[0])
    h_fecha = int(fecha.split(":")[0])
    fecha_adj = h_fecha + 24 if h_fecha <= h_abre else h_fecha
    tem_almoco = h_abre <= 13 and fecha_adj >= 13
    tem_jantar = fecha_adj >= 20
    if tem_almoco and tem_jantar:
        return "almoco_e_jantar"
    if tem_almoco:
        return "almoco"
    return "jantar"


def _validar_no_grounding(nome: str, titulos_maps: list[str]) -> bool:
    if not titulos_maps:
        return True
    n = normalizar(re.sub(r"[^\w\s]", " ", nome)).strip()
    for t in titulos_maps:
        tn = normalizar(re.sub(r"[^\w\s]", " ", t.replace("- Google Maps", ""))).strip()
        if n in tn or tn in n or difflib.SequenceMatcher(None, n, tn).ratio() >= 0.65:
            return True
    return False


def buscar_google_maps(client, modelo: str, chave: str, limite: int) -> tuple[list[dict], list[str]]:
    from google.genai import types

    info = CULINARIAS[chave]
    prompt = (
        f"Pesquise no Google Maps até {limite} lugares reais de {info['consulta']} que estejam "
        f"ATIVOS e ABERTOS ao público (com salão/consumo no local, evite estabelecimentos fechados "
        f"permanentemente ou de outras cidades) em **Rio Verde, Goiás (GO)**.\n"
        f"Se não houver nenhum lugar real e ativo dessa culinária em Rio Verde - GO, responda apenas [].\n\n"
        f"Responda SOMENTE com um array JSON válido (sem markdown nem explicações), onde cada objeto tem:\n"
        f'{{"nome": "...", "descricao": "1 frase objetiva em português", "endereco": "Rua, nº - Bairro, Rio Verde - GO", '
        f'"bairro": "...", "latitude": -17.79, "longitude": -50.92, '
        f'"dias_funcionamento": "ex: ter a dom ou todos os dias", '
        f'"horario_abertura": "HH:MM", "horario_fechamento": "HH:MM", '
        f'"serve_refeicao": "almoco | jantar | almoco_e_jantar", '
        f'"nota_google": 4.6, "total_avaliacoes": 320, "instagram": ""}}'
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
    itens = _extrair_json_lista(resp.text or "")
    return itens, titulos_maps


def coletar(culinarias: list[str], limite: int, caminho_base: Path, saida: Path) -> list[dict]:
    from google import genai

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não encontrado em backend/.env.")
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").replace("gemini/", "").strip()
    client = genai.Client(api_key=api_key)

    proximo_id, nomes_ex, coords_ex = _carregar_existentes(caminho_base)
    print(f"Base atual: {len(nomes_ex)} atrativos | próximo ID sugerido: {proximo_id}")
    print(f"Consultando Google Maps (via {modelo}) em Rio Verde - GO...\n")

    hoje = date.today().isoformat()
    coletados: list[dict] = []
    nomes_vistos = list(nomes_ex)
    coords_vistos = set(coords_ex)
    contagem = {c: 0 for c in culinarias}

    for chave in culinarias:
        print(f"-> Buscando {chave}...")
        try:
            itens, titulos_maps = buscar_google_maps(client, modelo, chave, limite)
        except Exception as e:
            print(f"   [ERRO] Falha ao buscar {chave}: {e}")
            continue

        print(f"   Google Maps retornou {len(titulos_maps)} referência(s) verificada(s).")
        for item in itens:
            nome = str(item.get("nome") or "").strip()
            if not nome:
                continue
            if not _validar_no_grounding(nome, titulos_maps):
                print(f"   [ignorado - não confirmado no Google Maps] {nome}")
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
                print(f"   [já existe na base] {nome}")
                continue

            abre = _formatar_hora(item.get("horario_abertura", ""), "18:00")
            fecha = _formatar_hora(item.get("horario_fechamento", ""), "23:00")
            dias = str(item.get("dias_funcionamento") or "ter a dom").strip().lower()
            refeicao = _inferir_refeicao(abre, fecha, str(item.get("serve_refeicao") or "").strip().lower())
            dist = distancia_km(CENTRO[0], CENTRO[1], lat, lon) if (lat is not None and lon is not None) else 0.0
            precisa_carro = "sim" if dist > 8.0 else "nao"

            nota = item.get("nota_google")
            nota_str = f"{float(nota):.1f}" if nota not in (None, "") else ""
            tot = item.get("total_avaliacoes")
            tot_str = str(int(float(tot))) if tot not in (None, "") else ""

            coletados.append({
                "id": str(proximo_id),
                "nome": nome,
                "categoria": "gastronomia",
                "descricao": str(item.get("descricao") or f"Restaurante de culinária {chave} em Rio Verde.").strip(),
                "endereco": endereco,
                "bairro": bairro,
                "latitude": f"{lat:.6f}" if lat is not None else "",
                "longitude": f"{lon:.6f}" if lon is not None else "",
                "dias_funcionamento": dias,
                "horario_abertura": abre,
                "horario_fechamento": fecha,
                "duracao_visita_min": "90",
                "tags": ", ".join(CULINARIAS[chave]["tags_base"]),
                "precisa_carro": precisa_carro,
                "serve_refeicao": refeicao,
                "nota_google": nota_str,
                "total_avaliacoes": tot_str,
                "instagram": str(item.get("instagram") or "").strip(),
                "fonte": "Google Maps (coleta automática)",
                "verificado_em": hoje,
            })
            print(f"   + [{proximo_id}] {nome} | nota={nota_str or '-'} ({tot_str or '-'} aval.) | {dias} {abre}-{fecha}")
            proximo_id += 1
            nomes_vistos.append(normalizar(re.sub(r"[^\w\s]", " ", nome)).strip())
            if lat is not None and lon is not None:
                coords_vistos.add((round(lat, 4), round(lon, 4)))
            contagem[chave] += 1

    saida.parent.mkdir(parents=True, exist_ok=True)
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(coletados)

    print(f"\nTotal de novos restaurantes verificados no Google Maps: {len(coletados)}")
    for c, n in contagem.items():
        print(f"  - {c:12s}: {n}")
    print(f"\nArquivo salvo em: {saida}")
    return coletados


def filtrar_presencial(caminho_csv: Path, caminho_base: Path,
                       saida_presencial: Path, saida_descartados: Path) -> tuple[list[dict], list[dict]]:
    """Separa locais com atendimento presencial (mesas/salão) dos que são só delivery ou fechados."""
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY não encontrado em backend/.env.")
    modelo = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").replace("gemini/", "").strip()
    client = genai.Client(api_key=api_key)

    df = pd.read_csv(caminho_csv, dtype=str, encoding="utf-8-sig").fillna("")
    registros = df.to_dict("records")
    proximo_id, _, _ = _carregar_existentes(caminho_base)
    print(f"Verificando atendimento presencial no Google Maps para {len(registros)} locais...\n")

    classificacao: dict[str, tuple[str, str]] = {}
    lote_tam = 8
    for i in range(0, len(registros), lote_tam):
        lote = registros[i:i + lote_tam]
        lista_txt = "\n".join(f"- {r['nome']} ({r['endereco'] or r['bairro']})" for r in lote)
        prompt = (
            "Verifique no Google Maps cada estabelecimento abaixo em **Rio Verde, Goiás (GO)** e classifique "
            "se ele oferece **atendimento presencial com mesas/salão para comer ou beber no local**.\n\n"
            f"Estabelecimentos:\n{lista_txt}\n\n"
            "Responda SOMENTE com um array JSON válido (sem markdown), um objeto por estabelecimento:\n"
            '[{"nome": "nome exato da lista", "tipo": "presencial | delivery | fechado_ou_duvidoso", '
            '"motivo": "motivo curto baseado no Google Maps (ex.: tem mesas/consumo no local, só delivery/retirada, loja sem mesas, fechado)"}]'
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
                tipo = str(item.get("tipo") or "duvidoso").strip().lower()
                motivo = str(item.get("motivo") or "").strip()
                if nm:
                    classificacao[nm] = (tipo, motivo)
        except Exception as e:
            print(f"  [AVISO] Erro no lote {i // lote_tam + 1}: {e}")

    presenciais, descartados = [], []
    for r in registros:
        nm = normalizar(r["nome"]).strip()
        tipo, motivo = classificacao.get(nm, ("", ""))
        if not tipo:
            for k, v in classificacao.items():
                if k in nm or nm in k or difflib.SequenceMatcher(None, nm, k).ratio() >= 0.75:
                    tipo, motivo = v
                    break
        if tipo == "presencial":
            r["id"] = str(proximo_id)
            proximo_id += 1
            r["fonte"] = "Google Maps (presencial confirmado)"
            presenciais.append(r)
            print(f"  [PRESENCIAL] {r['nome']} — {motivo}")
        else:
            r_desc = dict(r)
            r_desc["tipo_verificado"] = tipo or "nao_confirmado"
            r_desc["motivo_descarte"] = motivo or "sem confirmação de salão/mesas no Google Maps"
            descartados.append(r_desc)
            print(f"  [DESCARTADO: {r_desc['tipo_verificado']}] {r['nome']} — {r_desc['motivo_descarte']}")

    with open(saida_presencial, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(presenciais)

    with open(saida_descartados, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS + ["tipo_verificado", "motivo_descarte"])
        w.writeheader()
        w.writerows(descartados)

    print(f"\nResumo da triagem presencial:")
    print(f"  - Presenciais (com mesas/salão): {len(presenciais)} -> {saida_presencial}")
    print(f"  - Delivery / sem salão / duvidosos: {len(descartados)} -> {saida_descartados}")
    return presenciais, descartados


def main():
    parser = argparse.ArgumentParser(description="Coleta automática de restaurantes em Rio Verde (GO) via Google Maps.")
    parser.add_argument(
        "--culinarias",
        default=",".join(CULINARIAS.keys()),
        help=f"Lista separada por vírgula (padrão: {','.join(CULINARIAS.keys())})",
    )
    parser.add_argument("--limite", type=int, default=6, help="Máximo de lugares por culinária (padrão: 6)")
    parser.add_argument("--base", default=str(CAMINHO_PADRAO), help="Caminho para dados/atrativos.csv")
    parser.add_argument("--saida", default=str(BACKEND / "dados" / "coleta_gastronomia.csv"), help="CSV de saída")
    parser.add_argument("--filtrar-presencial", action="store_true",
                        help="Verifica atendimento presencial (mesas/salão) no CSV já coletado e separa delivery")
    args = parser.parse_args()

    saida = Path(args.saida)
    descartados = saida.parent / "coleta_delivery_descartados.csv"
    if args.filtrar_presencial:
        filtrar_presencial(saida, Path(args.base), saida, descartados)
        return

    selecionadas = [c.strip().lower() for c in args.culinarias.split(",") if c.strip()]
    invalidas = [c for c in selecionadas if c not in CULINARIAS]
    if invalidas:
        parser.error(f"Culinárias desconhecidas: {', '.join(invalidas)}. Use: {', '.join(CULINARIAS.keys())}")

    coletar(selecionadas, args.limite, Path(args.base), saida)
    filtrar_presencial(saida, Path(args.base), saida, descartados)


if __name__ == "__main__":
    main()
