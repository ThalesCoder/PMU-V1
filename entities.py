import random
import uuid

from data import (
    CLASSES,
    LIMITE_INVENTARIO_HEROI,
    INIMIGOS_BASE,
    RECEITAS_FORJA,
    REQUISITOS_PROMOCAO,
    TALENTOS_OCULTOS,
)


class Equipamento:
    def __init__(
        self,
        nome,
        slot,
        raridade="Comum",
        bonus_hp=0,
        bonus_atk=0,
        bonus_def=0,
        item_id=None,
        desc="",
    ):
        self.id = item_id or uuid.uuid4().hex[:8]
        self.nome = nome
        self.slot = slot  # "arma" ou "armadura"
        self.raridade = raridade
        self.bonus_hp = int(bonus_hp)
        self.bonus_atk = int(bonus_atk)
        self.bonus_def = int(bonus_def)
        self.desc = desc

    def resumo_bonus(self):
        partes = []
        if self.bonus_hp:
            partes.append(f"+{self.bonus_hp} HP")
        if self.bonus_atk:
            partes.append(f"+{self.bonus_atk} ATK")
        if self.bonus_def:
            partes.append(f"+{self.bonus_def} DEF")
        return ", ".join(partes) if partes else "Sem bônus"

    def to_dict(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "slot": self.slot,
            "raridade": self.raridade,
            "bonus_hp": self.bonus_hp,
            "bonus_atk": self.bonus_atk,
            "bonus_def": self.bonus_def,
            "desc": self.desc,
        }

    @classmethod
    def from_dict(cls, d):
        return cls(
            nome=d["nome"],
            slot=d["slot"],
            raridade=d.get("raridade", "Comum"),
            bonus_hp=d.get("bonus_hp", 0),
            bonus_atk=d.get("bonus_atk", 0),
            bonus_def=d.get("bonus_def", 0),
            item_id=d.get("id"),
            desc=d.get("desc", ""),
        )


def criar_equipamento_da_receita(receita_id, rng=None):
    spec = RECEITAS_FORJA[receita_id]
    r = rng or random
    var_atk = r.randint(0, 2) if spec["bonus_atk"] > 0 else 0
    var_def = r.randint(0, 1) if spec["bonus_def"] > 0 else 0
    var_hp = r.randint(0, 6) if spec["bonus_hp"] > 0 else 0
    return Equipamento(
        nome=spec["nome"],
        slot=spec["slot"],
        raridade=spec["raridade"],
        bonus_hp=spec["bonus_hp"] + var_hp,
        bonus_atk=spec["bonus_atk"] + var_atk,
        bonus_def=spec["bonus_def"] + var_def,
        desc=f"Forjado ({spec['raridade']})",
    )


class Heroi:
    def __init__(
        self,
        nome,
        classe,
        personalidade="Corajoso",
        estrelas=1,
        potencial=1.0,
        heroi_id=None,
        nivel=1,
        xp=0,
        hp_base=None,
        atk_base=None,
        defesa_base=None,
        lacos=None,
        trauma=0,
        talento_oculto=None,
        despertado=False,
        equip_arma=None,
        equip_armadura=None,
        inventario=None,
        abates=0,
        missoes_sobrevividas=0,
    ):
        base = CLASSES[classe]
        mult = 1.0 + (estrelas - 1) * 0.22

        self.id = heroi_id or uuid.uuid4().hex[:8]
        self.nome = nome
        self.classe = classe
        self.personalidade = personalidade
        self.estrelas = max(1, min(6, int(estrelas)))
        self.potencial = round(float(potencial), 2)
        self.nivel = int(nivel)
        self.xp = int(xp)

        self.hp_base = int(hp_base if hp_base is not None else round(base["hp"] * mult))
        self.atk_base = int(atk_base if atk_base is not None else round(base["atk"] * mult))
        self.defesa_base = int(defesa_base if defesa_base is not None else round(base["defesa"] * mult))

        self.lacos = dict(lacos) if lacos else {}
        self.trauma = max(0, min(100, int(trauma)))
        self.choque = 0
        self.furia_vingadora = 0
        self.talento_oculto = talento_oculto
        self.despertado = bool(despertado)

        self.equip_arma = equip_arma
        self.equip_armadura = equip_armadura
        self.inventario = list(inventario) if inventario else []

        self.abates = int(abates)
        self.missoes_sobrevividas = int(missoes_sobrevividas)

        # Estado volátil de combate
        self.vivo = True
        self.hp = self.hp_max
        self.escudo = 0
        self.cooldown_habilidade = 0
        self.atk_combate = self.atk
        self.defesa_combate = self.defesa
        self.hp_max_combate = self.hp_max
        self.em_panico = False
        self.quase_morte_ativado = False

    def _bonus_equip(self, attr):
        total = 0
        for eq in (self.equip_arma, self.equip_armadura):
            if eq is not None:
                total += getattr(eq, attr, 0)
        return total

    @property
    def hp_max(self):
        bonus_tal = 15 if self.talento_oculto == "inquebravel" else 0
        return max(20, self.hp_base + self._bonus_equip("bonus_hp") + bonus_tal)

    @property
    def atk(self):
        return max(1, self.atk_base + self._bonus_equip("bonus_atk"))

    @property
    def defesa(self):
        bonus_tal = 5 if self.talento_oculto == "aco" else 0
        return max(0, self.defesa_base + self._bonus_equip("bonus_def") + bonus_tal)

    def poder_combate(self):
        return int(round(self.hp_max * 0.4 + self.atk * 3.0 + self.defesa * 2.2))

    def preparar_combate(self):
        self.vivo = True
        self.hp_max_combate = self.hp_max
        self.hp = self.hp_max
        self.escudo = 0
        self.cooldown_habilidade = 0
        self.atk_combate = self.atk
        self.defesa_combate = self.defesa
        self.em_panico = False
        self.quase_morte_ativado = False
        if self.talento_oculto == "lideranca":
            self.atk_combate = int(round(self.atk_combate * 1.08))
            self.defesa_combate = int(round(self.defesa_combate * 1.08))

    def restaurar_pos_combate(self):
        self.escudo = 0
        self.cooldown_habilidade = 0
        self.em_panico = False
        self.choque = 0
        self.furia_vingadora = 0
        self.quase_morte_ativado = False
        if self.vivo:
            self.hp = self.hp_max
        self.atk_combate = self.atk
        self.defesa_combate = self.defesa
        self.hp_max_combate = self.hp_max

    def xp_para_proximo_nivel(self):
        return 60 + (self.nivel - 1) * 45

    def ganhar_xp(self, qtd):
        self.xp += max(0, int(qtd))
        subiu = 0
        while self.xp >= self.xp_para_proximo_nivel():
            self.xp -= self.xp_para_proximo_nivel()
            self.nivel += 1
            fator = 0.8 + 0.4 * self.potencial
            self.hp_base += int(round(8 * fator))
            self.atk_base += int(round(2.5 * fator))
            self.defesa_base += int(round(1.5 * fator))
            subiu += 1
        if subiu > 0 and self.vivo:
            self.hp = self.hp_max
        return subiu

    def treinar(self, foco="equilibrado"):
        fator = (0.75 + 0.5 * self.potencial) * (1.0 + 0.08 * (self.estrelas - 1))
        if foco == "ataque":
            d_hp, d_atk, d_def = int(round(3 * fator)), int(round(3.5 * fator)), 1
        elif foco == "defesa":
            d_hp, d_atk, d_def = int(round(9 * fator)), 1, int(round(2.8 * fator))
        else:
            d_hp, d_atk, d_def = int(round(6 * fator)), int(round(2.2 * fator)), int(round(1.8 * fator))
        self.hp_base += max(1, d_hp)
        self.atk_base += max(1, d_atk)
        self.defesa_base += max(1, d_def)
        self.hp = self.hp_max
        subiu = self.ganhar_xp(35)
        return {"hp": max(1, d_hp), "atk": max(1, d_atk), "def": max(1, d_def), "subiu": subiu}

    def adicionar_item_inventario(self, item):
        if len(self.inventario) >= LIMITE_INVENTARIO_HEROI:
            return False, f"Mochila de {self.nome} cheia ({LIMITE_INVENTARIO_HEROI}/{LIMITE_INVENTARIO_HEROI})."
        self.inventario.append(item)
        return True, f"{item.nome} guardado na mochila de {self.nome}."

    def equipar(self, item, armazem=None):
        slot_attr = "equip_arma" if item.slot == "arma" else "equip_armadura"
        antigo = getattr(self, slot_attr)
        if item in self.inventario:
            self.inventario.remove(item)
        if armazem is not None and item in armazem:
            armazem.remove(item)
        setattr(self, slot_attr, item)
        if antigo is not None:
            if armazem is not None:
                armazem.append(antigo)
            elif len(self.inventario) < LIMITE_INVENTARIO_HEROI:
                self.inventario.append(antigo)
        self.hp = self.hp_max
        return True, f"{self.nome} equipou {item.nome}."

    def desequipar(self, slot, armazem):
        slot_attr = "equip_arma" if slot == "arma" else "equip_armadura"
        atual = getattr(self, slot_attr)
        if atual is None:
            return False, "Nada equipado nesse slot."
        setattr(self, slot_attr, None)
        armazem.append(atual)
        self.hp = min(self.hp, self.hp_max)
        return True, f"{atual.nome} devolvido ao armazém."

    def itens_totais(self):
        itens = []
        if self.equip_arma:
            itens.append(self.equip_arma)
        if self.equip_armadura:
            itens.append(self.equip_armadura)
        itens.extend(self.inventario)
        return itens

    def pode_promover(self, ouro, materiais):
        if self.estrelas >= 6:
            return False, "Já atingiu 6★ (máximo)."
        req = REQUISITOS_PROMOCAO[self.estrelas]
        if self.nivel < req["nivel"]:
            return False, f"Requer nível {req['nivel']} (atual: {self.nivel})."
        if ouro < req["ouro"]:
            return False, f"Ouro insuficiente (requer {req['ouro']})."
        for mat, qtd in req["materiais"].items():
            if materiais.get(mat, 0) < qtd:
                return False, f"Falta {mat} ({materiais.get(mat, 0)}/{qtd})."
        return True, "Pronto para promoção."

    def promover_estrelas(self, ouro, materiais):
        ok, msg = self.pode_promover(ouro, materiais)
        if not ok:
            return False, msg, ouro
        req = REQUISITOS_PROMOCAO[self.estrelas]
        ouro -= req["ouro"]
        for mat, qtd in req["materiais"].items():
            materiais[mat] = materiais.get(mat, 0) - qtd
        self.estrelas += 1
        self.hp_base = int(round(self.hp_base * 1.18))
        self.atk_base = int(round(self.atk_base * 1.18))
        self.defesa_base = int(round(self.defesa_base * 1.16))
        self.hp = self.hp_max
        return True, f"{self.nome} ascendeu para {self.estrelas}★!", ouro

    def aplicar_despertar(self, talento_id=None, rng=None):
        if self.despertado and self.talento_oculto:
            return False, f"{self.nome} já despertou {TALENTOS_OCULTOS[self.talento_oculto]['nome']}."
        r = rng or random
        if talento_id is None or talento_id not in TALENTOS_OCULTOS:
            talento_id = r.choice(list(TALENTOS_OCULTOS.keys()))
        self.talento_oculto = talento_id
        self.despertado = True
        self.hp = self.hp_max
        spec = TALENTOS_OCULTOS[talento_id]
        return True, f"✨ {self.nome} despertou o talento [{spec['nome']}]: {spec['desc']}"

    def absorver_sintese(self, sacrificado, rng=None):
        r = rng or random
        xp_ganho = 50 + sacrificado.estrelas * 45 + sacrificado.nivel * 15
        ganho_hp = 6 + sacrificado.estrelas * 4
        ganho_atk = 2 + sacrificado.estrelas * 2
        ganho_def = 1 + sacrificado.estrelas
        self.hp_base += ganho_hp
        self.atk_base += ganho_atk
        self.defesa_base += ganho_def
        subiu = self.ganhar_xp(xp_ganho)
        msg_desp = ""
        if not self.despertado and r.random() < (0.18 + 0.10 * sacrificado.estrelas):
            ok_d, txt_d = self.aplicar_despertar(rng=r)
            if ok_d:
                msg_desp = f" {txt_d}"
        return (
            f"{self.nome} absorveu {sacrificado.nome}: "
            f"+{ganho_hp} HP, +{ganho_atk} ATK, +{ganho_def} DEF, +{xp_ganho} XP"
            f"{f' (+{subiu} nível)' if subiu else ''}.{msg_desp}"
        )

    def to_dict(self):
        return {
            "id": self.id,
            "nome": self.nome,
            "classe": self.classe,
            "personalidade": self.personalidade,
            "estrelas": self.estrelas,
            "potencial": self.potencial,
            "nivel": self.nivel,
            "xp": self.xp,
            "hp_base": self.hp_base,
            "atk_base": self.atk_base,
            "defesa_base": self.defesa_base,
            "lacos": dict(self.lacos),
            "trauma": self.trauma,
            "talento_oculto": self.talento_oculto,
            "despertado": self.despertado,
            "equip_arma": self.equip_arma.to_dict() if self.equip_arma else None,
            "equip_armadura": self.equip_armadura.to_dict() if self.equip_armadura else None,
            "inventario": [i.to_dict() for i in self.inventario],
            "abates": self.abates,
            "missoes_sobrevividas": self.missoes_sobrevividas,
        }

    @classmethod
    def from_dict(cls, d):
        arma = Equipamento.from_dict(d["equip_arma"]) if d.get("equip_arma") else None
        armadura = Equipamento.from_dict(d["equip_armadura"]) if d.get("equip_armadura") else None
        inv = [Equipamento.from_dict(i) for i in d.get("inventario", [])]
        return cls(
            nome=d["nome"],
            classe=d["classe"],
            personalidade=d.get("personalidade", "Corajoso"),
            estrelas=d.get("estrelas", 1),
            potencial=d.get("potencial", 1.0),
            heroi_id=d.get("id"),
            nivel=d.get("nivel", 1),
            xp=d.get("xp", 0),
            hp_base=d.get("hp_base"),
            atk_base=d.get("atk_base"),
            defesa_base=d.get("defesa_base"),
            lacos=d.get("lacos", {}),
            trauma=d.get("trauma", 0),
            talento_oculto=d.get("talento_oculto"),
            despertado=d.get("despertado", False),
            equip_arma=arma,
            equip_armadura=armadura,
            inventario=inv,
            abates=d.get("abates", 0),
            missoes_sobrevividas=d.get("missoes_sobrevividas", 0),
        )


class Inimigo:
    def __init__(self, nome, tipo, hp_max, atk, defesa, chefe=False, inimigo_id=None):
        self.id = inimigo_id or uuid.uuid4().hex[:8]
        self.nome = nome
        self.tipo = tipo
        self.hp_max = int(hp_max)
        self.hp = int(hp_max)
        self.atk = int(atk)
        self.defesa = int(defesa)
        self.chefe = bool(chefe)
        self.vivo = True
        self.marco_spec = None
        self.furia_ativada = False


def criar_inimigos_andar(andar, modificador_id="padrao", rng=None):
    r = rng or random
    escala = 1.0 + (andar - 1) * 0.22
    inimigos = []

    if modificador_id == "chefe_duplo":
        for idx in range(2):
            base = r.choice(INIMIGOS_BASE)
            ini = Inimigo(
                nome=f"Campeão {base['nome']} {idx + 1}",
                tipo=base["tipo"],
                hp_max=int(round(base["hp"] * escala * 1.35)),
                atk=int(round(base["atk"] * escala * 1.15)),
                defesa=int(round(base["defesa"] * escala * 1.10)),
                chefe=True,
            )
            inimigos.append(ini)
        return inimigos

    if andar % 5 == 0:
        base_c = r.choice(INIMIGOS_BASE)
        chefe = Inimigo(
            nome=f"Guardião do Andar {andar}",
            tipo=base_c["tipo"],
            hp_max=int(round(base_c["hp"] * escala * 1.65)),
            atk=int(round(base_c["atk"] * escala * 1.18)),
            defesa=int(round(base_c["defesa"] * escala * 1.12)),
            chefe=True,
        )
        inimigos.append(chefe)
        for idx in range(2):
            sub = r.choice(INIMIGOS_BASE[:4])
            inimigos.append(
                Inimigo(
                    nome=f"{sub['nome']} {idx + 1}",
                    tipo=sub["tipo"],
                    hp_max=int(round(sub["hp"] * escala * 0.78)),
                    atk=int(round(sub["atk"] * escala * 0.85)),
                    defesa=int(round(sub["defesa"] * escala * 0.85)),
                )
            )
        return inimigos

    qtd = min(4, 2 + (andar // 3))
    for idx in range(qtd):
        base = r.choice(INIMIGOS_BASE)
        sufixo = f" {idx + 1}" if qtd > 1 else ""
        inimigos.append(
            Inimigo(
                nome=f"{base['nome']}{sufixo}",
                tipo=base["tipo"],
                hp_max=int(round(base["hp"] * escala)),
                atk=int(round(base["atk"] * escala)),
                defesa=int(round(base["defesa"] * escala)),
            )
        )
    return inimigos
