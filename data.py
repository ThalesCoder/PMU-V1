import random

# ==========================================
# DADOS BASE E CONFIGURAÇÕES DO MUNDO
# ==========================================

SAVE_FILE = "pick_me_up_save.json"
LIMITE_INVENTARIO_HEROI = 4
LIMITE_PONTOS_LACO = 120
MAX_ESTRELAS = 6

NOMES = [
    "Han", "Jenna", "Aaron", "Eolka", "Velkist", "Roderick", "Kishasha",
    "Talia", "Doran", "Mirella", "Garrick", "Soren", "Lyra", "Bram",
    "Kael", "Nyx", "Vesper", "Orin", "Freya", "Cedric", "Zara", "Hector"
]

CLASSES = {
    "Guerreiro": {"hp": 110, "atk": 16, "def": 10, "aggro": 4},
    "Arqueiro":  {"hp": 75,  "atk": 22, "def": 5,  "aggro": 1},
    "Mago":      {"hp": 65,  "atk": 26, "def": 4,  "aggro": 1},
    "Clérigo":   {"hp": 80,  "atk": 12, "def": 7,  "aggro": 2},
}

# Habilidades especiais por classe (cd = turnos inteiros bloqueados após o uso)
HABILIDADES_CLASSE = {
    "Guerreiro": [
        {
            "nome": "Golpe Esmagador",
            "cd": 2,
            "desc": "1.65x ATK em 1 alvo e reduz DEF em 35% por 2 turnos",
        },
        {
            "nome": "Bastião de Ferro",
            "cd": 3,
            "desc": "+70% DEF e +12 Aggro no turno; recupera 15% HP Máx",
        },
    ],
    "Arqueiro": [
        {
            "nome": "Tiro Perfurante",
            "cd": 2,
            "desc": "1.55x ATK ignorando completamente a DEF do alvo",
        },
        {
            "nome": "Saraivada de Flechas",
            "cd": 3,
            "desc": "0.90x ATK em todos os inimigos vivos",
        },
    ],
    "Mago": [
        {
            "nome": "Bola de Fogo",
            "cd": 3,
            "desc": "1.15x ATK em todos os inimigos (ignora 75% da DEF)",
        },
        {
            "nome": "Barreira Arcana",
            "cd": 3,
            "desc": "Escudo absorvedor em 1 aliado (1.2x ATK + 15% HP Máx)",
        },
    ],
    "Clérigo": [
        {
            "nome": "Luz Restauradora",
            "cd": 3,
            "desc": "Cura todo o esquadrão vivo em 1.15x ATK",
        },
        {
            "nome": "Julgamento Sagrado",
            "cd": 2,
            "desc": "1.45x ATK (ignora 70% DEF) e cura aliado mais ferido (0.55x ATK)",
        },
    ],
}

MAPA_COOLDOWN_HABILIDADES = {
    hab["nome"]: hab["cd"]
    for lista in HABILIDADES_CLASSE.values()
    for hab in lista
}

# Modificadores aleatórios de andar (sorteados e exibidos no Lobby antes da entrada)
MODIFICADORES_ANDAR = {
    "padrao": {
        "nome": "Andar Estável",
        "peso": 10,
        "min_andar": 1,
        "mult_ouro": 1.00,
        "bonus_gemas": 0,
        "desc": "Sem anomalias ambientais. Condições normais de combate.",
    },
    "nevoa": {
        "nome": "Névoa Densa",
        "peso": 20,
        "min_andar": 1,
        "mult_ouro": 1.15,
        "bonus_gemas": 5,
        "desc": ("Precisão reduzida (básicos 24% erro; Golpe Esmagador 18%; AoE 15%; "
                 "Tiro/Julg. 10%; inimigos 22%; Mestre Tático corta à metade) e Aggro instável."),
    },
    "veneno": {
        "nome": "Miasma Venenoso",
        "peso": 20,
        "min_andar": 1,
        "mult_ouro": 1.20,
        "bonus_gemas": 10,
        "desc": ("Fim de turno aplica veneno (heróis 6% HP Máx, ignora Escudo; "
                 "inimigos 5% / chefes 3.5%). Curas e Postura Defensiva reduzem em 50%."),
    },
    "emboscada": {
        "nome": "Altar de Emboscada",
        "peso": 18,
        "min_andar": 1,
        "mult_ouro": 1.35,
        "bonus_gemas": 15,
        "desc": ("+1 inimigo e ataque surpresa antes do Turno 1 (até 2 inimigos, "
                 "dano máx 45% HP). Vitória garante material raro extra."),
    },
    "sangue": {
        "nome": "Lua de Sangue",
        "peso": 15,
        "min_andar": 1,
        "mult_ouro": 1.30,
        "bonus_gemas": 10,
        "desc": ("Todos os combatentes causam +25% ATK e têm -15% DEF efetiva. "
                 "Todo abate cura +8% HP Máx de quem finalizou."),
    },
    "defesa": {
        "nome": "Missão de Defesa",
        "peso": 18,
        "min_andar": 1,
        "mult_ouro": 1.30,
        "bonus_gemas": 15,
        "desc": ("Proteja o Selo Rúnico por 4-5 turnos (com reforços nos T3/T5) "
                 "ou elimine todos os invasores. Nova ação da IA: Proteger o Selo."),
    },
    "chefe_duplo": {
        "nome": "Chefe Duplo",
        "peso": 18,
        "min_andar": 3,
        "mult_ouro": 1.60,
        "bonus_gemas": 40,
        "desc": ("Dois Chefes Anciões distintos (escala ajustada 1.28x) atacam juntos. "
                 "Laços ganham +22 pts e há grande bônus de ouro, gemas e materiais."),
    },
}

# Talentos ocultos (todo herói nasce com 1 dormente, mesmo sendo 1★)
TALENTOS_OCULTOS = {
    "sobrevivencia": {
        "nome": "Instinto de Sobrevivência",
        "peso": 15,
        "desc": "Abaixo de 40% HP: +25% DEF, +8% HP ao agir e -pânico. Reduz veneno (50%) e emboscada (35%).",
    },
    "aco": {
        "nome": "Corpo de Aço",
        "peso": 15,
        "desc": "Ao despertar: +18% HP Máx e +15% DEF perm.; inicia andares com Escudo (18% HP) e -30% veneno.",
    },
    "executor": {
        "nome": "Executor Implacável",
        "peso": 14,
        "desc": "+10% ATK em combate, +35% dano em alvos <45% HP e recupera 12% HP por abate.",
    },
    "frenesi": {
        "nome": "Perfuração Frenética",
        "peso": 13,
        "desc": "Ataques ignoram 25% da DEF efetiva e somam +2% ATK por abate acumulado (máx +24%).",
    },
    "lideranca": {
        "nome": "Aura de Liderança",
        "peso": 12,
        "desc": "Aliados no esquadrão ganham +8% ATK/DEF e menos pânico; laços evoluem +30% mais rápido.",
    },
    "inquebravel": {
        "nome": "Vontade Inquebrável",
        "peso": 11,
        "desc": "Imune a Pânico e penalidades de Trauma/Choque; queda de aliado concede +12% ATK/+10% DEF.",
    },
    "tatico": {
        "nome": "Mestre Tático",
        "peso": 10,
        "desc": "CD -1 turno (mín. 1), +12% dano em alvos blindados/rachados, corta erro na Névoa e -35% emboscada.",
    },
    "genio": {
        "nome": "Gênio Latente",
        "peso": 10,
        "desc": "Ao despertar: +0.30x Potencial permanente (teto 2.00x) e +12% ATK/DEF em combate.",
    },
}

# Requisitos para promoção de estrelas (chave = estrela alvo)
REQUISITOS_PROMOCAO = {
    2: {"nivel": 2, "expedicoes": 1, "abates": 2,  "ouro": 120, "materiais": {"Sucata de Ferro": 3, "Couro Sombrio": 2}},
    3: {"nivel": 3, "expedicoes": 2, "abates": 5,  "ouro": 220, "materiais": {"Sucata de Ferro": 5, "Pedra Rúnica": 2}},
    4: {"nivel": 4, "expedicoes": 4, "abates": 9,  "ouro": 380, "materiais": {"Pedra Rúnica": 4, "Essência Abissal": 2}},
    5: {"nivel": 6, "expedicoes": 6, "abates": 15, "ouro": 580, "materiais": {"Pedra Rúnica": 6, "Essência Abissal": 4}},
    6: {"nivel": 8, "expedicoes": 9, "abates": 22, "ouro": 850, "materiais": {"Pedra Rúnica": 8, "Essência Abissal": 7}},
}

REQUISITOS_DESPERTAR = {
    "nivel": 3,
    "expedicoes": 2,
    "abates": 5,
    "ouro": 200,
    "materiais": {"Pedra Rúnica": 2, "Essência Abissal": 1},
}

PERSONALIDADES = [
    "Corajoso",   # Alta utilidade para proteger aliados/Selo; fúria vingadora se perder amigo
    "Cauteloso",  # Alta utilidade para postura defensiva e barreiras quando ferido
    "Impulsivo",  # Alta utilidade para golpes de alto risco; fúria vingadora se perder amigo
    "Covarde",    # Alta utilidade para pânico diante de perigo, baixas e anomalias
]

MATERIAIS = [
    "Sucata de Ferro",
    "Couro Sombrio",
    "Pedra Rúnica",
    "Essência Abissal",
]

INIMIGOS_BASE = [
    {"nome": "Goblin Saqueador",     "hp": 55,  "atk": 13, "def": 3},
    {"nome": "Esqueleto Guerreiro",  "hp": 75,  "atk": 16, "def": 6},
    {"nome": "Lobo das Sombras",     "hp": 65,  "atk": 20, "def": 4},
    {"nome": "Gárgula de Pedra",     "hp": 110, "atk": 18, "def": 11},
    {"nome": "Cavaleiro Corrompido", "hp": 140, "atk": 24, "def": 12},
]

DROPS_INIMIGO = {
    "Goblin Saqueador": {
        "Sucata de Ferro": (0.80, 1, 2),
        "Couro Sombrio":   (0.45, 1, 1),
    },
    "Esqueleto Guerreiro": {
        "Sucata de Ferro": (0.85, 1, 3),
        "Pedra Rúnica":    (0.30, 1, 1),
    },
    "Lobo das Sombras": {
        "Couro Sombrio":    (0.90, 1, 2),
        "Essência Abissal": (0.18, 1, 1),
    },
    "Gárgula de Pedra": {
        "Pedra Rúnica":    (0.85, 1, 2),
        "Sucata de Ferro": (0.65, 1, 2),
    },
    "Cavaleiro Corrompido": {
        "Sucata de Ferro":  (0.75, 2, 3),
        "Essência Abissal": (0.50, 1, 2),
    },
}

RARIDADES_EQUIP = {
    "Comum":    {"mult": 1.00, "prefixo": ""},
    "Raro":     {"mult": 1.28, "prefixo": "Refinado "},
    "Épico":    {"mult": 1.60, "prefixo": "Mestre "},
    "Lendário": {"mult": 2.05, "prefixo": "Ancestral "},
}

RECEITAS_FORJA = [
    {
        "nome": "Espada de Ferro",
        "slot": "Arma",
        "custo_ouro": 55,
        "materiais": {"Sucata de Ferro": 3},
        "hp": 0, "atk": 7, "def": 0, "aggro": 0,
    },
    {
        "nome": "Arco Sombrio",
        "slot": "Arma",
        "custo_ouro": 85,
        "materiais": {"Couro Sombrio": 3, "Sucata de Ferro": 2},
        "hp": 0, "atk": 11, "def": 0, "aggro": 0,
    },
    {
        "nome": "Cajado Rúnico",
        "slot": "Arma",
        "custo_ouro": 120,
        "materiais": {"Pedra Rúnica": 3, "Sucata de Ferro": 2},
        "hp": 12, "atk": 14, "def": 0, "aggro": 0,
    },
    {
        "nome": "Lâmina Abissal",
        "slot": "Arma",
        "custo_ouro": 190,
        "materiais": {"Essência Abissal": 3, "Pedra Rúnica": 2, "Sucata de Ferro": 3},
        "hp": 20, "atk": 21, "def": 3, "aggro": 0,
    },
    {
        "nome": "Gibão de Couro",
        "slot": "Armadura",
        "custo_ouro": 55,
        "materiais": {"Couro Sombrio": 3},
        "hp": 26, "atk": 0, "def": 3, "aggro": 0,
    },
    {
        "nome": "Cota de Ferro",
        "slot": "Armadura",
        "custo_ouro": 95,
        "materiais": {"Sucata de Ferro": 4, "Couro Sombrio": 2},
        "hp": 42, "atk": 0, "def": 6, "aggro": 1,
    },
    {
        "nome": "Manto Rúnico",
        "slot": "Armadura",
        "custo_ouro": 125,
        "materiais": {"Pedra Rúnica": 3, "Couro Sombrio": 2},
        "hp": 34, "atk": 5, "def": 5, "aggro": 0,
    },
    {
        "nome": "Armadura Abissal",
        "slot": "Armadura",
        "custo_ouro": 200,
        "materiais": {"Essência Abissal": 3, "Sucata de Ferro": 4, "Pedra Rúnica": 2},
        "hp": 70, "atk": 2, "def": 11, "aggro": 2,
    },
]


# ==========================================
# REGRAS PURAS DE TALENTO, MODIFICADORES E LAÇOS
# ==========================================

def sortear_talento_oculto():
    chaves = list(TALENTOS_OCULTOS.keys())
    pesos = [TALENTOS_OCULTOS[k]["peso"] for k in chaves]
    return random.choices(chaves, weights=pesos, k=1)[0]


def sortear_modificador_andar(andar, anterior=None):
    """Sorteia o modificador para o andar informado, evitando repetição consecutiva."""
    elegiveis = [k for k, v in MODIFICADORES_ANDAR.items() if andar >= v["min_andar"]]
    if len(elegiveis) > 1 and anterior in elegiveis:
        candidatos = [k for k in elegiveis if k != anterior]
    else:
        candidatos = elegiveis

    pesos = []
    for k in candidatos:
        peso = MODIFICADORES_ANDAR[k]["peso"]
        if k == "chefe_duplo" and (andar % 3 == 0):
            peso = 38
        pesos.append(peso)

    return random.choices(candidatos, weights=pesos, k=1)[0]


def chance_erro_na_nevoa(heroi, acao):
    """Calcula probabilidade de erro de uma ação ofensiva sob Névoa Densa."""
    if acao in ("Tiro Perfurante", "Julgamento Sagrado"):
        chance = 0.10
    elif acao in ("Saraivada de Flechas", "Bola de Fogo"):
        chance = 0.15
    elif acao == "Golpe Esmagador":
        chance = 0.18
    else:
        chance = 0.24

    if heroi.possui_talento("tatico"):
        chance *= 0.50
    return chance


def classificar_laco(pontos):
    """Retorna (nivel, rotulo, bonus_percentual_por_aliado)."""
    if pontos >= 90:
        return 3, "Laço Inquebrável", 0.18
    if pontos >= 50:
        return 2, "Aliado Fiel", 0.12
    if pontos >= 20:
        return 1, "Companheiro", 0.06
    return 0, "Conhecido", 0.0


def ajustar_laco(h1, h2, delta):
    """Ajusta simetricamente a afinidade entre dois heróis."""
    if not h1 or not h2 or h1.id == h2.id or delta == 0:
        return 0, 0, False, "Conhecido"

    pts_antigos = h1.lacos.get(h2.id, {}).get("pontos", 0)
    nv_antigo, _, _ = classificar_laco(pts_antigos)

    pts_novos = max(0, min(LIMITE_PONTOS_LACO, pts_antigos + delta))
    nv_novo, rotulo_novo, _ = classificar_laco(pts_novos)

    if pts_novos > 0:
        h1.lacos[h2.id] = {"nome": h2.nome, "pontos": pts_novos}
        h2.lacos[h1.id] = {"nome": h1.nome, "pontos": pts_novos}
    else:
        h1.lacos.pop(h2.id, None)
        h2.lacos.pop(h1.id, None)

    return pts_novos, nv_novo, (nv_novo > nv_antigo), rotulo_novo