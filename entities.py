import random
import uuid

from data import (
    CLASSES,
    DROPS_INIMIGO,
    HABILIDADES_CLASSE,
    INIMIGOS_BASE,
    MAX_ESTRELAS,
    RARIDADES_EQUIP,
    RECEITAS_FORJA,
    TALENTOS_OCULTOS,
    classificar_laco,
    sortear_talento_oculto,
)


class Equipamento:
    def __init__(self, nome, slot, raridade, bonus_hp=0, bonus_atk=0, bonus_def=0, bonus_aggro=0):
        self.nome = nome
        self.slot = slot  # "Arma" ou "Armadura"
        self.raridade = raridade
        self.bonus_hp = bonus_hp
        self.bonus_atk = bonus_atk
        self.bonus_def = bonus_def
        self.bonus_aggro = bonus_aggro

    def resumo_bonus(self):
        partes = []
        if self.bonus_hp:
            partes.append(f"+{self.bonus_hp} HP")
        if self.bonus_atk:
            partes.append(f"+{self.bonus_atk} ATK")
        if self.bonus_def:
            partes.append(f"+{self.bonus_def} DEF")
        if self.bonus_aggro:
            partes.append(f"+{self.bonus_aggro} Aggro")
        return ", ".join(partes) if partes else "Sem bônus"

    def to_dict(self):
        return {
            "nome": self.nome,
            "slot": self.slot,
            "raridade": self.raridade,
            "bonus_hp": self.bonus_hp,
            "bonus_atk": self.bonus_atk,
            "bonus_def": self.bonus_def,
            "bonus_aggro": self.bonus_aggro,
        }

    @classmethod
    def from_dict(cls, dados):
        return cls(
            nome=dados["nome"],
            slot=dados["slot"],
            raridade=dados["raridade"],
            bonus_hp=dados.get("bonus_hp", 0),
            bonus_atk=dados.get("bonus_atk", 0),
            bonus_def=dados.get("bonus_def", 0),
            bonus_aggro=dados.get("bonus_aggro", 0),
        )

    def __str__(self):
        return f"[{self.raridade} | {self.slot}] {self.nome} ({self.resumo_bonus()})"


def sortear_raridade_forja(nivel_forja):
    bonus_raro = min(0.18, (nivel_forja - 1) * 0.04)
    chance_lendario = 0.03 + bonus_raro * 0.35
    chance_epico = 0.12 + bonus_raro * 0.65
    chance_raro = 0.30 + bonus_raro * 0.25

    roll = random.random()
    if roll < chance_lendario:
        return "Lendário"
    elif roll < chance_lendario + chance_epico:
        return "Épico"
    elif roll < chance_lendario + chance_epico + chance_raro:
        return "Raro"
    return "Comum"


def criar_equipamento_da_receita(receita, nivel_forja=1, raridade_forcada=None):
    raridade = raridade_forcada if raridade_forcada else sortear_raridade_forja(nivel_forja)
    info = RARIDADES_EQUIP[raridade]
    mult = info["mult"] * (1.0 + (nivel_forja - 1) * 0.08)

    nome = f"{info['prefixo']}{receita['nome']}".strip()
    hp = int(receita["hp"] * mult) if receita["hp"] else 0
    atk = max(1, int(receita["atk"] * mult)) if receita["atk"] else 0
    df = max(1, int(receita["def"] * mult)) if receita["def"] else 0
    aggro = receita["aggro"] + (1 if raridade == "Lendário" and receita["aggro"] > 0 else 0)

    return Equipamento(nome, receita["slot"], raridade, hp, atk, df, aggro)


class Heroi:
    def __init__(self, nome, estrelas, classe, personalidade, potencial, heroi_id=None, talento_oculto=None):
        self.id = heroi_id if heroi_id else uuid.uuid4().hex[:8]
        self.nome = nome
        self.estrelas = estrelas
        self.classe = classe
        self.personalidade = personalidade
        self.potencial = potencial
        self.nivel = 1
        self.abates = 0

        # Histórico veterano e ascensão
        self.expedicoes_sobrevividas = 0
        self.abates_chefe = 0
        self.superacoes_trauma = 0
        self.talento_oculto = (
            talento_oculto if talento_oculto in TALENTOS_OCULTOS else sortear_talento_oculto()
        )
        self.talento_desperto = False
        self.origem_despertar = ""

        base = CLASSES[classe]
        mult_estrela = 1 + (estrelas - 1) * 0.25

        # Atributos base
        self.hp_max = int(base["hp"] * mult_estrela)
        self.atk = int(base["atk"] * mult_estrela)
        self.defesa = int(base["def"] * mult_estrela)
        self.aggro = base["aggro"]

        # Equipamentos e inventário individual
        self.equipamentos = {"Arma": None, "Armadura": None}
        self.inventario = []

        # Laços persistentes: outro_heroi_id -> {"nome": str, "pontos": int}
        self.lacos = {}
        # Trauma persistente: None ou {"vitima": str, "nivel": int, "missoes_restantes": int}
        self.trauma = None

        self.hp = self.hp_max_total
        self.vivo = True

        # Estado temporário de combate
        self.escudo = 0
        self.cooldowns = {hab["nome"]: 0 for hab in HABILIDADES_CLASSE[self.classe]}
        self.mult_def_turno = 1.0
        self.bonus_aggro_turno = 0
        self.habilidade_usada_turno = None
        self.veneno_mitigado_turno = False
        self.protegendo_selo_turno = False

        # Sinergia, talentos e estado emocional no combate atual
        self.mult_laco_atk = 1.0
        self.mult_laco_def = 1.0
        self.maior_nivel_laco_ativo = 0
        self.lacos_ativos_combate = []
        self.furia_vinganca = False
        self.choque_luto = False
        self.determinacao_inquebravel = False
        self.lider_presente = False
        self.esteve_quase_morto = False
        self.abateu_chefe_na_missao = False

    @property
    def bonus_hp_equip(self):
        return sum(eq.bonus_hp for eq in self.equipamentos.values() if eq)

    @property
    def bonus_atk_equip(self):
        return sum(eq.bonus_atk for eq in self.equipamentos.values() if eq)

    @property
    def bonus_def_equip(self):
        return sum(eq.bonus_def for eq in self.equipamentos.values() if eq)

    @property
    def bonus_aggro_equip(self):
        return sum(eq.bonus_aggro for eq in self.equipamentos.values() if eq)

    @property
    def hp_max_total(self):
        return self.hp_max + self.bonus_hp_equip

    @property
    def atk_total(self):
        return self.atk + self.bonus_atk_equip

    @property
    def defesa_total(self):
        return self.defesa + self.bonus_def_equip

    @property
    def aggro_total(self):
        return self.aggro + self.bonus_aggro_equip

    @property
    def atk_combate(self):
        return max(1, int(self.atk_total * self.mult_laco_atk))

    @property
    def defesa_combate(self):
        return max(0, int(self.defesa_total * self.mult_laco_def))

    def possui_talento(self, chave):
        return self.talento_desperto and self.talento_oculto == chave

    def nome_talento_exibicao(self):
        if not self.talento_desperto:
            return "??? (Oculto)"
        return TALENTOS_OCULTOS[self.talento_oculto]["nome"]

    def descricao_talento_exibicao(self):
        if not self.talento_desperto:
            return "Ainda dormente. Desperta via Rito no Santuário ou provações extremas na Torre."
        return TALENTOS_OCULTOS[self.talento_oculto]["desc"]

    def aplicar_despertar(self, motivo, em_combate=False):
        """Desperta o talento latente e aplica bônus permanentes de despertar."""
        if self.talento_desperto:
            return None

        self.talento_desperto = True
        self.origem_despertar = motivo

        hp_antes = self.hp_max
        self.hp_max += 10
        self.atk += 3
        self.defesa += 2

        if self.talento_oculto == "genio":
            self.potencial = round(min(2.00, self.potencial + 0.30), 2)
        elif self.talento_oculto == "aco":
            self.hp_max = int(self.hp_max * 1.18)
            self.defesa = int(self.defesa * 1.15)
        elif self.talento_oculto == "inquebravel":
            self.choque_luto = False

        if em_combate:
            ganho_hp_max = self.hp_max - hp_antes
            self.hp += ganho_hp_max
            cura_adrenalina = max(10, int(self.hp_max_total * 0.20))
            self.hp = min(self.hp_max_total, self.hp + cura_adrenalina)
            if self.talento_oculto == "aco":
                escudo_ini = max(15, int(self.hp_max_total * 0.18))
                self.escudo += escudo_ini
        else:
            self.restaurar_hp()

        return TALENTOS_OCULTOS[self.talento_oculto]

    def simular_ganho_promocao(self):
        if self.estrelas >= MAX_ESTRELAS:
            return None
        nova = self.estrelas + 1
        mult_ant = 1 + (self.estrelas - 1) * 0.25
        mult_nov = 1 + (nova - 1) * 0.25
        razao = mult_nov / mult_ant

        novo_hp = int(self.hp_max * razao) + (15 if nova == MAX_ESTRELAS else 0)
        novo_atk = int(self.atk * razao) + (4 if nova == MAX_ESTRELAS else 0)
        novo_def = int(self.defesa * razao) + (3 if nova == MAX_ESTRELAS else 0)
        ganho_pot = 0.08 if nova == MAX_ESTRELAS else 0.04
        novo_pot = round(min(2.00, self.potencial + ganho_pot), 2)

        return {
            "nova_estrela": nova,
            "ganho_hp": novo_hp - self.hp_max,
            "ganho_atk": novo_atk - self.atk,
            "ganho_def": novo_def - self.defesa,
            "ganho_pot": round(novo_pot - self.potencial, 2),
            "novo_hp": novo_hp,
            "novo_atk": novo_atk,
            "novo_def": novo_def,
            "novo_pot": novo_pot,
        }

    def promover_estrelas(self):
        previa = self.simular_ganho_promocao()
        if not previa:
            return None
        self.estrelas = previa["nova_estrela"]
        self.hp_max = previa["novo_hp"]
        self.atk = previa["novo_atk"]
        self.defesa = previa["novo_def"]
        self.potencial = previa["novo_pot"]
        self.restaurar_hp()
        return previa

    def obter_pontos_laco(self, outro):
        if not outro or outro.id == self.id:
            return 0
        return self.lacos.get(outro.id, {}).get("pontos", 0)

    def obter_nivel_laco(self, outro):
        nivel, _, _ = classificar_laco(self.obter_pontos_laco(outro))
        return nivel

    def atualizar_sinergia_combate(self, esquadrao):
        bonus_atk = 0.0
        bonus_def = 0.0
        maior_nivel = 0
        ativos = []
        qtd_lideres = 0

        for aliado in esquadrao:
            if aliado.id != self.id and aliado.vivo:
                pts = self.obter_pontos_laco(aliado)
                nivel, rotulo, bonus = classificar_laco(pts)
                if nivel > 0:
                    bonus_atk += bonus
                    bonus_def += bonus
                    if nivel > maior_nivel:
                        maior_nivel = nivel
                    ativos.append((aliado.nome, rotulo, nivel))
                if aliado.possui_talento("lideranca"):
                    qtd_lideres += 1

        bonus_atk = min(0.30, bonus_atk)
        bonus_def = min(0.30, bonus_def)

        aura_lider = min(0.16, 0.08 * qtd_lideres)
        bonus_atk += aura_lider
        bonus_def += aura_lider
        self.lider_presente = (qtd_lideres > 0)

        if self.possui_talento("genio"):
            bonus_atk += 0.12
            bonus_def += 0.12
        if self.possui_talento("executor"):
            bonus_atk += 0.10
        if self.possui_talento("frenesi"):
            bonus_atk += min(0.24, self.abates * 0.02)
        if self.possui_talento("sobrevivencia") and (self.hp / self.hp_max_total) < 0.40:
            bonus_def += 0.25
        if self.determinacao_inquebravel:
            bonus_atk += 0.12
            bonus_def += 0.10

        mult_atk = 1.0 + bonus_atk
        mult_def = 1.0 + bonus_def

        imune_penalidade_trauma = self.possui_talento("inquebravel")

        if self.furia_vinganca:
            mult_atk *= 1.20
            mult_def *= 0.90
        elif not imune_penalidade_trauma:
            if self.choque_luto:
                mult_atk *= 0.90
                mult_def *= 0.90
            if self.trauma:
                penalidade = min(0.18, 0.05 * self.trauma["nivel"])
                mult_atk *= (1.0 - penalidade)
                mult_def *= (1.0 - penalidade)

        self.mult_laco_atk = mult_atk
        self.mult_laco_def = mult_def
        self.maior_nivel_laco_ativo = maior_nivel
        self.lacos_ativos_combate = ativos

    def aplicar_trauma(self, nome_vitima, nivel, missoes):
        if self.trauma is None:
            self.trauma = {
                "vitima": nome_vitima,
                "nivel": min(3, nivel),
                "missoes_restantes": missoes,
            }
        else:
            self.trauma["nivel"] = min(3, max(self.trauma["nivel"], nivel))
            self.trauma["missoes_restantes"] = max(self.trauma["missoes_restantes"], missoes)
            if nivel >= self.trauma["nivel"]:
                self.trauma["vitima"] = nome_vitima

    def resumo_trauma(self):
        if not self.trauma:
            return ""
        return (f"TRAUMA Nv.{self.trauma['nivel']} "
                f"(Luto por {self.trauma['vitima']} | {self.trauma['missoes_restantes']} missão(ões))")

    def obter_habilidades(self):
        return HABILIDADES_CLASSE[self.classe]

    def habilidade_pronta(self, nome_habilidade):
        return self.cooldowns.get(nome_habilidade, 0) == 0

    def preparar_para_combate(self, esquadrao):
        self.restaurar_hp()
        self.escudo = 0
        if self.possui_talento("aco"):
            self.escudo = max(15, int(self.hp_max_total * 0.18))
        self.cooldowns = {hab["nome"]: 0 for hab in self.obter_habilidades()}
        self.furia_vinganca = False
        self.choque_luto = False
        self.determinacao_inquebravel = False
        self.lider_presente = False
        self.esteve_quase_morto = False
        self.abateu_chefe_na_missao = False
        self.resetar_estado_turno()
        self.atualizar_sinergia_combate(esquadrao)

    def finalizar_combate(self):
        self.restaurar_hp()
        self.escudo = 0
        self.cooldowns = {hab["nome"]: 0 for hab in self.obter_habilidades()}
        self.furia_vinganca = False
        self.choque_luto = False
        self.determinacao_inquebravel = False
        self.lider_presente = False
        self.esteve_quase_morto = False
        self.abateu_chefe_na_missao = False
        self.mult_laco_atk = 1.0
        self.mult_laco_def = 1.0
        self.maior_nivel_laco_ativo = 0
        self.lacos_ativos_combate = []
        self.resetar_estado_turno()

    def equipar(self, item):
        antigo = self.equipamentos[item.slot]
        self.equipamentos[item.slot] = item
        self.hp = self.hp_max_total
        return antigo

    def restaurar_hp(self):
        self.hp = self.hp_max_total

    def resetar_estado_turno(self):
        self.mult_def_turno = 1.0
        self.bonus_aggro_turno = 0
        self.habilidade_usada_turno = None
        self.veneno_mitigado_turno = False
        self.protegendo_selo_turno = False

    def atualizar_cooldowns(self):
        for nome in list(self.cooldowns.keys()):
            if nome != self.habilidade_usada_turno and self.cooldowns[nome] > 0:
                self.cooldowns[nome] -= 1

    def treinar(self, nivel_instalacao):
        self.nivel += 1
        fator = self.potencial * (1 + (nivel_instalacao - 1) * 0.15)
        ganho_hp = int(random.randint(8, 14) * fator)
        ganho_atk = int(random.randint(2, 4) * fator)
        ganho_def = int(random.randint(1, 3) * fator)

        self.hp_max += ganho_hp
        self.atk += ganho_atk
        self.defesa += ganho_def
        self.restaurar_hp()
        return ganho_hp, ganho_atk, ganho_def

    def absorver_sintese(self, sacrificado):
        bonus_hp = int(sacrificado.hp_max * 0.20 * self.potencial)
        bonus_atk = max(1, int(sacrificado.atk * 0.20 * self.potencial))
        bonus_def = max(1, int(sacrificado.defesa * 0.20 * self.potencial))

        self.hp_max += bonus_hp
        self.atk += bonus_atk
        self.defesa += bonus_def
        self.restaurar_hp()
        return bonus_hp, bonus_atk, bonus_def

    def resumo_equipamentos(self):
        arma = self.equipamentos["Arma"].nome if self.equipamentos["Arma"] else "Nenhuma"
        armad = self.equipamentos["Armadura"].nome if self.equipamentos["Armadura"] else "Nenhuma"
        return f"Arma: {arma} | Armadura: {armad} | Mochila: {len(self.inventario)}/4"

    def resumo_habilidades(self):
        reducao = 1 if self.possui_talento("tatico") else 0
        partes = []
        for hab in self.obter_habilidades():
            cd_efetivo = max(1, hab["cd"] - reducao)
            partes.append(f"{hab['nome']} (CD {cd_efetivo})")
        return " | ".join(partes)

    def to_dict(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "estrelas": self.estrelas,
            "classe": self.classe,
            "personalidade": self.personalidade,
            "potencial": self.potencial,
            "nivel": self.nivel,
            "abates": self.abates,
            "expedicoes_sobrevividas": self.expedicoes_sobrevividas,
            "abates_chefe": self.abates_chefe,
            "superacoes_trauma": self.superacoes_trauma,
            "talento_oculto": self.talento_oculto,
            "talento_desperto": self.talento_desperto,
            "origem_despertar": self.origem_despertar,
            "hp_max": self.hp_max,
            "hp": self.hp,
            "atk": self.atk,
            "defesa": self.defesa,
            "aggro": self.aggro,
            "vivo": self.vivo,
            "equipamentos": {
                slot: (item.to_dict() if item else None)
                for slot, item in self.equipamentos.items()
            },
            "inventario": [item.to_dict() for item in self.inventario],
            "lacos": self.lacos,
            "trauma": self.trauma,
        }

    @classmethod
    def from_dict(cls, dados):
        heroi = cls(
            nome=dados["nome"],
            estrelas=dados["estrelas"],
            classe=dados["classe"],
            personalidade=dados["personalidade"],
            potencial=dados["potencial"],
            heroi_id=dados.get("id", dados["nome"]),
            talento_oculto=dados.get("talento_oculto", None),
        )
        heroi.nivel = dados["nivel"]
        heroi.abates = dados["abates"]
        heroi.expedicoes_sobrevividas = dados.get("expedicoes_sobrevividas", 0)
        heroi.abates_chefe = dados.get("abates_chefe", 0)
        heroi.superacoes_trauma = dados.get("superacoes_trauma", 0)
        heroi.talento_desperto = dados.get("talento_desperto", False)
        heroi.origem_despertar = dados.get("origem_despertar", "")
        heroi.hp_max = dados["hp_max"]
        heroi.atk = dados["atk"]
        heroi.defesa = dados["defesa"]
        heroi.aggro = dados["aggro"]
        heroi.vivo = dados["vivo"]

        eq_dados = dados.get("equipamentos", {})
        heroi.equipamentos = {
            "Arma": Equipamento.from_dict(eq_dados["Arma"]) if eq_dados.get("Arma") else None,
            "Armadura": Equipamento.from_dict(eq_dados["Armadura"]) if eq_dados.get("Armadura") else None,
        }
        heroi.inventario = [Equipamento.from_dict(i) for i in dados.get("inventario", [])]
        heroi.lacos = dados.get("lacos", {})
        heroi.trauma = dados.get("trauma", None)
        heroi.hp = min(dados.get("hp", heroi.hp_max_total), heroi.hp_max_total)
        return heroi

    def __str__(self):
        estrelas_str = "★" * self.estrelas
        tag_talento = (
            f" | Talento: {TALENTOS_OCULTOS[self.talento_oculto]['nome']}"
            if self.talento_desperto else " | Talento: ???"
        )
        tag_trauma = f" | [{self.resumo_trauma()}]" if self.trauma else ""
        return (f"{self.nome} [{estrelas_str}] | Nv.{self.nivel} {self.classe} "
                f"({self.personalidade}) | HP: {self.hp}/{self.hp_max_total} | "
                f"ATK: {self.atk_total} | DEF: {self.defesa_total} | "
                f"Pot: {self.potencial:.2f}x{tag_talento}{tag_trauma}")


class Inimigo:
    def __init__(self, andar, chefe=False, escala_chefe=1.45, tipo_forcado=None):
        if tipo_forcado:
            modelo = next((m for m in INIMIGOS_BASE if m["nome"] == tipo_forcado), random.choice(INIMIGOS_BASE))
        else:
            modelo = random.choice(INIMIGOS_BASE)

        self.tipo_nome = modelo["nome"]
        self.chefe = chefe

        escala = 1 + (andar - 1) * 0.22
        if chefe:
            escala *= escala_chefe
            self.nome = f"[CHEFE] {self.tipo_nome} Ancião"
        else:
            self.nome = self.tipo_nome

        self.hp_max = int(modelo["hp"] * escala)
        self.hp = self.hp_max
        self.atk = int(modelo["atk"] * escala)
        self.defesa = int(modelo["def"] * escala)
        self.def_reduzida_turnos = 0

    @property
    def vivo(self):
        return self.hp > 0

    @property
    def defesa_efetiva(self):
        if self.def_reduzida_turnos > 0:
            return max(0, int(self.defesa * 0.65))
        return self.defesa

    def atualizar_status(self):
        if self.def_reduzida_turnos > 0:
            self.def_reduzida_turnos -= 1

    def gerar_drops(self, andar):
        drops_mat = {}
        tabela = DROPS_INIMIGO.get(self.tipo_nome, {})
        for mat, (chance, q_min, q_max) in tabela.items():
            chance_efetiva = min(1.0, chance + (0.15 if self.chefe else 0.0))
            if random.random() < chance_efetiva:
                qtd = random.randint(q_min, q_max) + (1 if self.chefe else 0)
                drops_mat[mat] = drops_mat.get(mat, 0) + qtd

        if self.chefe:
            drops_mat["Essência Abissal"] = drops_mat.get("Essência Abissal", 0) + random.randint(1, 2)
            drops_mat["Pedra Rúnica"] = drops_mat.get("Pedra Rúnica", 0) + random.randint(1, 2)

        equip_drop = None
        if self.chefe or random.random() < 0.12:
            indice_max = min(len(RECEITAS_FORJA), 3 + andar)
            receitas_pool = RECEITAS_FORJA[:indice_max]
            receita = random.choice(receitas_pool)
            nivel_eq = max(1, 1 + (andar // 3))
            equip_drop = criar_equipamento_da_receita(receita, nivel_forja=nivel_eq)

        return drops_mat, equip_drop