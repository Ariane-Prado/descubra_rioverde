"""Modelos de dados (entrada e saída da API)."""
from typing import List, Optional

from pydantic import BaseModel, Field

# Interesses que aparecem como blocos no formulário.
# categorias = valores aceitos na coluna "categoria" da planilha; termos = palavras usadas na busca.
INTERESSES = {
    "gastronomia": {"nome": "Gastronomia", "categorias": ["gastronomia"], "termos": "gastronomia restaurante comida almoço jantar culinária típica regional goiana italiana japonesa mexicana portuguesa árabe frutos do mar hambúrguer hamburgueria pizza pizzaria churrasco pastel pastelaria vinho adega wine bar"},
    "barzinho": {"nome": "Barzinho e violão", "categorias": ["barzinho"], "termos": "bar barzinho música ao vivo violão happy hour"},
    "pesca": {"nome": "Pesca", "categorias": ["pesca"], "termos": "pesca pesque-pague pesqueiro rio peixe"},
    "cachoeiras": {"nome": "Cachoeiras", "categorias": ["cachoeiras"], "termos": "cachoeira banho trilha natureza"},
    "parques": {"nome": "Parques e lagos", "categorias": ["parques"], "termos": "parque lago caminhada ar livre piquenique pôr do sol"},
    "historia": {"nome": "História e fé", "categorias": ["historia"], "termos": "igreja patrimônio histórico tombado museu casarão"},
    "cultura": {"nome": "Cultura e artes", "categorias": ["cultura", "danca", "leitura"], "termos": "cultura teatro espetáculo dança leitura biblioteca livraria arte exposição"},
    "cafes": {"nome": "Cafés e doces", "categorias": ["cafes"], "termos": "café doce sorvete sorveteria confeitaria"},
    "compras": {"nome": "Compras", "categorias": ["compras"], "termos": "shopping loja feira artesanato compras"},
    "esporte": {"nome": "Esporte", "categorias": ["esporte"], "termos": "esporte clube quadra estádio arena beach tennis futevôlei society futebol ginásio"},
    "familia": {"nome": "Passeio em família", "categorias": [], "termos": "família crianças parquinho brinquedo"},
    "vida_noturna": {"nome": "Vida noturna", "categorias": ["vida_noturna"], "termos": "balada boate festa noite dançar"},
}

# Subtipos opcionais quando o visitante marca "Gastronomia".
TIPOS_GASTRONOMIA = {
    "caseira": {"nome": "Caseira / Goiana", "termos": "comida caseira comida goiana jantinha espetinho buffet"},
    "churrasco": {"nome": "Churrasco", "termos": "churrascaria churrasco picanha parrilla steakhouse carne"},
    "hamburguer": {"nome": "Hambúrguer", "termos": "hambúrguer hamburgueria burger artesanal smash"},
    "pizza": {"nome": "Pizza", "termos": "pizza pizzaria forneria rodízio"},
    "japonesa": {"nome": "Japonesa", "termos": "japonesa sushi temaki sashimi oriental"},
    "mexicana": {"nome": "Mexicana", "termos": "mexicana tex-mex tacos burritos nachos"},
    "italiana": {"nome": "Italiana / Massas", "termos": "italiana massas cantina risotto"},
    "portuguesa": {"nome": "Portuguesa", "termos": "portuguesa bacalhau"},
    "pastelaria": {"nome": "Pastelaria", "termos": "pastel pastelaria"},
    "peixes": {"nome": "Peixes / Frutos do mar", "termos": "peixe frutos do mar peixaria"},
    "arabe": {"nome": "Árabe", "termos": "árabe esfiha esfiharia"},
}

PERIODOS = {
    "manha": {"nome": "Manhã", "inicio": "08:00", "fim": "13:00", "faixa": "a partir das 08h"},
    "tarde": {"nome": "Tarde", "inicio": "13:00", "fim": "18:00", "faixa": "13h às 18h"},
    "noite": {"nome": "Noite", "inicio": "19:00", "fim": "25:00", "faixa": "a partir das 19h"},
}

DIAS_SEMANA = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
NOMES_DIAS = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]


class Perfil(BaseModel):
    """Escolhas feitas pelo visitante no formulário."""

    interesses: List[str] = Field(default_factory=list, description="Ids dos blocos escolhidos, ex.: pesca, cachoeiras")
    tipos_gastronomia: List[str] = Field(default_factory=list, description="Subtipos de gastronomia escolhidos, ex.: japonesa, pizza")
    outro: str = Field("", description="Texto do bloco 'Outro'")
    dias: int = Field(1, ge=1, le=3)
    dia_semana: str = Field("sex", description="seg | ter | qua | qui | sex | sab | dom")
    periodos: List[str] = Field(default_factory=lambda: ["manha", "tarde"], description="manha | tarde | noite")
    observacoes: str = Field("", description="Pedido especial, texto livre")
    modo: str = Field("agentes", description="agentes = automático (IA local -> Gemini -> regras) | local | gemini | offline")


class Parada(BaseModel):
    ordem: int = 0
    atrativo_id: str
    nome: str = ""
    categoria: str = ""
    categoria_nome: str = ""
    descricao: str = ""
    endereco: str = ""
    bairro: str = ""
    horario_chegada: str = ""
    horario_saida: str = ""
    duracao_min: int = 0
    deslocamento_min: int = 0
    deslocamento_texto: str = ""
    refeicao: str = ""
    acesso: str = ""          # "carro" quando marcado na planilha
    acesso_texto: str = ""
    motivo: str = ""
    nota_google: Optional[float] = None
    total_avaliacoes: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    utilidade: dict = Field(default_factory=dict, description="Nota da função de utilidade e de cada critério")
    alternativas: List[dict] = Field(default_factory=list, description="Até 2 opções da mesma categoria para trocar no lugar")


class Bloco(BaseModel):
    dia: int
    dia_semana: str
    periodo: str
    periodo_nome: str
    faixa: str
    paradas: List[Parada] = Field(default_factory=list)


class Roteiro(BaseModel):
    titulo: str
    resumo: str
    blocos: List[Bloco] = Field(default_factory=list)
    total_paradas: int = 0
    paradas_com_carro: int = 0
    verificacoes: List[str] = Field(default_factory=list)
    avisos: List[str] = Field(default_factory=list)
    alertas_topo: List[dict] = Field(default_factory=list, description="Alertas prioritários no topo com períodos sugeridos")
    sugestao_lacuna: Optional[dict] = Field(default=None, description="Sugestão de atividade antes da 1ª parada quando ela abre mais tarde")


class Etapa(BaseModel):
    agente: str
    saida: str


class RespostaRoteiro(BaseModel):
    modo: str
    roteiro: Roteiro
    etapas: List[Etapa] = Field(default_factory=list)
