"""Protocolo padronizado de benchmark e qualidade do Descubra Rio Verde.

Todos da equipe rodam o MESMO script, com os MESMOS 6 cenários, e comparam os arquivos gerados:
    dados/avaliacao/resultados_<maquina>.json   dados brutos (ambiente, respostas, etapas, tempos, métricas)
    dados/avaliacao/resumo_<maquina>.csv        uma linha por execução (cenário x modo), para juntar e gerar gráficos
    dados/avaliacao/relatorio_<maquina>.md      resumo em português

Rodar (dentro da pasta backend, com o Ollama aberto e o .env preenchido):
    .venv/bin/python scripts/avaliar_qualidade.py                     # protocolo completo
    .venv/bin/python scripts/avaliar_qualidade.py --experimento       # + experimento de latência do modo local
    .venv/bin/python scripts/avaliar_qualidade.py --modos offline     # só alguns modos (gemini, local, offline)
No Windows: .venv\\Scripts\\python scripts\\avaliar_qualidade.py

O script chama a mesma função do endpoint POST /api/roteiro (app.main.gerar_roteiro), então a
contingência é exatamente a do sistema. O cache usado é temporário: o cache real não é alterado.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import difflib
import io
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(BACKEND / "scripts"))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(BACKEND / ".env")
os.environ.pop("MODO_PADRAO", None)  # o protocolo escolhe o modo de cada execução

from app import agentes, main  # noqa: E402
from app.agentes import _cita_outro_dia, _json_no_texto  # noqa: E402
from app.base_conhecimento import normalizar, para_minutos  # noqa: E402
from app.modelos import INTERESSES, NOMES_DIAS, PERIODOS, Perfil  # noqa: E402
from app.planejador import TOLERANCIA_MIN  # noqa: E402
from auditar_base import auditar  # noqa: E402

VERSAO_PROTOCOLO = "1.0"
SAIDA = BACKEND / "dados" / "avaliacao"

CENARIOS = {
    "C1": {"descricao": "1 dia, sexta, manhã+tarde",
           "perfil": {"interesses": ["cachoeiras", "pesca"], "dias": 1, "dia_semana": "sex", "periodos": ["manha", "tarde"]}},
    "C2": {"descricao": "domingo, restrição de abertura",
           "perfil": {"interesses": ["historia", "parques", "cafes"], "dias": 1, "dia_semana": "dom", "periodos": ["manha", "tarde"]}},
    "C3": {"descricao": "noite + vida noturna",
           "perfil": {"interesses": ["barzinho", "gastronomia", "vida_noturna"], "dias": 1, "dia_semana": "sab", "periodos": ["noite"]}},
    "C4": {"descricao": "múltiplos dias, sem repetição",
           "perfil": {"interesses": ["gastronomia", "parques", "compras", "cafes"], "dias": 3, "dia_semana": "sex",
                      "periodos": ["manha", "tarde", "noite"]}},
    "C5": {"descricao": "família + pedido livre",
           "perfil": {"interesses": ["familia", "parques"], "outro": "sorvete", "observacoes": "passeio tranquilo com crianças",
                      "dias": 1, "dia_semana": "sab", "periodos": ["manha", "tarde"]}},
    "C6": {"descricao": "interesses vazios / genérico",
           "perfil": {"interesses": [], "dias": 1, "dia_semana": "qua", "periodos": ["manha", "tarde"]}},
}
CENARIOS_CONTINGENCIA = ["C1", "C5"]

# Experimento de latência do modo local: cada variante muda só variáveis de ambiente.
# Variantes com modelo não instalado no Ollama são puladas (e registradas como puladas).
VARIANTES_LATENCIA = {
    "padrao": {},
    "max_tokens_300": {"OLLAMA_MAX_TOKENS": "300"},
    "llama3.2_1b": {"OLLAMA_MODEL": "llama3.2:1b"},
    "qwen2.5_3b": {"OLLAMA_MODEL": "qwen2.5:3b"},
    "qwen2.5_3b_300": {"OLLAMA_MODEL": "qwen2.5:3b", "OLLAMA_MAX_TOKENS": "300"},
}

NOMES_AGENTES = {"Pesquisador": "pesquisador", "Planejador": "planejador",
                 "Verificador (Chain-of-Verification)": "verificador"}
FAMILIA = ["familia", "crianca", "parquinho", "brinquedo", "infantil"]


# ====================================================================== ambiente
def _cmd(*args: str) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=15, cwd=BACKEND).stdout.strip()
    except Exception:
        return ""


def ambiente(maquina: str) -> dict:
    sistema = platform.system()
    cpu, ram_gb, gpu = platform.processor() or platform.machine(), None, ""
    if sistema == "Darwin":
        cpu = _cmd("sysctl", "-n", "machdep.cpu.brand_string") or cpu
        memoria = _cmd("sysctl", "-n", "hw.memsize")
        ram_gb = round(int(memoria) / 1024 ** 3, 1) if memoria.isdigit() else None
        info = _cmd("system_profiler", "SPDisplaysDataType")
        nome = re.search(r"Chipset Model:\s*(.+)", info)
        nucleos = re.search(r"Total Number of Cores:\s*(\d+)", info)
        gpu = (nome.group(1).strip() if nome else "") + (f" ({nucleos.group(1)} núcleos de GPU)" if nucleos else "")
        versao = f"macOS {platform.mac_ver()[0]}"
    elif sistema == "Windows":
        ps = "powershell", "-NoProfile", "-Command"
        cpu = _cmd(*ps, "(Get-CimInstance Win32_Processor).Name") or cpu
        memoria = _cmd(*ps, "(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory")
        ram_gb = round(int(memoria) / 1024 ** 3, 1) if memoria.isdigit() else None
        gpu = ", ".join(_cmd(*ps, "(Get-CimInstance Win32_VideoController).Name").splitlines())
        versao = f"Windows {platform.release()} ({platform.version()})"
    else:
        with contextlib.suppress(Exception):
            cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
        with contextlib.suppress(Exception):
            kb = next(int(l.split()[1]) for l in open("/proc/meminfo") if l.startswith("MemTotal"))
            ram_gb = round(kb / 1024 ** 2, 1)
        versao = f"{sistema} {platform.release()}"
    if shutil.which("nvidia-smi"):
        nvidia = _cmd("nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader")
        gpu = ", ".join(filter(None, [nvidia.replace("\n", ", "), gpu]))
    ollama_versao = ""
    with contextlib.suppress(Exception):
        with urllib.request.urlopen(main._url_ollama("/api/version"), timeout=2) as r:
            ollama_versao = json.load(r).get("version", "")
    return {
        "maquina": maquina, "data": datetime.now().isoformat(timespec="seconds"),
        "versao_protocolo": VERSAO_PROTOCOLO,
        "so": versao, "arquitetura": platform.machine(), "cpu": cpu, "nucleos_cpu": os.cpu_count(),
        "ram_gb": ram_gb, "gpu": gpu or "não detectada", "python": platform.python_version(),
        "commit": _cmd("git", "rev-parse", "--short", "HEAD"),
        "alteracoes_locais": bool(_cmd("git", "status", "--porcelain", "--", "app", "dados/atrativos.csv")),
        "GEMINI_MODEL": os.getenv("GEMINI_MODEL", "gemini/gemini-3.6-flash"),
        "GEMINI_RACIOCINIO": os.getenv("GEMINI_RACIOCINIO", "low"),
        "GEMINI_MAX_TOKENS": os.getenv("GEMINI_MAX_TOKENS", "1200"),
        "gemini_configurado": bool(os.getenv("GEMINI_API_KEY")),
        "OLLAMA_MODEL": main._modelo_local(), "OLLAMA_MAX_TOKENS": os.getenv("OLLAMA_MAX_TOKENS", "500"),
        "ollama_versao": ollama_versao, "ollama_pronto": main._ollama_pronto(),
        "modelos_ollama": _modelos_ollama(),
    }


def _modelos_ollama() -> list:
    try:
        with urllib.request.urlopen(main._url_ollama("/api/tags"), timeout=2) as r:
            return sorted(m["name"] for m in json.load(r).get("models", []))
    except Exception:
        return []


def aquecer_ollama() -> float | None:
    """Carrega o modelo local na memória ANTES de cronometrar (o 1º uso é sempre mais lento)."""
    if not main._ollama_pronto():
        return None
    inicio = time.perf_counter()
    corpo = json.dumps({"model": main._modelo_local(), "prompt": "ok", "stream": False,
                        "keep_alive": "60m", "options": {"num_predict": 1}}).encode()
    req = urllib.request.Request(main._url_ollama("/api/generate"), data=corpo, headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=300).read()
    return round(time.perf_counter() - inicio, 2)


# ====================================================================== instrumentação
class Instrumentacao:
    """Envolve funções de app.agentes para registrar o que cada agente recebeu, devolveu e quanto demorou,
    sem mudar o comportamento do sistema."""

    def __init__(self):
        self.agentes: list[dict] = []
        self.candidatos: list[str] = []
        self.agendamentos: list[list[str]] = []
        self._originais = {}

    def __enter__(self):
        o = self._originais = {n: getattr(agentes, n) for n in ("_rodar", "agendar", "candidatos_diversos", "Crew")}
        registro = self

        class CrewMedida(o["Crew"]):
            def kickoff(self, *a, **k):
                saida = super().kickoff(*a, **k)
                registro._uso = getattr(saida, "token_usage", None)
                return saida

        def rodar(agente, descricao, esperado, sufixo):
            self._uso, inicio = None, time.perf_counter()
            with _silencio():
                texto = o["_rodar"](agente, descricao, esperado, sufixo)
            uso = self._uso
            self.agentes.append({
                "papel": agente.role, "tempo_s": round(time.perf_counter() - inicio, 2),
                "prompt_chars": len(descricao) + len(esperado), "saida_chars": len(texto or ""),
                "tokens_prompt": getattr(uso, "prompt_tokens", None), "tokens_saida": getattr(uso, "completion_tokens", None),
            })
            return texto

        def agendar(*a, **k):
            blocos, avisos = o["agendar"](*a, **k)
            self.agendamentos.append([p.atrativo_id for b in blocos for p in b.paradas])
            return blocos, avisos

        def candidatos(*a, **k):
            lista = o["candidatos_diversos"](*a, **k)
            self.candidatos = [c["id"] for c in lista]
            return lista

        agentes._rodar, agentes.agendar, agentes.candidatos_diversos, agentes.Crew = rodar, agendar, candidatos, CrewMedida
        return self

    def __exit__(self, *exc):
        for nome, valor in self._originais.items():
            setattr(agentes, nome, valor)


@contextlib.contextmanager
def _silencio():
    """O CrewAI imprime muito (verbose=True): manda para um buffer durante a medição."""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer), contextlib.redirect_stderr(buffer):
        yield


@contextlib.contextmanager
def condicoes(cache: Path, internet: bool | None = None, ollama: bool | None = None, env: dict | None = None):
    """Simula internet/Ollama ausentes e aponta o cache para um arquivo temporário."""
    antigos = {"CACHE": main.CACHE, "_internet_ok": main._internet_ok, "_ollama_pronto": main._ollama_pronto}
    env_antigo = {k: os.environ.get(k) for k in (env or {})}
    main.CACHE = cache
    if internet is not None:
        main._internet_ok = lambda: internet
    if ollama is False:
        main._ollama_pronto = lambda: False
    os.environ.update(env or {})
    try:
        yield
    finally:
        for nome, valor in antigos.items():
            setattr(main, nome, valor)
        for k, v in env_antigo.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


# ====================================================================== métricas
def _ids_equivalentes(i: str) -> set:
    i = str(i).strip()
    return {i, i.zfill(3), i.lstrip("0") or "0"} if i.isdigit() else {i}


def _normaliza_id(i: str, validos: set) -> str | None:
    return next((x for x in _ids_equivalentes(i) if x in validos), None)


def _aberta(p: dict, bloco: dict) -> bool:
    """Mesma regra do teste test_cada_parada_esta_aberta_no_dia_e_horario."""
    r = main.base.obter(p["atrativo_id"])
    if r is None:
        return False
    dia = NOMES_DIAS.index(bloco["dia_semana"])
    chegada, saida = para_minutos(p["horario_chegada"]), para_minutos(p["horario_saida"])
    if saida < chegada:
        saida += 24 * 60
    if chegada < 6 * 60:
        chegada, saida = chegada + 24 * 60, saida + 24 * 60
    return main.base.aberto(r, dia, chegada, saida)


def _no_periodo(p: dict, bloco: dict, pedidos: list) -> bool:
    if bloco["periodo"] not in pedidos:
        return False
    info = PERIODOS[bloco["periodo"]]
    chegada, saida = para_minutos(p["horario_chegada"]), para_minutos(p["horario_saida"])
    if saida < chegada:
        saida += 24 * 60
    if chegada < 6 * 60:
        chegada, saida = chegada + 24 * 60, saida + 24 * 60
    return para_minutos(info["inicio"]) <= chegada and saida <= para_minutos(info["fim"]) + TOLERANCIA_MIN


def _interesse_atendido(chave: str, paradas: list) -> bool:
    cats = INTERESSES[chave]["categorias"]
    if cats:
        return any(p["categoria"] in cats for p in paradas)
    for p in paradas:  # 'familia' não tem categoria: confere pelas tags/descrição da planilha
        r = main.base.obter(p["atrativo_id"]) or {}
        if any(t in normalizar(f"{r.get('tags', '')} {r.get('descricao', '')}") for t in FAMILIA):
            return True
    return False


def consistencia(perfil: Perfil, roteiro: dict) -> dict:
    blocos = roteiro["blocos"]
    pares = [(p, b) for b in blocos for p in b["paradas"]]
    paradas = [p for p, _ in pares]
    ids = [p["atrativo_id"] for p in paradas]
    pedidos = [i for i in perfil.interesses if i in INTERESSES]
    atendidos = [i for i in pedidos if _interesse_atendido(i, paradas)]
    m = {
        "total_paradas": len(paradas),
        "paradas_fechadas": [p["nome"] for p, b in pares if not _aberta(p, b)],
        "paradas_fora_periodo": [p["nome"] for p, b in pares if not _no_periodo(p, b, perfil.periodos)],
        "repetidos": sorted({i for i in ids if ids.count(i) > 1}),
        "interesses_pedidos": pedidos, "interesses_atendidos": atendidos,
        "titulo_dia_errado": _cita_outro_dia(roteiro["titulo"], perfil),
    }
    checks = {
        "horario": 1.0 if paradas and not m["paradas_fechadas"] else 0.0,
        "periodos": 1.0 if paradas and not m["paradas_fora_periodo"] else 0.0,
        "sem_repeticao": 0.0 if m["repetidos"] else 1.0,
        "cobertura": len(atendidos) / len(pedidos) if pedidos else None,  # C6: não se aplica
        "titulo": 0.0 if m["titulo_dia_errado"] else 1.0,
    }
    validos = [v for v in checks.values() if v is not None]
    m["checks"] = checks
    m["consistencia_pct"] = round(100 * sum(validos) / len(validos), 1)
    return m


def _ids_em_linhas(texto: str) -> list:
    """Ids no começo das linhas 'id | ...' (formato pedido ao Pesquisador e ao Planejador)."""
    return re.findall(r"^[\s>*\-•#`]*(?:id\s*[:=]?\s*)?(\d{1,4})\s*[|:\-–]", texto or "", flags=re.M | re.I)


_CONECTORES = {"de", "da", "do", "das", "dos", "e", "&", "na", "no"}
_PERMITIDOS = {normalizar(x) for x in [
    "Rio Verde", "Goiás", "Chain of Verification", "Chain-of-Verification", "Google Maps", "Plano B",
    *NOMES_DIAS, *(v["nome"] for v in INTERESSES.values()), *(v["nome"] for v in PERIODOS.values())]}


# Palavras que começam frase ou formam títulos criativos ("Roteiro de Aventura"): não são nome de lugar
_GENERICAS = {normalizar(x) for x in """o a os as um uma sim nao não resposta pergunta verifique visite aproveite confira
    lembre leve roteiro aventura descubra passeio passeios natureza dia dias turistica turistico turismo familia cultura
    sabores noite noturna historia fe rota explore conheca falhou tarde manha especial perfeito incrivel
    tranquilo tranquila divertido divertida cidade centro verificacao combina abre funciona fica e""".split()}


def _nomes_proprios(texto: str) -> list:
    """Sequências de 2+ palavras com inicial maiúscula, dentro da mesma frase (candidatos a nome de lugar).
    Heurística: palavras genéricas de título/início de frase não contam."""
    achados, atual = [], []
    for token in re.findall(r"[\wÀ-ÿ'&-]+|[.!?:;,()\"\[\]]", texto):
        if token[:1].isupper():
            atual.append(token)
        elif atual and token.lower() in _CONECTORES:
            atual.append(token)
        else:  # palavra minúscula ou pontuação encerra a sequência
            achados.append(atual)
            atual = []
    achados.append(atual)
    nomes = []
    for seq in achados:
        while seq and (seq[0].lower() in _CONECTORES or normalizar(seq[0]) in _GENERICAS):
            seq = seq[1:]
        while seq and seq[-1].lower() in _CONECTORES:
            seq = seq[:-1]
        if sum(1 for p in seq if p[:1].isupper() and normalizar(p) not in _GENERICAS) >= 2:
            nomes.append(" ".join(seq))
    return nomes


def _conhecido(nome: str) -> bool:
    n = normalizar(nome).strip(" .")
    if n in _PERMITIDOS or any(n in p or p in n for p in _PERMITIDOS if len(p) > 3):
        return True
    for r in main.base.todos():
        for campo in (r["nome"], r["bairro"], r["endereco"]):
            c = normalizar(campo)
            if c and (n in c or difflib.SequenceMatcher(None, n, c).ratio() >= 0.75):
                return True
    return False


def _horarios(texto: str) -> set:
    minutos = set()
    for h, m in re.findall(r"\b([01]?\d|2[0-4])\s*(?::|h)\s*([0-5]\d)?(?![\d])", texto):
        minutos.add((int(h) * 60 + int(m or 0)) % (24 * 60))
    return minutos


def alucinacao(resposta: dict, inst: Instrumentacao) -> dict:
    """Só faz sentido quando os agentes rodaram (gemini/local). Cache e plano B: None."""
    etapas = {NOMES_AGENTES[e["agente"]]: e["saida"] for e in resposta["etapas"] if e["agente"] in NOMES_AGENTES}
    if len(etapas) < 3:
        return {}
    base_ids = {r["id"] for r in main.base.todos()}
    candidatos = set(inst.candidatos) or base_ids
    fora_cand, fora_base = [], []
    for agente in ("pesquisador", "planejador"):
        for i in _ids_em_linhas(etapas[agente]):
            if _normaliza_id(i, candidatos) is None:
                fora_cand.append(f"{agente}:{i}")
            if _normaliza_id(i, base_ids) is None:
                fora_base.append(f"{agente}:{i}")

    final = _json_no_texto(etapas["verificador"])
    json_valido = bool(final) and all(k in final for k in ("titulo", "resumo", "remover", "verificacoes", "avisos"))
    textos = [str(final.get("titulo", "")), str(final.get("resumo", ""))] + \
             [str(x) for campo in ("verificacoes", "avisos") for x in (final.get(campo) or [])]
    texto = "\n".join(textos)

    # roteiro que o Verificador recebeu (1º agendamento) e roteiro final
    verificado = inst.agendamentos[0] if inst.agendamentos else []
    final_ids = [p["atrativo_id"] for b in resposta["roteiro"]["blocos"] for p in b["paradas"]]
    no_roteiro = set(verificado) | set(final_ids)
    nomes_inventados = [n for n in _nomes_proprios(texto) if not _conhecido(n)]
    citados_fora = []
    nomes_no_roteiro = [normalizar(main.base.obter(i)["nome"]) for i in no_roteiro if main.base.obter(i)]
    for r in main.base.todos():
        nome = normalizar(r["nome"]).strip(" .")
        # "Shopping Rio Verde" dentro de "Buriti Shopping Rio Verde" não conta
        if len(nome) >= 6 and nome in normalizar(texto) and r["id"] not in no_roteiro \
                and not any(nome in n for n in nomes_no_roteiro):
            citados_fora.append(r["nome"])
    permitidos = {para_minutos(x) % 1440 for x in [v["inicio"] for v in PERIODOS.values()] + [v["fim"] for v in PERIODOS.values()]}
    for i in no_roteiro:
        r = main.base.obter(i)
        permitidos |= {para_minutos(r["horario_abertura"]), para_minutos(r["horario_fechamento"]) % 1440}
    for b in resposta["roteiro"]["blocos"]:
        for p in b["paradas"]:
            permitidos |= {para_minutos(p["horario_chegada"]), para_minutos(p["horario_saida"])}
    horarios_inventados = sorted(f"{m // 60:02d}:{m % 60:02d}" for m in _horarios(texto) - permitidos)

    remover = [str(i).strip() for i in (final.get("remover") or []) if str(i).strip()]
    indevidas, inexistentes = [], []
    blocos_por_id = {p["atrativo_id"]: (p, b) for b in resposta["roteiro"]["blocos"] for p in b["paradas"]}
    for i in remover:
        alvo = _normaliza_id(i, set(verificado))
        if alvo is None:
            inexistentes.append(i)
        elif alvo in blocos_por_id and _aberta(*blocos_por_id[alvo]) or alvo not in blocos_por_id:
            # a parada estava aberta (o código garante dia e horário): a remoção não tinha base nos fatos
            indevidas.append(alvo)
    m = {
        "ids_fora_candidatos": fora_cand, "ids_fora_base": fora_base,
        "nomes_inventados": nomes_inventados, "lugares_citados_fora_roteiro": citados_fora,
        "horarios_inventados": horarios_inventados,
        "json_valido": json_valido, "remover_proposto": remover,
        "remocoes_indevidas": indevidas, "remocoes_id_inexistente": inexistentes,
        "titulo_bruto": str(final.get("titulo", "")),
    }
    m["total"] = (len(fora_cand) + len(nomes_inventados) + len(citados_fora) + len(horarios_inventados)
                  + (0 if json_valido else 1) + len(indevidas) + len(inexistentes))
    return m


# ====================================================================== execução
def executar(cenario: str, modo: str, fase: str, condicao: str = "", variante: str = "padrao",
             esperado: str | None = None, repeticao: int = 1, **cond) -> dict:
    perfil = Perfil(**CENARIOS[cenario]["perfil"], modo=modo)
    with Instrumentacao() as inst, condicoes(**cond):
        inicio = time.perf_counter()
        erro = ""
        try:
            with _silencio():
                resposta = main.gerar_roteiro(perfil).model_dump()
        except Exception as e:  # o endpoint não deveria falhar, mas o protocolo não pode parar
            resposta, erro = None, repr(e)
        tempo = round(time.perf_counter() - inicio, 2)
        modelo, max_tokens = main._modelo_local(), os.getenv("OLLAMA_MAX_TOKENS", "500")  # ainda com o env da variante
    obtido = resposta["modo"] if resposta else "erro"
    esperado = esperado or modo
    exec_ = {
        "fase": fase, "variante": variante, "cenario": cenario, "repeticao": repeticao, "modo_pedido": modo,
        "condicao": condicao, "modo_esperado": esperado, "modo_obtido": obtido, "ok": obtido == esperado,
        "tempo_s": tempo, "erro": erro, "ollama_model": modelo, "ollama_max_tokens": max_tokens,
        "agentes": inst.agentes, "candidatos": inst.candidatos, "agendamentos": inst.agendamentos,
        "resposta": resposta,
    }
    if resposta:
        exec_["consistencia"] = consistencia(perfil, resposta["roteiro"])
        exec_["alucinacao"] = alucinacao(resposta, inst) if obtido in ("gemini", "local") else {}
        exec_["erros_etapas"] = [e["saida"][:300] for e in resposta["etapas"] if e["agente"].startswith("Erro")]
    simbolo = "ok " if exec_["ok"] else "!! "
    extra = f" consist={exec_.get('consistencia', {}).get('consistencia_pct')}%"
    if exec_.get("alucinacao"):
        extra += f" aluc={exec_['alucinacao']['total']} json={'sim' if exec_['alucinacao']['json_valido'] else 'NAO'}"
    print(f"  {simbolo}{fase:12} {variante:15} {cenario} {modo:8} {condicao:28} -> {obtido:8} {tempo:7.2f}s{extra}",
          flush=True)
    return exec_


def protocolo(modos: list, repeticoes: int, contingencia: bool, experimento: bool, pasta_tmp: Path) -> list:
    execucoes = []
    gemini_ok = bool(os.getenv("GEMINI_API_KEY"))

    print("\n== Fase 1: modos isolados", flush=True)
    for modo in modos:
        if modo == "gemini" and not gemini_ok:
            print("  -- gemini pulado: GEMINI_API_KEY vazia no .env", flush=True)
            continue
        if modo == "local":
            if not main._ollama_pronto():
                print(f"  -- local pulado: Ollama/modelo {main._modelo_local()} indisponível", flush=True)
                continue
            print(f"  aquecimento do Ollama: {aquecer_ollama()} s", flush=True)
        for rep in range(1, repeticoes + 1):
            for c in CENARIOS:
                execucoes.append(executar(c, modo, "isolado", repeticao=rep,
                                          cache=pasta_tmp / f"cache_isolado_{modo}.json"))

    if contingencia:
        print("\n== Fase 2: contingência (modo agentes)", flush=True)
        if main._ollama_pronto():
            aquecer_ollama()
        for c in CENARIOS_CONTINGENCIA:
            cache = pasta_tmp / f"cache_contingencia_{c}.json"
            cache.unlink(missing_ok=True)
            # 1. com internet: Gemini responde e grava no cache
            e = executar(c, "agentes", "contingencia", "1_com_internet", esperado="gemini" if gemini_ok else "local",
                         cache=cache)
            e["cache_gravado"] = cache.exists() and main._chave(Perfil(**CENARIOS[c]["perfil"])) in json.loads(cache.read_text("utf-8"))
            if not gemini_ok:
                e["observacao"] = "sem GEMINI_API_KEY: o sistema pula o Gemini direto (esperado = local)"
            execucoes.append(e)
            # 2. sem internet, cache preenchido: responde pelo cache
            execucoes.append(executar(c, "agentes", "contingencia", "2_sem_internet_com_cache", esperado="cache",
                                      cache=cache, internet=False))
            # 3. sem internet, sem cache: IA local
            vazio = pasta_tmp / f"cache_vazio_{c}.json"
            vazio.unlink(missing_ok=True)
            execucoes.append(executar(c, "agentes", "contingencia", "3_sem_internet_sem_cache", esperado="local",
                                      cache=vazio, internet=False))
            vazio.unlink(missing_ok=True)
            # 4. sem internet, sem cache e sem Ollama: plano B
            execucoes.append(executar(c, "agentes", "contingencia", "4_sem_internet_sem_ollama", esperado="offline",
                                      cache=vazio, internet=False, ollama=False))

    if experimento:
        # Intercalado: em cada cenário roda todas as variantes, em ordem rotativa. Assim o aquecimento do
        # notebook (throttling térmico) e a ordem de execução afetam todas as variantes por igual.
        print("\n== Fase 3: experimento de latência do modo local (intercalado)", flush=True)
        instalados = _modelos_ollama()
        ativas = {}
        for nome, env in VARIANTES_LATENCIA.items():
            modelo = env.get("OLLAMA_MODEL", main._modelo_local())
            if modelo in instalados or modelo + ":latest" in instalados:
                ativas[nome] = env
            else:
                print(f"  -- variante {nome} pulada: modelo {modelo} não instalado (ollama pull {modelo})", flush=True)
        nomes = list(ativas)
        for rep in range(1, repeticoes + 1):
            for n_c, c in enumerate(CENARIOS):
                giro = (n_c + rep) % len(nomes)
                for nome in nomes[giro:] + nomes[:giro]:
                    with condicoes(cache=pasta_tmp / "cache_exp.json", env=ativas[nome]):
                        aquecer_ollama()  # garante o modelo da variante na memória, fora da cronometragem
                    execucoes.append(executar(c, "local", "latencia", variante=nome, repeticao=rep,
                                              cache=pasta_tmp / "cache_exp.json", env=ativas[nome]))
    return execucoes


# ====================================================================== saídas
CAMPOS_CSV = ["maquina", "commit", "fase", "variante", "cenario", "repeticao", "modo_pedido", "condicao",
              "modo_esperado", "modo_obtido", "ok", "tempo_s", "ollama_model", "ollama_max_tokens",
              "t_pesquisador_s", "t_planejador_s", "t_verificador_s", "tokens_prompt", "tokens_saida",
              "total_paradas", "check_horario", "check_periodos", "check_sem_repeticao", "check_cobertura",
              "check_titulo", "consistencia_pct", "aluc_ids_fora_candidatos", "aluc_ids_fora_base",
              "aluc_nomes_inventados", "aluc_lugares_fora_roteiro", "aluc_horarios_inventados", "json_valido",
              "remocoes_indevidas", "remocoes_id_inexistente", "alucinacoes_total", "cache_gravado"]


def linha_csv(e: dict, amb: dict) -> dict:
    cons, aluc = e.get("consistencia", {}), e.get("alucinacao") or {}
    tempos = {a["papel"].split()[0].lower(): a for a in e["agentes"]}
    soma = lambda chave: sum(a[chave] for a in e["agentes"] if a.get(chave)) if any(a.get(chave) for a in e["agentes"]) else ""
    vazio = lambda v: "" if v is None else v
    return {
        "maquina": amb["maquina"], "commit": amb["commit"], **{k: e[k] for k in (
            "fase", "variante", "cenario", "repeticao", "modo_pedido", "condicao", "modo_esperado", "modo_obtido",
            "ok", "tempo_s", "ollama_model", "ollama_max_tokens")},
        "t_pesquisador_s": tempos.get("pesquisador", {}).get("tempo_s", ""),
        "t_planejador_s": tempos.get("planejador", {}).get("tempo_s", ""),
        "t_verificador_s": tempos.get("verificador", {}).get("tempo_s", ""),
        "tokens_prompt": soma("tokens_prompt"), "tokens_saida": soma("tokens_saida"),
        "total_paradas": cons.get("total_paradas", ""),
        **{f"check_{k}": vazio(v) for k, v in cons.get("checks", {}).items()},
        "consistencia_pct": cons.get("consistencia_pct", ""),
        "aluc_ids_fora_candidatos": len(aluc["ids_fora_candidatos"]) if aluc else "",
        "aluc_ids_fora_base": len(aluc["ids_fora_base"]) if aluc else "",
        "aluc_nomes_inventados": len(aluc["nomes_inventados"]) if aluc else "",
        "aluc_lugares_fora_roteiro": len(aluc["lugares_citados_fora_roteiro"]) if aluc else "",
        "aluc_horarios_inventados": len(aluc["horarios_inventados"]) if aluc else "",
        "json_valido": aluc.get("json_valido", "") if aluc else "",
        "remocoes_indevidas": len(aluc["remocoes_indevidas"]) if aluc else "",
        "remocoes_id_inexistente": len(aluc["remocoes_id_inexistente"]) if aluc else "",
        "alucinacoes_total": aluc.get("total", "") if aluc else "",
        "cache_gravado": e.get("cache_gravado", ""),
    }


def _estat(valores: list) -> dict:
    if not valores:
        return {}
    return {"n": len(valores), "media": round(statistics.mean(valores), 2), "mediana": round(statistics.median(valores), 2),
            "min": round(min(valores), 2), "max": round(max(valores), 2)}


def agregar(execs: list) -> dict:
    """Estatísticas de um grupo de execuções (apenas as que rodaram no modo esperado)."""
    validas = [e for e in execs if e["ok"]]
    aluc = [e["alucinacao"] for e in validas if e.get("alucinacao")]
    agentes_t = {}
    for e in validas:
        for a in e["agentes"]:
            agentes_t.setdefault(a["papel"].split()[0].lower(), []).append(a["tempo_s"])
    tokens = [sum(a["tokens_prompt"] or 0 for a in e["agentes"]) for e in validas if e["agentes"]]
    return {
        "execucoes": len(execs), "no_modo_esperado": len(validas),
        "tempo": _estat([e["tempo_s"] for e in validas]),
        "consistencia_media": round(statistics.mean(e["consistencia"]["consistencia_pct"] for e in validas), 1) if validas else None,
        "paradas_media": round(statistics.mean(e["consistencia"]["total_paradas"] for e in validas), 1) if validas else None,
        "alucinacoes_total": sum(a["total"] for a in aluc) if aluc else None,
        "alucinacoes_media": round(statistics.mean(a["total"] for a in aluc), 2) if aluc else None,
        "ids_fora_candidatos": sum(len(a["ids_fora_candidatos"]) for a in aluc) if aluc else None,
        "json_valido_pct": round(100 * sum(a["json_valido"] for a in aluc) / len(aluc), 1) if aluc else None,
        "remocoes_indevidas": sum(len(a["remocoes_indevidas"]) for a in aluc) if aluc else None,
        "tempo_por_agente": {k: _estat(v) for k, v in agentes_t.items()},
        "tokens_prompt_media": round(statistics.mean(tokens)) if any(tokens) else None,
    }


def resumos(execucoes: list) -> dict:
    grupos = {
        "Gemini": [e for e in execucoes if e["fase"] == "isolado" and e["modo_pedido"] == "gemini"],
        "Llama local": [e for e in execucoes if e["fase"] == "isolado" and e["modo_pedido"] == "local"],
        "Cache": [e for e in execucoes if e["condicao"] == "2_sem_internet_com_cache"],
        "Plano B": [e for e in execucoes if e["fase"] == "isolado" and e["modo_pedido"] == "offline"],
    }
    variantes = {}
    for e in execucoes:
        if e["fase"] == "latencia":
            variantes.setdefault(e["variante"], []).append(e)
    ordem = sorted(variantes, key=lambda v: list(VARIANTES_LATENCIA).index(v) if v in VARIANTES_LATENCIA else 99)
    return {"por_modo": {k: agregar(v) for k, v in grupos.items() if v},
            "latencia": {k: agregar(variantes[k]) for k in ordem}}


def _fmt(v, sufixo=""):
    return "—" if v is None or v == "" else f"{v}{sufixo}"


def relatorio(amb: dict, execucoes: list, res: dict, aud: dict) -> str:
    L = [f"# Relatório de avaliação — {amb['maquina']}", "",
         f"Gerado em {amb['data']} pelo protocolo `scripts/avaliar_qualidade.py` v{amb['versao_protocolo']} "
         f"(commit `{amb['commit']}`{', com alterações locais' if amb['alteracoes_locais'] else ''}).", "",
         "## 1. Especificações da máquina", "", "| Item | Valor |", "|---|---|"]
    for k, nome in [("so", "Sistema"), ("cpu", "CPU"), ("nucleos_cpu", "Núcleos"), ("ram_gb", "RAM (GB)"), ("gpu", "GPU"),
                    ("python", "Python"), ("ollama_versao", "Ollama"), ("OLLAMA_MODEL", "OLLAMA_MODEL"),
                    ("OLLAMA_MAX_TOKENS", "OLLAMA_MAX_TOKENS"), ("GEMINI_MODEL", "GEMINI_MODEL"),
                    ("GEMINI_RACIOCINIO", "GEMINI_RACIOCINIO"), ("gemini_configurado", "Chave do Gemini configurada")]:
        L.append(f"| {nome} | {_fmt(amb.get(k))} |")

    L += ["", "## 2. Cenários do protocolo", "", "| Cenário | Descrição | Perfil |", "|---|---|---|"]
    for c, info in CENARIOS.items():
        L.append(f"| {c} | {info['descricao']} | `{json.dumps(info['perfil'], ensure_ascii=False)}` |")

    L += ["", "## 3. Comparativo Gemini × Llama local × Cache × Plano B", "",
          "| Modo | Execuções (no modo esperado) | Tempo médio (s) | Mediana (s) | Mín (s) | Máx (s) | Consistência média | "
          "Paradas/roteiro | Alucinações (total / média) | JSON válido (CoVe) |", "|---|---|---|---|---|---|---|---|---|---|"]
    for modo in ("Gemini", "Llama local", "Cache", "Plano B"):
        a = res["por_modo"].get(modo)
        if not a:
            L.append(f"| {modo} | não executado | — | — | — | — | — | — | — | — |")
            continue
        t = a["tempo"]
        aluc = "não se aplica (sem LLM)" if a["alucinacoes_total"] is None else f"{a['alucinacoes_total']} / {a['alucinacoes_media']}"
        L.append(f"| {modo} | {a['execucoes']} ({a['no_modo_esperado']}) | {_fmt(t.get('media'))} | {_fmt(t.get('mediana'))} | "
                 f"{_fmt(t.get('min'))} | {_fmt(t.get('max'))} | {_fmt(a['consistencia_media'], '%')} | {_fmt(a['paradas_media'])} | "
                 f"{aluc} | {_fmt(a['json_valido_pct'], '%')} |")
    if "Gemini" not in res["por_modo"]:
        L += ["", "> **Gemini não executado nesta máquina** (sem `GEMINI_API_KEY` no `.env`). "
                  "Preencha a chave e rode o script de novo para completar a coluna."]

    L += ["", "### 3.1 Tempo (s) e consistência por cenário", "",
          "| Cenário | " + " | ".join(f"{m} tempo | {m} consist." for m in ("Gemini", "Llama local", "Plano B")) + " |",
          "|---|" + "---|" * 6]
    for c in CENARIOS:
        celulas = []
        for m in ("gemini", "local", "offline"):
            es = [e for e in execucoes if e["fase"] == "isolado" and e["modo_pedido"] == m and e["cenario"] == c and e["ok"]]
            celulas += [_fmt(round(statistics.mean(e["tempo_s"] for e in es), 2)) if es else "—",
                        _fmt(round(statistics.mean(e["consistencia"]["consistencia_pct"] for e in es), 1), "%") if es else "—"]
        L.append(f"| {c} | " + " | ".join(celulas) + " |")

    falhas = [e for e in execucoes if not e["ok"] and e["fase"] == "isolado"]
    if falhas:
        L += ["", "**Execuções que caíram em outro modo:** " + "; ".join(
            f"{e['cenario']} {e['modo_pedido']}→{e['modo_obtido']}" for e in falhas)]

    L += ["", "### 3.2 Tempo por agente (média em segundos)", "",
          "| Modo | Pesquisador | Planejador | Verificador | Tokens de prompt por roteiro |", "|---|---|---|---|---|"]
    for modo in ("Gemini", "Llama local"):
        a = res["por_modo"].get(modo)
        if a:
            ta = a["tempo_por_agente"]
            L.append(f"| {modo} | " + " | ".join(_fmt(ta.get(k, {}).get("media")) for k in ("pesquisador", "planejador", "verificador"))
                     + f" | {_fmt(a['tokens_prompt_media'])} |")

    L += ["", "### 3.3 Detalhe das checagens", "",
          "| Modo | Cenário | Horário | Períodos | Sem repetição | Cobertura interesses | Título | Observações |",
          "|---|---|---|---|---|---|---|---|"]
    for e in execucoes:
        if e["fase"] != "isolado" or not e.get("consistencia"):
            continue
        ch, cons, aluc = e["consistencia"]["checks"], e["consistencia"], e.get("alucinacao") or {}
        obs = []
        if cons["paradas_fechadas"]:
            obs.append("fechadas: " + ", ".join(cons["paradas_fechadas"]))
        if cons["paradas_fora_periodo"]:
            obs.append("fora do período: " + ", ".join(cons["paradas_fora_periodo"]))
        faltou = set(cons["interesses_pedidos"]) - set(cons["interesses_atendidos"])
        if faltou:
            obs.append("sem: " + ", ".join(sorted(faltou)))
        for chave, rotulo in (("ids_fora_candidatos", "ids fora"), ("nomes_inventados", "nomes?"),
                              ("lugares_citados_fora_roteiro", "cita fora do roteiro"), ("horarios_inventados", "horários?"),
                              ("remocoes_indevidas", "remoção indevida")):
            if aluc.get(chave):
                obs.append(f"{rotulo}: {', '.join(map(str, aluc[chave]))}")
        if aluc and not aluc["json_valido"]:
            obs.append("JSON inválido")
        sim = lambda v: "—" if v is None else ("✔" if v == 1 else "✘" if v == 0 else f"{v:.0%}")
        L.append(f"| {e['modo_obtido']} | {e['cenario']} | {sim(ch['horario'])} | {sim(ch['periodos'])} | "
                 f"{sim(ch['sem_repeticao'])} | {sim(ch['cobertura'])} | {sim(ch['titulo'])} | {'; '.join(obs) or '—'} |")

    cont = [e for e in execucoes if e["fase"] == "contingencia"]
    if cont:
        L += ["", "## 4. Teste de contingência (modo automático `agentes`)", "",
              "| Cenário | Condição | Esperado | Obtido | Resultado | Tempo (s) | Observação |", "|---|---|---|---|---|---|---|"]
        for e in cont:
            obs = e.get("observacao", "")
            if e["condicao"] == "1_com_internet":
                obs = (obs + "; " if obs else "") + f"cache gravado: {'sim' if e.get('cache_gravado') else 'não'}"
            L.append(f"| {e['cenario']} | {e['condicao']} | {e['modo_esperado']} | {e['modo_obtido']} | "
                     f"{'✔' if e['ok'] else '✘'} | {e['tempo_s']} | {obs or '—'} |")

    if res["latencia"]:
        base_t = res["latencia"].get("padrao", {}).get("tempo", {}).get("media")
        L += ["", "## 5. Experimento de latência do modo local (antes × depois)", "",
              "Mesmos 6 cenários, execução intercalada (todas as variantes em cada cenário, ordem rotativa), modelo aquecido antes de cronometrar.", "",
              "| Variante | Modelo | Max tokens | No modo esperado | Tempo médio (s) | Máx (s) | Δ vs padrão | Pesq. | Plan. | Verif. | "
              "Consistência | Alucinações (média) | JSON válido |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for nome, a in res["latencia"].items():
            amostra = next(e for e in execucoes if e["fase"] == "latencia" and e["variante"] == nome)
            t, ta = a["tempo"], a["tempo_por_agente"]
            delta = f"{100 * (t['media'] - base_t) / base_t:+.0f}%" if base_t and t else "—"
            L.append(f"| {nome} | {amostra['ollama_model']} | {amostra['ollama_max_tokens']} | {a['no_modo_esperado']}/{a['execucoes']} | "
                     f"{_fmt(t.get('media'))} | {_fmt(t.get('max'))} | {delta} | "
                     + " | ".join(_fmt(ta.get(k, {}).get("media")) for k in ("pesquisador", "planejador", "verificador"))
                     + f" | {_fmt(a['consistencia_media'], '%')} | {_fmt(a['alucinacoes_media'])} | {_fmt(a['json_valido_pct'], '%')} |")
        L += ["", recomendacao_latencia(res["latencia"])]

    L += ["", "## 6. Auditoria da base `atrativos.csv`", "",
          f"- **Atrativos válidos:** {aud['total_atrativos']} de {aud['total_linhas']} linhas; "
          f"**incompletos:** {len(aud['incompletos'])}.",
          f"- **Achados por gravidade:** {aud['resumo_por_gravidade']}.",
          f"- **Categorias:** {', '.join(f'{k} ({v})' for k, v in aud['categorias'].items())}.", "",
          "| Gravidade | Tipo | Achado |", "|---|---|---|"]
    for a in aud["achados"]:
        if a["gravidade"] in ("alta", "media", "info"):
            L.append(f"| {a['gravidade']} | {a['tipo']} | {a['mensagem']} |")
    baixas = {}
    for a in aud["achados"]:
        if a["gravidade"] == "baixa":
            baixas[a["tipo"]] = baixas.get(a["tipo"], 0) + 1
    if baixas:
        L += ["", "Achados de gravidade baixa (resumo): " + ", ".join(f"{k}: {v}" for k, v in baixas.items())
              + ". Lista completa: `python scripts/auditar_base.py`."]
    return "\n".join(L) + "\n"


def recomendacao_latencia(lat: dict) -> str:
    padrao = lat.get("padrao")
    if not padrao or not padrao["tempo"]:
        return ""
    melhores = []
    for nome, a in lat.items():
        if nome == "padrao" or not a["tempo"] or a["no_modo_esperado"] < padrao["no_modo_esperado"]:
            continue
        pior_consist = (a["consistencia_media"] or 0) < (padrao["consistencia_media"] or 0) - 0.5
        pior_aluc = (a["alucinacoes_media"] or 0) > (padrao["alucinacoes_media"] or 0) + 0.5
        pior_json = (a["json_valido_pct"] or 0) < (padrao["json_valido_pct"] or 0)
        if a["tempo"]["media"] < padrao["tempo"]["media"] * 0.9 and not (pior_consist or pior_aluc or pior_json):
            melhores.append((a["tempo"]["media"], nome))
    if not melhores:
        return ("**Conclusão automática:** nenhuma variante ficou ≥10% mais rápida sem piorar consistência, "
                "alucinação ou JSON válido. Manter a configuração padrão.")
    tempo, nome = min(melhores)
    return (f"**Conclusão automática:** a variante `{nome}` reduziu o tempo médio de {padrao['tempo']['media']} s "
            f"para {tempo} s sem piorar consistência, alucinação nem JSON válido.")


def _maquina_padrao() -> str:
    """Nome do computador (o hostname pode vir como IP no macOS)."""
    if platform.system() == "Darwin":
        return _cmd("scutil", "--get", "ComputerName") or platform.node()
    return os.getenv("COMPUTERNAME") or platform.node().split(".")[0]


def _nome_maquina(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalizar(texto)).strip("-") or "maquina"


def main_cli():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--maquina", default=_maquina_padrao(), help="nome usado nos arquivos de saída")
    parser.add_argument("--modos", default="gemini,local,offline", help="modos isolados (gemini,local,offline)")
    parser.add_argument("--repeticoes", type=int, default=2, help="repetições de cada cenário por modo")
    parser.add_argument("--sem-contingencia", action="store_true", help="pula o teste de contingência")
    parser.add_argument("--experimento", action="store_true", help="roda o experimento de latência do modo local")
    parser.add_argument("--anexar", action="store_true",
                        help="mantém do arquivo anterior as fases que não foram rodadas agora (ex.: só --experimento)")
    parser.add_argument("--recalcular", action="store_true",
                        help="não roda nada: recalcula métricas e relatório a partir do resultados_<maquina>.json")
    args = parser.parse_args()
    maquina = _nome_maquina(args.maquina)
    arq_json = SAIDA / f"resultados_{maquina}.json"
    if args.recalcular:
        anterior = json.loads(arq_json.read_text(encoding="utf-8"))
        execucoes = [recalcular(e) for e in anterior["execucoes"]]
        salvar(maquina, anterior["ambiente"], execucoes, auditar())
        return

    SAIDA.mkdir(parents=True, exist_ok=True)
    amb = ambiente(maquina)
    print(f"Máquina: {maquina} | {amb['so']} | {amb['cpu']} | {amb['ram_gb']} GB | GPU: {amb['gpu']}")
    print(f"Commit {amb['commit']} | Gemini configurado: {amb['gemini_configurado']} | "
          f"Ollama: {amb['OLLAMA_MODEL']} pronto={amb['ollama_pronto']} | modelos: {amb['modelos_ollama']}")

    aud = auditar()
    with tempfile.TemporaryDirectory(prefix="descubra_avaliacao_") as tmp:
        execucoes = protocolo([m.strip() for m in args.modos.split(",") if m.strip()], args.repeticoes,
                              not args.sem_contingencia, args.experimento, Path(tmp))
    if args.anexar and arq_json.exists():
        novas = {e["fase"] for e in execucoes}
        antigas = [e for e in json.loads(arq_json.read_text(encoding="utf-8"))["execucoes"] if e["fase"] not in novas]
        execucoes = [recalcular(e) for e in antigas] + execucoes
    salvar(maquina, amb, execucoes, aud)


def recalcular(e: dict) -> dict:
    """Refaz as métricas de uma execução já gravada (útil quando o cálculo das métricas melhora)."""
    if e["fase"] == "latencia" and e["variante"] in VARIANTES_LATENCIA:  # rodadas antigas gravavam o modelo padrão
        env = VARIANTES_LATENCIA[e["variante"]]
        e["ollama_model"] = env.get("OLLAMA_MODEL", e["ollama_model"])
        e["ollama_max_tokens"] = env.get("OLLAMA_MAX_TOKENS", e["ollama_max_tokens"])
    if e.get("resposta"):
        perfil = Perfil(**CENARIOS[e["cenario"]]["perfil"], modo=e["modo_pedido"])
        inst = Instrumentacao()
        inst.candidatos, inst.agendamentos = e.get("candidatos", []), e.get("agendamentos", [])
        e["consistencia"] = consistencia(perfil, e["resposta"]["roteiro"])
        e["alucinacao"] = alucinacao(e["resposta"], inst) if e["modo_obtido"] in ("gemini", "local") else {}
    return e


def salvar(maquina: str, amb: dict, execucoes: list, aud: dict):
    res = resumos(execucoes)
    arq_json = SAIDA / f"resultados_{maquina}.json"
    arq_json.write_text(json.dumps({"ambiente": amb, "cenarios": CENARIOS, "resumo": res, "auditoria": aud,
                                    "execucoes": execucoes}, ensure_ascii=False, indent=2, default=list), encoding="utf-8")
    arq_csv = SAIDA / f"resumo_{maquina}.csv"
    with open(arq_csv, "w", newline="", encoding="utf-8-sig") as f:  # utf-8-sig: abre certo no Excel
        w = csv.DictWriter(f, fieldnames=CAMPOS_CSV)
        w.writeheader()
        w.writerows(linha_csv(e, amb) for e in execucoes)
    arq_md = SAIDA / f"relatorio_{maquina}.md"
    texto = relatorio(amb, execucoes, res, aud)
    notas = SAIDA / f"notas_{maquina}.md"  # análise escrita à mão: entra no fim do relatório e sobrevive às novas rodadas
    if notas.exists():
        texto += "\n" + notas.read_text(encoding="utf-8")
    arq_md.write_text(texto, encoding="utf-8")
    print(f"\nArquivos gerados:\n  {arq_json}\n  {arq_csv}\n  {arq_md}")


if __name__ == "__main__":
    main_cli()
