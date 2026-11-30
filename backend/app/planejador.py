"""Agendamento do roteiro: transforma uma lista de lugares em dias, períodos e horários.

É código determinístico (sem IA), usado em dois momentos:
1. Depois que os agentes escolhem e priorizam os lugares, o código encaixa cada um
   num dia e período em que ele esteja ABERTO, respeitando tempo, deslocamento e refeições.
   Isso garante que o roteiro final nunca tenha lugar inventado ou fechado.
2. No plano B (sem IA), a lista de prioridades vem direto da busca na base.
"""
from __future__ import annotations

import math
import os
from typing import Dict, List, Optional

from .base_conhecimento import BaseAtrativos, distancia_km, normalizar, para_hhmm, para_minutos, trajeto
from .modelos import DIAS_SEMANA, INTERESSES, NOMES_DIAS, PERIODOS, TIPOS_GASTRONOMIA, Bloco, Parada, Perfil, Roteiro

CENTRO_LAT = float(os.getenv("CENTRO_LAT", "-17.7923"))
CENTRO_LON = float(os.getenv("CENTRO_LON", "-50.9192"))

CATEGORIAS_REFEICAO = {"gastronomia"}
TOLERANCIA_MIN = 30
PERMANENCIA_MIN = 120  # permanência mínima padrão (~2 horas) para um passeio sem correria
POR_DO_SOL_MIN = 17 * 60  # chegada nos lugares de pôr do sol a partir das 17h  # a última parada de um período pode passar até 30 min do horário de fim
NOMES_CATEGORIAS = {**{k: v["nome"] for k, v in INTERESSES.items()}, "danca": "Dança", "leitura": "Leitura"}


# ---------------------------------------------------------------- função de utilidade
# Slide "Tipos de Agentes" (Aula 5): o agente baseado em UTILIDADE escolhe a ação com o melhor
# resultado, medido por uma função de utilidade. Aqui, cada lugar candidato recebe uma nota de 0 a 1:
PESOS = {"afinidade": 0.40, "avaliacao": 0.40, "proximidade": 0.20}


def _score_google(r: dict) -> float:
    """Combina nota no Google (70%) e volume de avaliações em escala log (30%) de 0 a 1."""
    nota = r.get("nota_google")
    if nota is None:
        return 0.45
    nota_norm = min(max((nota - 3.0) / 2.0, 0.0), 1.0)
    aval = r.get("total_avaliacoes") or 0
    pop_norm = min(math.log10(aval + 1) / 3.5, 1.0)  # ~3000+ avaliações = 1.0
    return 0.70 * nota_norm + 0.30 * pop_norm


def utilidade(posicao: int, total: int, r: dict, desloc_min: int, espera_min: int) -> dict:
    """Quão 'bom' é visitar este lugar agora. Devolve a nota final e cada critério."""
    criterios = {
        # quanto combina com o visitante (ordem de preferência definida pelos agentes / busca RAG)
        "afinidade": 1 - posicao / max(total, 1),
        # prioridade: maior nota no Google + mais avaliações
        "avaliacao": _score_google(r),
        # mais perto da parada anterior = melhor
        "proximidade": 1 - min(desloc_min, 60) / 60,
    }
    nota = sum(PESOS[k] * v for k, v in criterios.items()) - min(espera_min, 120) / 240
    return {"nota": round(nota, 3), **{k: round(v, 2) for k, v in criterios.items()}}


def janelas(perfil: Perfil) -> List[dict]:
    """Cada combinação de dia e período escolhido vira uma janela de tempo."""
    inicio_semana = DIAS_SEMANA.index(perfil.dia_semana) if perfil.dia_semana in DIAS_SEMANA else 4
    lista = []
    for d in range(perfil.dias):
        dia = (inicio_semana + d) % 7
        for p in ["manha", "tarde", "noite"]:
            if p in perfil.periodos:
                info = PERIODOS[p]
                lista.append({"dia": d + 1, "dia_semana": dia, "periodo": p,
                              "inicio": para_minutos(info["inicio"]), "fim": para_minutos(info["fim"])})
    return lista


def _combina_tipo_gastronomia(r: dict, tipo: str) -> bool:
    info = TIPOS_GASTRONOMIA.get(tipo)
    if not info:
        return False
    texto = normalizar(f"{r.get('nome', '')} {r.get('tags', '')} {r.get('descricao', '')}")
    return any(normalizar(t) in texto for t in info["termos"].split() if len(t) >= 4)


def consulta_do_perfil(perfil: Perfil) -> str:
    termos = [INTERESSES[i]["termos"] for i in perfil.interesses if i in INTERESSES]
    termos += [TIPOS_GASTRONOMIA[t]["termos"] for t in perfil.tipos_gastronomia if t in TIPOS_GASTRONOMIA]
    return " ".join(termos + [perfil.outro, perfil.observacoes])


def categorias_do_perfil(perfil: Perfil) -> List[str]:
    return [c for i in perfil.interesses if i in INTERESSES for c in INTERESSES[i]["categorias"]]


def candidatos_diversos(base: BaseAtrativos, perfil: Perfil, k: int = 30) -> List[dict]:
    """Recupera lugares da base (RAG) garantindo que CADA interesse marcado apareça,
    intercalando os melhores de cada um (1º de pesca, 1º de cachoeira, ..., 2º de pesca...)."""
    listas = []
    texto_livre = f"{perfil.outro} {perfil.observacoes}".strip()
    if texto_livre:
        # O que o visitante escreveu explicitamente (ex.: "gosto de rock", "sorvete") tem prioridade máxima
        cats_alvo = categorias_do_perfil(perfil) or None
        listas.append(base.buscar(texto_livre, cats_alvo, k=6))
        if cats_alvo:
            listas.append(base.buscar(texto_livre, None, k=6))
    tipos_gastro = [t for t in perfil.tipos_gastronomia if t in TIPOS_GASTRONOMIA]
    for i in perfil.interesses:
        if i in INTERESSES:
            if i == "gastronomia" and tipos_gastro:
                for t in tipos_gastro:
                    achados = base.buscar(TIPOS_GASTRONOMIA[t]["termos"] + " " + perfil.observacoes, ["gastronomia"], k=12)
                    exatos = [a for a in achados if a["categoria"] == "gastronomia" and _combina_tipo_gastronomia(a, t)]
                    # Garante que lugares exatos da culinária escolhida venham no topo
                    if not exatos:
                        exatos = [r for r in base.todos() if r["categoria"] == "gastronomia" and _combina_tipo_gastronomia(r, t)]
                    listas.append(exatos or [a for a in achados if a["categoria"] == "gastronomia"][:3])
                continue
            cats = INTERESSES[i]["categorias"]
            consulta_i = f"{perfil.observacoes} {perfil.observacoes} {INTERESSES[i]['termos']}".strip()
            achados = base.buscar(consulta_i, cats, k=8)
            if cats:
                achados = [a for a in achados if a["categoria"] in cats] or achados[:2]
            listas.append(achados)
    resultado, vistos = [], set()
    for rodada in range(max((len(l) for l in listas), default=0)):
        for lista in listas:
            if rodada < len(lista) and lista[rodada]["id"] not in vistos:
                resultado.append(lista[rodada])
                vistos.add(lista[rodada]["id"])
    cats_perfil = set(categorias_do_perfil(perfil))
    for extra in base.buscar(consulta_do_perfil(perfil), list(cats_perfil), k=k):
        if extra["id"] in vistos:
            continue
        # Se o visitante escolheu interesses específicos (sem texto livre), não mistura categorias não pedidas
        if cats_perfil and not texto_livre and extra["categoria"] not in cats_perfil:
            continue
        # Se o visitante escolheu tipos específicos de gastronomia, não fura a fila com outros restaurantes
        if tipos_gastro and extra["categoria"] == "gastronomia" and not any(_combina_tipo_gastronomia(extra, t) for t in tipos_gastro):
            continue
        resultado.append(extra)
        vistos.add(extra["id"])
    return resultado[:k]


def agendar(base: BaseAtrativos, perfil: Perfil, prioridades: List[str],
            periodo_preferido: Optional[Dict[str, str]] = None, motivos: Optional[Dict[str, str]] = None,
            reserva: Optional[List[str]] = None) -> tuple[List[Bloco], List[str]]:
    """Encaixa os lugares nas janelas. 'prioridades' vem na ordem de preferência.
    'reserva' só é usada para não deixar um período vazio."""
    periodo_preferido = periodo_preferido or {}
    motivos = motivos or {}
    usados, avisos = set(), []
    blocos: List[Bloco] = []

    fim_do_dia: Dict[int, int] = {}
    ultimo_lugar: Dict[int, dict] = {}
    categorias_no_dia: Dict[int, set] = {}
    for j in janelas(perfil):
        # o período pode começar mais tarde se o anterior do mesmo dia se estendeu
        relogio, refeicao_feita = max(j["inicio"], fim_do_dia.get(j["dia"], 0)), False
        atual = ultimo_lugar.get(j["dia"])  # trajeto desde o último lugar do período anterior
        cats_dia = categorias_no_dia.setdefault(j["dia"], set())
        limite_janela = j["fim"] + TOLERANCIA_MIN
        paradas: List[Parada] = []
        # Só usa reserva genérica quando o visitante não escolheu interesses específicos
        usar_reserva = not perfil.interesses
        conjuntos = [list(prioridades)] + ([[i for i in (reserva or []) if i not in prioridades]] if usar_reserva else [])
        for idx_conj, lista in enumerate(conjuntos):
            e_reserva = idx_conj > 0
            while True:
                melhor, melhor_nota = None, -math.inf
                for posicao, id_ in enumerate(lista):
                    r = base.obter(id_)
                    if r is None or id_ in usados:
                        continue
                    if r["categoria"] in cats_dia:
                        continue  # apenas 1 local de cada categoria por dia (mais 2 alternativas para trocar)
                    if e_reserva and len(paradas) >= 2:
                        continue  # a reserva só completa períodos com poucas paradas
                    pref = periodo_preferido.get(id_)
                    if pref and pref != j["periodo"] and pref in perfil.periodos:
                        continue  # os agentes preferem este lugar em outro período
                    refeicao = r["categoria"] in CATEGORIAS_REFEICAO or bool(r["serve_refeicao"])
                    if refeicao and refeicao_feita:
                        continue  # uma refeição por período basta
                    km = 0 if atual is None else distancia_km(atual["latitude"], atual["longitude"],
                                                             r["latitude"], r["longitude"])
                    desloc, _ = (0, "") if atual is None else trajeto(km)
                    abre = para_minutos(r["horario_abertura"])
                    if j["periodo"] == "tarde" and "por do sol" in normalizar(r["tags"]):
                        abre = max(abre, POR_DO_SOL_MIN)  # lugar de pôr do sol fica para o fim da tarde
                    chegada = max(relogio + desloc, abre if abre >= j["inicio"] else relogio + desloc)
                    espera_max = 150 if abre == POR_DO_SOL_MIN else 60
                    if paradas and chegada - (relogio + desloc) > espera_max:
                        continue  # entre paradas, não deixa o visitante esperando mais de 1 hora
                    # (a primeira parada do período pode começar mais tarde, ex.: restaurante que abre às 11h)
                    duracao = max(r["duracao_visita_min"], PERMANENCIA_MIN)
                    saida = chegada + duracao
                    if saida > limite_janela or not base.aberto(r, j["dia_semana"], chegada, saida):
                        continue
                    espera = 0 if (not paradas or abre == POR_DO_SOL_MIN) else chegada - relogio - desloc
                    util = utilidade(posicao, len(lista), r, desloc, espera)
                    if abre == POR_DO_SOL_MIN and relogio + desloc < POR_DO_SOL_MIN - 60:
                        util["nota"] -= 0.5  # pôr do sol fecha a tarde: antes, preenche o resto do período
                    if util["nota"] > melhor_nota:
                        melhor, melhor_nota = (r, chegada, saida, desloc, km, refeicao, util), util["nota"]
                if melhor is None:
                    break
                r, chegada, saida, desloc, km, refeicao, util = melhor
                if atual is None:
                    km_centro = distancia_km(CENTRO_LAT, CENTRO_LON, r["latitude"], r["longitude"])
                    desloc_centro, desloc_txt = trajeto(km_centro, "Saindo do Centro")
                    desloc_exibir = desloc_centro
                else:
                    _, desloc_txt = trajeto(km, "Trajeto entre paradas")
                    desloc_exibir = desloc
                alts = _alternativas(base, perfil, r, j["dia_semana"], chegada, saida, usados | {r["id"]})
                paradas.append(_parada(r, len(paradas) + 1, chegada, saida, desloc_exibir, desloc_txt, motivos.get(r["id"], ""), util, alts))
                usados.add(r["id"])
                cats_dia.add(r["categoria"])
                refeicao_feita = refeicao_feita or refeicao
                relogio, atual = saida, r

        if paradas:
            fim_do_dia[j["dia"]] = relogio
            ultimo_lugar[j["dia"]] = atual
        info = PERIODOS[j["periodo"]]
        blocos.append(Bloco(dia=j["dia"], dia_semana=NOMES_DIAS[j["dia_semana"]], periodo=j["periodo"],
                            periodo_nome=info["nome"], faixa=info["faixa"], paradas=paradas))
        if not paradas:
            avisos.append(f"Não encontramos lugares abertos para {info['nome'].lower()} de "
                          f"{NOMES_DIAS[j['dia_semana']].lower()} com essas escolhas.")
    return blocos, avisos


def _alternativas(base: BaseAtrativos, perfil: Perfil, principal: dict, dia_semana: int,
                  chegada: int, saida: int, usados: set, limite: int = 2) -> List[dict]:
    """Busca até 2 locais extras da mesma categoria, abertos no horário, ordenados por maior nota e mais avaliações."""
    cat = principal["categoria"]
    tipos_gastro = [t for t in perfil.tipos_gastronomia if t in TIPOS_GASTRONOMIA] if cat == "gastronomia" else []
    candidatos = [
        x for item in base.todos()
        if (x := base.obter(item["id"])) is not None
        and x["id"] not in usados and x["categoria"] == cat and base.aberto(x, dia_semana, chegada, saida)
    ]
    if tipos_gastro:
        mesmo_tipo = [x for x in candidatos if any(_combina_tipo_gastronomia(x, t) for t in tipos_gastro)]
        outros = [x for x in candidatos if x not in mesmo_tipo]
        mesmo_tipo.sort(key=lambda x: (_score_google(x), x.get("nota_google") or 0, x.get("total_avaliacoes") or 0), reverse=True)
        outros.sort(key=lambda x: (_score_google(x), x.get("nota_google") or 0, x.get("total_avaliacoes") or 0), reverse=True)
        ordenados = (mesmo_tipo + outros)[:limite]
    else:
        candidatos.sort(key=lambda x: (_score_google(x), x.get("nota_google") or 0, x.get("total_avaliacoes") or 0), reverse=True)
        ordenados = candidatos[:limite]

    resultado = []
    for x in ordenados:
        desc = x["descricao"]
        if x["categoria"] == "parques" and "piquenique" not in normalizar(desc) and "descansar" not in normalizar(desc):
            desc = f"{desc.rstrip('.')}. Ótimo lugar para ler, fazer piquenique e descansar ao ar livre."
        resultado.append({
            "atrativo_id": x["id"],
            "nome": x["nome"],
            "categoria": x["categoria"],
            "categoria_nome": NOMES_CATEGORIAS.get(x["categoria"], x["categoria"].replace("_", " ").capitalize()),
            "descricao": desc,
            "endereco": x["endereco"],
            "bairro": x["bairro"],
            "refeicao": x["serve_refeicao"] or ("almoco" if x["categoria"] == "gastronomia" else ""),
            "acesso": x["acesso"],
            "acesso_texto": x["acesso_texto"],
            "motivo": desc,
            "nota_google": x["nota_google"],
            "total_avaliacoes": x["total_avaliacoes"],
            "latitude": x["latitude"],
            "longitude": x["longitude"],
        })
    return resultado


def _parada(r: dict, ordem: int, chegada: int, saida: int, desloc: int, desloc_txt: str, motivo: str,
            util: Optional[dict] = None, alternativas: Optional[List[dict]] = None) -> Parada:
    refeicao = r["serve_refeicao"] or ("almoco" if r["categoria"] == "gastronomia" else "")
    descricao = r["descricao"]
    if r["categoria"] == "parques":
        dica_parque = "Ótimo lugar para ler, fazer piquenique e descansar ao ar livre."
        if "piquenique" not in normalizar(motivo) and "descansar" not in normalizar(motivo):
            motivo = f"{motivo.rstrip('.')}. {dica_parque}" if motivo else f"{descricao.rstrip('.')}. {dica_parque}"
    return Parada(
        ordem=ordem, atrativo_id=r["id"], nome=r["nome"], categoria=r["categoria"],
        categoria_nome=NOMES_CATEGORIAS.get(r["categoria"], r["categoria"].replace("_", " ").capitalize()),
        descricao=r["descricao"], endereco=r["endereco"], bairro=r["bairro"],
        horario_chegada=para_hhmm(chegada), horario_saida=para_hhmm(saida), duracao_min=saida - chegada,
        deslocamento_min=desloc, deslocamento_texto=desloc_txt,
        refeicao=refeicao, acesso=r["acesso"], acesso_texto=r["acesso_texto"],
        motivo=motivo,
        nota_google=r["nota_google"], total_avaliacoes=r["total_avaliacoes"],
        latitude=r["latitude"], longitude=r["longitude"], utilidade=util or {},
        alternativas=alternativas or [],
    )


def _periodos_disponiveis(base: BaseAtrativos, interesse: str, perfil: Perfil) -> List[str]:
    """Descobre em quais períodos (manha, tarde, noite) existem locais abertos no dia escolhido."""
    dia = DIAS_SEMANA.index(perfil.dia_semana) if perfil.dia_semana in DIAS_SEMANA else 4
    cats = set(INTERESSES[interesse]["categorias"])
    tipos_gastro = [t for t in perfil.tipos_gastronomia if t in TIPOS_GASTRONOMIA] if interesse == "gastronomia" else []
    disponiveis = []
    for p_id in ("manha", "tarde", "noite"):
        if p_id in perfil.periodos:
            continue
        inicio = para_minutos(PERIODOS[p_id]["inicio"])
        fim = para_minutos(PERIODOS[p_id]["fim"]) + TOLERANCIA_MIN
        for item in base.todos():
            r = base.obter(item["id"])
            if not r or r["categoria"] not in cats:
                continue
            if tipos_gastro and not any(_combina_tipo_gastronomia(r, t) for t in tipos_gastro):
                continue
            abre = para_minutos(r["horario_abertura"])
            chegada = max(inicio, abre if abre >= inicio else inicio)
            saida = chegada + max(r["duracao_visita_min"], PERMANENCIA_MIN)
            if saida <= fim and base.aberto(r, dia, chegada, saida):
                disponiveis.append(p_id)
                break
    return disponiveis


def _sugerir_para_lacuna(base: BaseAtrativos, blocos: List[Bloco], perfil: Perfil) -> Optional[dict]:
    """Se a 1ª parada do primeiro bloco abre bem depois do início do período (ex.: 11:00 na manhã),
    sugere até 3 atividades diversas (parque, café, história/compras) para aproveitar o tempo livre."""
    if not blocos or not blocos[0].paradas:
        return None
    b0 = blocos[0]
    p0 = b0.paradas[0]
    inicio_periodo = para_minutos(PERIODOS[b0.periodo]["inicio"])
    chegada_p0 = para_minutos(p0.horario_chegada)
    if chegada_p0 < 6 * 60 and b0.periodo == "noite":
        chegada_p0 += 24 * 60
    # Precisa de pelo menos 2h de folga antes da 1ª parada (ex.: 08:00 -> 11:00 = 3h)
    if chegada_p0 - inicio_periodo < 120:
        return None

    dia = DIAS_SEMANA.index(perfil.dia_semana) if perfil.dia_semana in DIAS_SEMANA else 4
    usados = {p.atrativo_id for b in blocos for p in b.paradas}
    fim_sugestao = min(inicio_periodo + PERMANENCIA_MIN, chegada_p0 - 15)
    if fim_sugestao - inicio_periodo < 60:
        return None

    cats_preferidas = ["parques", "cafes", "historia", "compras", "esporte"]
    opcoes = []
    for cat in cats_preferidas:
        if len(opcoes) >= 3:
            break
        cands = []
        for item in base.todos():
            r = base.obter(item["id"])
            if not r or r["id"] in usados or r["categoria"] != cat:
                continue
            if base.aberto(r, dia, inicio_periodo, fim_sugestao):
                cands.append(r)
        if not cands:
            continue
        cands.sort(key=lambda x: (_score_google(x), x.get("nota_google") or 0, x.get("total_avaliacoes") or 0), reverse=True)
        x = cands[0]
        km_centro = distancia_km(CENTRO_LAT, CENTRO_LON, x["latitude"], x["longitude"])
        desloc_c, desloc_txt = trajeto(km_centro, "Saindo do Centro")
        desc = x["descricao"]
        if x["categoria"] == "parques" and "piquenique" not in normalizar(desc) and "descansar" not in normalizar(desc):
            desc = f"{desc.rstrip('.')}. Ótimo lugar para ler, fazer piquenique e descansar ao ar livre."
        opcoes.append({
            "atrativo_id": x["id"],
            "nome": x["nome"],
            "categoria": x["categoria"],
            "categoria_nome": NOMES_CATEGORIAS.get(x["categoria"], x["categoria"].replace("_", " ").capitalize()),
            "descricao": desc,
            "endereco": x["endereco"],
            "bairro": x["bairro"],
            "horario_chegada": para_hhmm(inicio_periodo),
            "horario_saida": para_hhmm(fim_sugestao),
            "duracao_min": fim_sugestao - inicio_periodo,
            "deslocamento_min": desloc_c,
            "deslocamento_texto": desloc_txt,
            "refeicao": x["serve_refeicao"],
            "acesso": x["acesso"],
            "acesso_texto": x["acesso_texto"],
            "motivo": desc,
            "nota_google": x["nota_google"],
            "total_avaliacoes": x["total_avaliacoes"],
            "latitude": x["latitude"],
            "longitude": x["longitude"],
            "alternativas": [],
        })
    if not opcoes:
        return None
    return {
        "dia": b0.dia,
        "periodo": b0.periodo,
        "periodo_nome": b0.periodo_nome,
        "inicio_livre": para_hhmm(inicio_periodo),
        "primeira_parada_hora": p0.horario_chegada,
        "primeira_parada_nome": p0.nome,
        "opcoes": opcoes,
    }


def montar_roteiro(blocos: List[Bloco], titulo: str, resumo: str, verificacoes: List[str],
                   avisos: List[str], perfil: Optional[Perfil] = None,
                   base: Optional[BaseAtrativos] = None) -> Roteiro:
    paradas = [p for b in blocos for p in b.paradas]
    com_carro = [p for p in paradas if p.acesso == "carro"]
    avisos = list(avisos)
    alertas_topo: List[dict] = []
    if perfil is not None:  # avisa quando um interesse marcado não coube no roteiro
        categorias = {p.categoria for p in paradas}
        faltando_ids = [i for i in perfil.interesses
                        if i in INTERESSES and INTERESSES[i]["categorias"]
                        and not categorias & set(INTERESSES[i]["categorias"])]
        for i in faltando_ids:
            nome_int = INTERESSES[i]["nome"]
            if i == "gastronomia" and perfil.tipos_gastronomia:
                sub = [TIPOS_GASTRONOMIA[t]["nome"] for t in perfil.tipos_gastronomia if t in TIPOS_GASTRONOMIA]
                if sub:
                    nome_int = f"Gastronomia ({', '.join(sub)})"
            sugeridos = _periodos_disponiveis(base, i, perfil) if base else []
            if sugeridos:
                nomes_p = " ou ".join(PERIODOS[p]["nome"] for p in sugeridos)
                msg = f"Não encontramos {nome_int} aberto nesse dia e período. Há opções abertas na {nomes_p}."
            else:
                msg = f"Não encontramos {nome_int} aberto nesse dia e período. Tente outro dia da semana ou outro período."
            alertas_topo.append({"interesse": nome_int, "mensagem": msg, "periodos_sugeridos": sugeridos})
    if com_carro:
        nomes = ", ".join(p.nome for p in com_carro)
        avisos.insert(0, f"Precisa de carro para: {nomes}.")
    sugestao_lacuna = _sugerir_para_lacuna(base, blocos, perfil) if (base and perfil) else None
    return Roteiro(titulo=titulo, resumo=resumo, blocos=blocos, total_paradas=len(paradas),
                   paradas_com_carro=len(com_carro), verificacoes=verificacoes,
                   avisos=list(dict.fromkeys(avisos)), alertas_topo=alertas_topo,
                   sugestao_lacuna=sugestao_lacuna)


def titulo_padrao(perfil: Perfil, blocos: Optional[List[Bloco]] = None) -> str:
    """Título a partir do que REALMENTE entrou no roteiro (ou dos interesses, se ainda não há paradas)."""
    no_roteiro = [p.categoria for b in (blocos or []) for p in b.paradas]
    nomes = []
    for c in no_roteiro:
        nome = NOMES_CATEGORIAS.get(c, c.replace("_", " ")).lower()
        if nome not in nomes:
            nomes.append(nome)
    nomes = nomes[:3] or [INTERESSES[i]["nome"].lower() for i in perfil.interesses if i in INTERESSES][:3]
    if not nomes:
        return "Seu roteiro por Rio Verde"
    texto = nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]
    return texto[0].upper() + texto[1:]


def planejar_offline(base: BaseAtrativos, perfil: Perfil) -> Roteiro:
    """Plano B sem IA: prioridades vêm direto da busca na base."""
    candidatos = candidatos_diversos(base, perfil, k=40)
    reserva = [r["id"] for r in base.buscar("passeio turismo cidade parque praça", None, k=40)]
    blocos, avisos = agendar(base, perfil, [c["id"] for c in candidatos], reserva=reserva)
    dias = "um dia" if perfil.dias == 1 else f"{perfil.dias} dias"
    return montar_roteiro(blocos, titulo_padrao(perfil, blocos),
                          f"Um roteiro de {dias} montado a partir das suas escolhas.", [], avisos, perfil, base)
