import random

SAVE_FILE = "pick_me_up_save.json"
LIMITE_INVENTARIO_HEROI = 4
TAMANHO_ESQUADRAO_MAX = 4
CUSTO_GACHA_UNITARIO = 100
CUSTO_GACHA_DEZ = 900

CLASSES = {
    "Guerreiro": {
        "icone": "🛡️",
        "hp": 125,
        "atk": 19,
        "defesa": 13,
        "habilidade_nome": "Golpe de Égide",
        "habilidade_desc": "Ataque firme (135% ATK) e ergue Escudo pessoal (+22).",
        "habilidade_cd": 3,
    },
    "Arqueiro": {
        "icone": "🏹",
        "hp": 92,
        "atk": 25,
        "defesa": 8,
        "habilidade_nome": "Flecha Perfurante",
        "habilidade_desc": "Disparo preciso (160% ATK) que ignora 50% da DEF inimiga.",
        "habilidade_cd": 3,
    },
    "Mago": {
        "icone": "🔮",
        "hp": 84,
        "atk": 27,
        "defesa": 6,
        "habilidade_nome": "Explosão Arcana",
        "habilidade_desc": "Dano mágico em área (95% ATK) em até 3 inimigos.",
        "habilidade_cd": 3,
    },
    "Clérigo": {
        "icone": "✨",
        "hp": 100,
        "atk": 16,
        "defesa": 10,
        "habilidade_nome": "Bênção de Luz",
        "habilidade_desc": "Cura o aliado mais ferido e concede Escudo (+16).",
        "habilidade_cd": 2,
    },
}

COOLDOWNS_HABILIDADES = {c: d["habilidade_cd"] for c, d in CLASSES.items()}

PERSONALIDADES = {
    "Corajoso": {"atk_bias": 8, "def_bias": -3, "sup_bias": 2, "panico_mult": 0.6},
    "Cauteloso": {"atk_bias": -2, "def_bias": 10, "sup_bias": 4, "panico_mult": 0.8},
    "Impulsivo": {"atk_bias": 12, "def_bias": -6, "sup_bias": -2, "panico_mult": 1.15},
    "Calculista": {"atk_bias": 4, "def_bias": 4, "sup_bias": 5, "panico_mult": 0.75},
    "Protetor": {"atk_bias": 0, "def_bias": 7, "sup_bias": 12, "panico_mult": 0.7},
    "Ambicioso": {"atk_bias": 10, "def_bias": -2, "sup_bias": -1, "panico_mult": 0.9},
    "Leal": {"atk_bias": 3, "def_bias": 4, "sup_bias": 9, "panico_mult": 0.65},
    "Sombrio": {"atk_bias": 9, "def_bias": 1, "sup_bias": -4, "panico_mult": 1.05},
}

# Base variada (sem depender apenas de nomes de manhwa) + gerador fonético híbrido
NOMES_BASE = [
    "Alden", "Bram", "Cora", "Darius", "Elena", "Fiora", "Gideon", "Helena",
    "Iago", "Juno", "Kael", "Lina", "Mateus", "Nadia", "Orin", "Petra",
    "Quinn", "Rafael", "Sora", "Tarik", "Uriel", "Vera", "Wren", "Yuri",
    "Zara", "Aline", "Bento", "Clara", "Diego", "Esther", "Félix", "Gaia",
    "Heitor", "Iris", "Jonas", "Kira", "Lúcio", "Maya", "Nolan", "Olga",
    "Paulo", "Rina", "Sérgio", "Tessa", "Vitor", "Yasmim", "Rowan", "Freya",
    "Kenshin", "Ronan", "Silas", "Tália", "Henrique", "Beatriz", "Noemi", "Davi",
]

INICIOS = [
    "Al", "Bel", "Cor", "Dar", "El", "Far", "Gar", "Hel", "Ir", "Jor",
    "Kal", "Lor", "Mir", "Nor", "Or", "Ren", "Sel", "Tor", "Val", "Zan",
]
VOGAIS = ["a", "e", "i", "o"]
FINAIS = [
    "den", "drin", "dor", "fen", "gar", "lan", "mir", "nor", "rak", "ren",
    "ros", "sa", "tar", "ven", "wyn", "lia", "na", "on", "ik",
]
EPITETOS = [
    "da Cinza", "o Exilado", "Lâmina Fria", "da Vigília",
    "do Breu", "Guardião", "Sem-Nome", "da Fenda",
]


def gerar_nome_hibrido(usados=None, estrelas=1, base_nomes=None, rng=None):
    """Escolhe primeiro da base variada; se esgotar, usa gerador fonético sem repetição."""
    r = rng or random
    usados_set = set(usados) if usados else set()
    pool = list(base_nomes) if base_nomes is not None else NOMES_BASE

    disponiveis = [n for n in pool if n not in usados_set]
    if disponiveis:
        return r.choice(disponiveis)

    for _ in range(80):
        inicio, vogal, fim = r.choice(INICIOS), r.choice(VOGAIS), r.choice(FINAIS)
        if fim[0] in "aeiou":
            vogal = ""
        nome = (inicio + vogal + fim).capitalize()
        if "rr" in nome or "ll" in nome or inicio[-2:].lower() == (vogal + fim[0]).lower():
            continue
        if len(set(nome.lower())) < 4:
            continue
        if estrelas >= 3 and r.random() < 0.55:
            nome = f"{nome}, {r.choice(EPITETOS)}"
        if nome not in usados_set:
            return nome
    return f"Errante-{len(usados_set) + 1}"


MATERIAIS = [
    "Sucata de Ferro",
    "Couro Sombrio",
    "Pedra Rúnica",
    "Essência Abissal",
]

ORDEM_RARIDADE = ["Comum", "Raro", "Épico", "Lendário"]

RECEITAS_FORJA = {
    "espada_ferro": {
        "nome": "Lâmina de Ferro",
        "slot": "arma",
        "raridade": "Comum",
        "bonus_hp": 0,
        "bonus_atk": 6,
        "bonus_def": 0,
        "ouro": 40,
        "materiais": {"Sucata de Ferro": 2},
    },
    "gibao_couro": {
        "nome": "Gibão Sombrio",
        "slot": "armadura",
        "raridade": "Comum",
        "bonus_hp": 22,
        "bonus_atk": 0,
        "bonus_def": 4,
        "ouro": 40,
        "materiais": {"Couro Sombrio": 2},
    },
    "lanca_runica": {
        "nome": "Lança Rúnica",
        "slot": "arma",
        "raridade": "Raro",
        "bonus_hp": 0,
        "bonus_atk": 12,
        "bonus_def": 2,
        "ouro": 85,
        "materiais": {"Sucata de Ferro": 3, "Pedra Rúnica": 1},
    },
    "cota_sombria": {
        "nome": "Cota da Vigília",
        "slot": "armadura",
        "raridade": "Raro",
        "bonus_hp": 42,
        "bonus_atk": 0,
        "bonus_def": 8,
        "ouro": 85,
        "materiais": {"Couro Sombrio": 3, "Sucata de Ferro": 2},
    },
    "lamina_abissal": {
        "nome": "Lâmina do Abismo",
        "slot": "arma",
        "raridade": "Épico",
        "bonus_hp": 15,
        "bonus_atk": 20,
        "bonus_def": 2,
        "ouro": 150,
        "materiais": {"Sucata de Ferro": 3, "Pedra Rúnica": 2, "Essência Abissal": 1},
    },
    "couraca_runica": {
        "nome": "Couraça Rúnica",
        "slot": "armadura",
        "raridade": "Épico",
        "bonus_hp": 72,
        "bonus_atk": 0,
        "bonus_def": 14,
        "ouro": 150,
        "materiais": {"Couro Sombrio": 2, "Pedra Rúnica": 2, "Essência Abissal": 1},
    },
    "reliquia_soberano": {
        "nome": "Relíquia do Soberano",
        "slot": "arma",
        "raridade": "Lendário",
        "bonus_hp": 35,
        "bonus_atk": 32,
        "bonus_def": 6,
        "ouro": 280,
        "materiais": {"Pedra Rúnica": 3, "Essência Abissal": 3},
    },
    "egide_eterna": {
        "nome": "Égide Eterna",
        "slot": "armadura",
        "raridade": "Lendário",
        "bonus_hp": 115,
        "bonus_atk": 4,
        "bonus_def": 22,
        "ouro": 280,
        "materiais": {"Couro Sombrio": 3, "Pedra Rúnica": 3, "Essência Abissal": 2},
    },
}

INIMIGOS_BASE = [
    {"nome": "Goblin Saqueador", "tipo": "agil", "hp": 58, "atk": 13, "defesa": 4},
    {"nome": "Esqueleto Guarda", "tipo": "blindado", "hp": 72, "atk": 14, "defesa": 7},
    {"nome": "Lobo Sombrio", "tipo": "agil", "hp": 64, "atk": 17, "defesa": 3},
    {"nome": "Cultista da Fenda", "tipo": "arcano", "hp": 60, "atk": 19, "defesa": 4},
    {"nome": "Golem de Cascalho", "tipo": "tanque", "hp": 105, "atk": 16, "defesa": 11},
    {"nome": "Cavaleiro Corrompido", "tipo": "elite", "hp": 96, "atk": 21, "defesa": 9},
]

MODIFICADORES_ANDAR = {
    "padrao": {
        "id": "padrao",
        "nome": "Patamar Padrão",
        "icone": "🗼",
        "desc": "Combate direto: elimine todas as ameaças do andar.",
    },
    "emboscada": {
        "id": "emboscada",
        "nome": "Emboscada",
        "icone": "⚡",
        "desc": "Os inimigos atacam primeiro logo na abertura do andar.",
    },
    "sangue": {
        "id": "sangue",
        "nome": "Lua de Sangue",
        "icone": "🌑",
        "desc": "Todos causam +25% de dano — luta rápida e mortal.",
    },
    "defesa": {
        "id": "defesa",
        "nome": "Defesa do Selo",
        "icone": "🧱",
        "desc": "Proteja o Selo Rúnico contra ondas de reforço inimigas.",
    },
    "veneno": {
        "id": "veneno",
        "nome": "Miasma Venenoso",
        "icone": "☠️",
        "desc": "No início de cada turno, heróis sofrem dano que ignora Escudo.",
    },
    "nevoa": {
        "id": "nevoa",
        "nome": "Névoa Densa",
        "icone": "🌫️",
        "desc": "Ataques físicos têm chance de errar (Arqueiro reduz a penalidade).",
    },
    "chefe_duplo": {
        "id": "chefe_duplo",
        "nome": "Chefe Duplo",
        "icone": "👑",
        "desc": "Dois campeões inimigos surgem ao mesmo tempo com saque dobrado.",
    },
}

REQUISITOS_PROMOCAO = {
    1: {"ouro": 80, "nivel": 2, "materiais": {"Sucata de Ferro": 2}},
    2: {"ouro": 150, "nivel": 3, "materiais": {"Sucata de Ferro": 3, "Couro Sombrio": 2}},
    3: {"ouro": 260, "nivel": 4, "materiais": {"Pedra Rúnica": 2, "Couro Sombrio": 2}},
    4: {"ouro": 420, "nivel": 5, "materiais": {"Pedra Rúnica": 3, "Essência Abissal": 1}},
    5: {"ouro": 650, "nivel": 6, "materiais": {"Pedra Rúnica": 4, "Essência Abissal": 3}},
}

TALENTOS_OCULTOS = {
    "lideranca": {"nome": "Liderança Nato", "desc": "+8% ATK e DEF ao agir junto do esquadrão."},
    "inquebravel": {"nome": "Inquebrável", "desc": "Resistência alta a trauma e +15 HP máx."},
    "tatico": {"nome": "Mente Tática", "desc": "Reduz erro na névoa e otimiza uso de habilidades."},
    "executor": {"nome": "Executor", "desc": "+25% dano contra inimigos abaixo de 40% HP."},
    "frenesi": {"nome": "Frenesi Bélico", "desc": "+18% ATK quando o próprio HP cai abaixo de 50%."},
    "sobrevivencia": {"nome": "Instinto de Sobrevivência", "desc": "Ganha Escudo automático quando HP < 35%."},
    "aco": {"nome": "Vontade de Aço", "desc": "+5 DEF permanente e imunidade parcial a pânico."},
}


def obter_laco(lacos, id_a, id_b):
    if not lacos or id_a == id_b:
        return 0
    return int(lacos.get(id_b, 0))


def ajustar_laco(heroi_a, heroi_b, delta):
    """Ajusta o laço de forma simétrica entre dois heróis (-100 a +100)."""
    if heroi_a is None or heroi_b is None or heroi_a.id == heroi_b.id:
        return 0
    atual_a = int(heroi_a.lacos.get(heroi_b.id, 0))
    novo = max(-100, min(100, atual_a + int(delta)))
    heroi_a.lacos[heroi_b.id] = novo
    heroi_b.lacos[heroi_a.id] = novo
    return novo


def classificar_laco(valor):
    v = int(valor)
    if v <= -50:
        return "Inimigos"
    if v <= -20:
        return "Rivalidade"
    if v < 0:
        return "Tensão"
    if v < 15:
        return "Neutro"
    if v < 40:
        return "Camaradagem"
    if v < 75:
        return "Confiança"
    return "Aliança Inquebrável"


def sortear_modificador_andar(andar, ultimo_modificador=None, rng=None):
    r = rng or random
    if andar <= 1:
        return "padrao"
    if andar % 5 == 0:
        opcoes = ["padrao", "sangue", "nevoa"]
    elif andar >= 4:
        opcoes = ["padrao", "emboscada", "sangue", "defesa", "veneno", "nevoa", "chefe_duplo"]
    else:
        opcoes = ["padrao", "emboscada", "sangue", "defesa", "veneno", "nevoa"]

    filtradas = [m for m in opcoes if m != ultimo_modificador] or opcoes
    return r.choice(filtradas)


def chance_erro_na_nevoa(atacante, modificador_id):
    if modificador_id != "nevoa":
        return 0.0
    base = 0.25
    if getattr(atacante, "classe", "") == "Arqueiro":
        base -= 0.13
    if getattr(atacante, "talento_oculto", None) == "tatico":
        base -= 0.08
    return max(0.03, base)
