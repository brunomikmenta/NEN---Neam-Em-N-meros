"""Normalização semântica de textos livres do banco do NEAM.

O sistema de inscrição aceita texto livre, então o mesmo bairro aparece como
"Rocinha", "rocinha ", "ROCINHA - RJ", "Roçinha"… Aqui tudo é reduzido a uma
chave (sem acento, minúsculas, espaços únicos) e depois agrupado por regras.
"""
from __future__ import annotations

import re
import unicodedata

NAO_INFORMADO = "Não informado"


def chave(texto: str | None) -> str:
    """'  Gávea - RJ ' -> 'gavea - rj'"""
    if not texto:
        return ""
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\s+", " ", t.lower()).strip(" .,;-_/")
    return t


def _primeira_regra(k: str, regras: list[tuple[str, str]]) -> str | None:
    for padrao, rotulo in regras:
        if re.search(padrao, k):
            return rotulo
    return None


# --------------------------------------------------------------------------- bairros

# Regras por "contém": comunidades e sub-localidades que pertencem ao mesmo território.
_REGRAS_BAIRRO: list[tuple[str, str]] = [
    (r"rocinha|estrada da gavea|rua um|valao|cachopa|vila verde|roupa suja", "Rocinha"),
    (r"vidigal", "Vidigal"),
    (r"muzema", "Muzema"),
    (r"rio das pedras", "Rio das Pedras"),
    (r"tijuquinha", "Tijuquinha"),
    (r"itanh?a", "Itanhangá"),
    (r"cidade de deus", "Cidade de Deus"),
    (r"gardenia", "Gardênia Azul"),
    (r"freguesia", "Freguesia (Jacarepaguá)"),
    (r"^anil", "Anil"),
    (r"pechincha", "Pechincha"),
    (r"taquara", "Taquara"),
    (r"curicica", "Curicica"),
    (r"vargem pequena", "Vargem Pequena"),
    (r"vargem grande", "Vargem Grande"),
    (r"recreio", "Recreio dos Bandeirantes"),
    (r"barra da tijuca|^barra$", "Barra da Tijuca"),
    (r"jacarepagua", "Jacarepaguá"),
    (r"sao conrado", "São Conrado"),
    (r"^gavea", "Gávea"),
    (r"jardim botanico", "Jardim Botânico"),
    (r"^lagoa|rodrigo de freitas", "Lagoa"),
    (r"copacabana", "Copacabana"),
    (r"ipanema", "Ipanema"),
    (r"leblon", "Leblon"),
    (r"^leme", "Leme"),
    (r"botafogo", "Botafogo"),
    (r"humaita", "Humaitá"),
    (r"^urca", "Urca"),
    (r"laranjeiras", "Laranjeiras"),
    (r"flamengo", "Flamengo"),
    (r"catete", "Catete"),
    (r"^gloria", "Glória"),
    (r"santa teresa", "Santa Teresa"),
    (r"^centro", "Centro"),
    (r"mare|nova holanda", "Maré"),
    (r"alemao", "Complexo do Alemão"),
    (r"paqueta", "Paquetá"),
    (r"penha", "Penha"),
    (r"^tijuca", "Tijuca"),
    (r"engenho novo", "Engenho Novo"),
    (r"engenho de dentro", "Engenho de Dentro"),
    (r"alto da boa vista", "Alto da Boa Vista"),
]

# Valores que não descrevem um bairro.
_BAIRRO_INVALIDO = re.compile(r"^(|a|x|-|\.|rj|rio|rio de janeiro|nao sei|nenhum|brasil|n/?a)$")

# Bairros fora do município do Rio que aparecem com alguma frequência.
_FORA_DO_RIO = {"niteroi", "sao goncalo", "duque de caxias", "nova iguacu", "belford roxo",
                "sao joao de meriti", "nilopolis", "mesquita", "queimados", "itaguai", "marica"}


def bairro(texto: str | None, oficiais: dict[str, str] | None = None) -> str:
    """Devolve o nome canônico do bairro (ou 'Não informado').

    `oficiais` mapeia chave -> grafia oficial (tabela `bairros` do banco).
    """
    k = chave(texto)
    k = re.sub(r"\s*[-,/(]\s*(rj|rio de janeiro|rio)\)?$", "", k).strip()
    if _BAIRRO_INVALIDO.match(k):
        return NAO_INFORMADO
    regra = _primeira_regra(k, _REGRAS_BAIRRO)
    if regra:
        return regra
    if oficiais and k in oficiais:
        return oficiais[k]
    if k in _FORA_DO_RIO:
        return k.title()
    # Grafia desconhecida: devolve com iniciais maiúsculas, mantendo os acentos originais.
    original = re.sub(r"\s+", " ", str(texto)).strip(" .,;-_/")
    return original[:1].upper() + original[1:].lower() if original else NAO_INFORMADO


# Centro aproximado (lat, lon) dos bairros mais frequentes — usado no mapa de bolhas.
COORDENADAS: dict[str, tuple[float, float]] = {
    "Rocinha": (-22.9877, -43.2486), "Gávea": (-22.9784, -43.2310), "Vidigal": (-22.9930, -43.2390),
    "Itanhangá": (-22.9969, -43.3050), "Leblon": (-22.9840, -43.2230), "Jacarepaguá": (-22.9420, -43.3460),
    "Copacabana": (-22.9711, -43.1863), "São Conrado": (-22.9980, -43.2650), "Botafogo": (-22.9519, -43.1840),
    "Vargem Pequena": (-22.9870, -43.4550), "Muzema": (-22.9960, -43.3270), "Jardim Botânico": (-22.9670, -43.2240),
    "Centro": (-22.9035, -43.1780), "Ipanema": (-22.9838, -43.2040), "Austin": (-22.7280, -43.5260),
    "Barra da Tijuca": (-23.0000, -43.3650), "Rio das Pedras": (-22.9800, -43.3330), "Taquara": (-22.9240, -43.3670),
    "Anil": (-22.9520, -43.3380), "Rio Comprido": (-22.9270, -43.2110), "Gardênia Azul": (-22.9600, -43.3500),
    "Engenho Novo": (-22.9040, -43.2670), "Santa Teresa": (-22.9200, -43.1880), "Tijuca": (-22.9250, -43.2330),
    "Catumbi": (-22.9180, -43.1990), "Tanque": (-22.9150, -43.3600), "Alto da Boa Vista": (-22.9620, -43.2770),
    "São Cristóvão": (-22.8990, -43.2220), "Lagoa": (-22.9710, -43.2060), "Humaitá": (-22.9560, -43.1990),
    "Pavuna": (-22.8090, -43.3610), "Flamengo": (-22.9330, -43.1750), "Leme": (-22.9630, -43.1700),
    "Maré": (-22.8590, -43.2430), "Laranjeiras": (-22.9370, -43.1880), "Mangueira": (-22.9050, -43.2370),
    "Catete": (-22.9260, -43.1780), "Camorim": (-22.9700, -43.4300), "Freguesia (Jacarepaguá)": (-22.9380, -43.3420),
    "Bonsucesso": (-22.8670, -43.2550), "Cidade de Deus": (-22.9480, -43.3630), "Estácio": (-22.9140, -43.2050),
    "Santa Cruz": (-22.9160, -43.6860), "Vila Isabel": (-22.9160, -43.2490), "Del Castilho": (-22.8780, -43.2700),
    "Benfica": (-22.8920, -43.2400), "Irajá": (-22.8320, -43.3290), "Pechincha": (-22.9300, -43.3570),
    "Padre Miguel": (-22.8780, -43.4410), "Bangu": (-22.8790, -43.4650), "Praça Seca": (-22.8970, -43.3520),
    "Olaria": (-22.8460, -43.2660), "Santo Cristo": (-22.8970, -43.2060), "Gamboa": (-22.8960, -43.1950),
    "Méier": (-22.9020, -43.2800), "Recreio dos Bandeirantes": (-23.0190, -43.4650), "Inhaúma": (-22.8720, -43.2830),
    "Glória": (-22.9200, -43.1760), "Engenho de Dentro": (-22.8970, -43.2950), "Ramos": (-22.8510, -43.2560),
    "Campo Grande": (-22.9030, -43.5610), "Jacaré": (-22.8920, -43.2610), "Piedade": (-22.8890, -43.3090),
    "Parada de Lucas": (-22.8160, -43.3020), "Paquetá": (-22.7620, -43.1080), "Vila Militar": (-22.8610, -43.3970),
    "Cachambi": (-22.8900, -43.2750), "Penha": (-22.8400, -43.2780), "Vicente de Carvalho": (-22.8530, -43.3130),
    "Tijuquinha": (-22.9900, -43.3150), "Manguinhos": (-22.8800, -43.2470), "Riachuelo": (-22.9000, -43.2580),
    "Senador Camará": (-22.8730, -43.4950), "Curicica": (-22.9550, -43.3850), "Magalhães Bastos": (-22.8770, -43.4130),
    "Anchieta": (-22.8240, -43.4000), "Brás de Pina": (-22.8340, -43.2950), "Coelho Neto": (-22.8290, -43.3480),
    "Urca": (-22.9510, -43.1650), "Vargem Grande": (-22.9840, -43.4950), "Complexo do Alemão": (-22.8600, -43.2720),
    "Realengo": (-22.8800, -43.4300), "Madureira": (-22.8730, -43.3370), "Grajaú": (-22.9230, -43.2620),
    "Maracanã": (-22.9120, -43.2300), "Andaraí": (-22.9250, -43.2480), "Cosme Velho": (-22.9400, -43.1980),
    "Joá": (-23.0110, -43.2890), "Penha Circular": (-22.8340, -43.2900), "Cascadura": (-22.8810, -43.3270),
    "Rocha Miranda": (-22.8510, -43.3480), "Guadalupe": (-22.8420, -43.3730), "Lins de Vasconcelos": (-22.9150, -43.2830),
    "Abolição": (-22.8850, -43.3000), "Higienópolis": (-22.8700, -43.2620), "Sepetiba": (-22.9690, -43.7000),
    "Guaratiba": (-22.9790, -43.5900), "Ilha do Governador": (-22.8100, -43.2100), "Morro do Banco": (-22.9940, -43.3080),
    "Turiaçu": (-22.8700, -43.3430), "Tomás Coelho": (-22.8650, -43.3050), "Quintino Bocaiúva": (-22.8890, -43.3200),
}


# --------------------------------------------------------------------------- cursos

_REGRAS_CURSO: list[tuple[str, str]] = [
    (r"teste|errata", ""),  # cursos de teste: descartados
    (r"fotografia", "Fotografia"),
    (r"informatica|ferramentas digitais", "Informática e ferramentas digitais"),
    (r"excel", "Excel intermediário"),
    (r"ingles", "Conversação em inglês"),
    (r"cidadania", "Cidadania e empreendedorismo"),
    (r"edicao de video", "Edição de vídeo"),
    (r"programacao", "Programação"),
    (r"audiovisual", "Audiovisual"),
    (r"serigrafia|sublimacao|impressoes graficas", "Estamparia e impressão gráfica"),
    (r"eventos", "Produção de eventos"),
    (r"redes sociais|midias digitais|conteudo", "Conteúdo para redes sociais"),
    (r"impressao 3d", "Reuso de materiais e impressão 3D"),
    (r"design sustentavel", "Design sustentável e produção criativa"),
    (r"escalas de cor", "Design: escalas de cor"),
    (r"praticas administrativas", "Práticas administrativas"),
    (r"texto profissional", "Texto profissional"),
    (r"comunicacao transformadora", "Comunicação Transformadora"),
    (r"corpo, memoria", "Corpo, Memória e Narrativas"),
]


def curso(texto: str | None) -> str:
    k = chave(texto)
    regra = _primeira_regra(k, _REGRAS_CURSO)
    if regra is not None:
        return regra
    return re.sub(r"\s+", " ", texto or "").strip() or NAO_INFORMADO


_REGRAS_LOCAL: list[tuple[str, str]] = [
    (r"meet|online|remoto", "Online"),
    (r"rdc", "Prédio RDC (PUC-Rio)"),
    (r"prelo|dad|design", "Lab. Prelo / DAD (PUC-Rio)"),
    (r"pastoral", "Pastoral (PUC-Rio)"),
    (r"neam", "Sede do NEAM (PUC-Rio)"),
    (r"puc", "Campus PUC-Rio"),
]


def local(texto: str | None) -> str:
    return _primeira_regra(chave(texto), _REGRAS_LOCAL) or NAO_INFORMADO


_REGRAS_ATIVIDADE: list[tuple[str, str]] = [
    (r"arte.*educacao.*sustentabilidade", "Arte, Educação e Sustentabilidade"),
    (r"conecta jovem", "Conecta Jovem (informática)"),
    (r"desenho de historias", "Desenho de Histórias"),
]


def atividade(texto: str | None) -> str:
    regra = _primeira_regra(chave(texto), _REGRAS_ATIVIDADE)
    return regra or re.sub(r"\s+", " ", texto or "").strip().capitalize() or NAO_INFORMADO


# --------------------------------------------------------------------------- profissões

_REGRAS_PROFISSAO: list[tuple[str, str]] = [
    (r"^(estud|alun)", "Estudante"),
    (r"jovem aprendiz|^aprendiz", "Jovem aprendiz"),
    (r"^(nenhum|nao tem|nao tenho|nao possu|sem( profissao)?$|nada|nao trabalho|-|\.)|^$", "Sem ocupação declarada"),
    (r"desempregad", "Desempregado(a)"),
    (r"do lar|dona de casa", "Do lar"),
    (r"domestic", "Trabalhador(a) doméstico(a)"),
    (r"diarista|faxineir", "Diarista / faxina"),
    (r"autonom", "Autônomo(a)"),
    (r"vendedor|comerciante|comerciaria", "Comércio / vendas"),
    (r"caixa", "Operador(a) de caixa"),
    (r"atendente|recepcionista", "Atendimento / recepção"),
    (r"auxiliar adm|assistente adm|escritorio|secretari|administra", "Administrativo"),
    (r"servicos gerais|limpeza|zelador|porteir", "Serviços gerais / portaria"),
    (r"manicure|cabelei|esteticista|maquiador", "Beleza e estética"),
    (r"professor|educador|creche|pedagog", "Educação"),
    (r"cozinh|confeit|garcom|garcon|salgadeir|chef", "Alimentação"),
    (r"baba|cuidador", "Cuidados (babá / cuidador)"),
    (r"motorista|motoboy|entregador", "Transporte / entregas"),
    (r"estagi", "Estagiário(a)"),
    (r"aposentad|pensionista", "Aposentado(a)"),
    (r"enfermei|tecnico de enfermagem|saude", "Saúde"),
    (r"pedreir|eletricista|pintor|obra|mecanic|marcen|serralh", "Construção e manutenção"),
    (r"costureir|artesa", "Costura e artesanato"),
    (r"atleta", "Atleta"),
    (r"programador|ti$|informatica|desenvolvedor", "Tecnologia"),
]


def profissao(texto: str | None) -> str:
    return _primeira_regra(chave(texto), _REGRAS_PROFISSAO) or "Outras"


# --------------------------------------------------------------------------- cor/raça/etnia
NAO_DECLARADA = "Não declarada"
_REGRAS_ETNIA = [(r"branca", "Branca"), (r"parda", "Parda"), (r"preta", "Preta"),
                 (r"amarela", "Amarela"), (r"indigena", "Indígena")]


def etnia(texto: str | None) -> str:
    """'Cor Parda' -> 'Parda'; vazio ou 'Não declarada' -> NAO_DECLARADA."""
    return _primeira_regra(chave(texto), _REGRAS_ETNIA) or NAO_DECLARADA


# --------------------------------------------------------------------------- jornada

# Destino depois do NEAM, lido do texto livre do desligamento (motivo + destino).
# A ordem importa: "efetivado como estagiário" conta como estágio.
EFETIVADO = "Efetivados / contratados"
ESTAGIO = "Estágio"
DESTINOS = [EFETIVADO, ESTAGIO]
_REGRAS_DESTINO = [
    (r"estagi", ESTAGIO),
    (r"efetivad|contratad", EFETIVADO),
]


def destino(texto_chave: str) -> str | None:
    return _primeira_regra(texto_chave, _REGRAS_DESTINO)


VIROU_APRENDIZ = re.compile(r"aprendiz")
TERMINOU = re.compile(r"terminou|termino|prazo|conclu")


def edicao_curta(nome: str) -> str:
    """'Ciclo Básico Iniciando Habilidades e Competências - 2026.2' -> '2026.2'"""
    m = re.search(r"(20\d\d\.\d)", nome or "")
    return m.group(1) if m else (nome or "")


def tipo_edicao(nome: str) -> str:
    return "Cursos de Férias" if "rias" in (nome or "").lower() else "Ciclo Básico"
