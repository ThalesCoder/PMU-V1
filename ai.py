from data import CLASSES, PERSONALIDADES, obter_laco
from game import bonus_score_foco


class UtilityAI:
    @staticmethod
    def avaliar_acoes(
        heroi,
        esquadrao,
        inimigos,
        diretriz="equilibrado",
        mortes_na_missao=0,
        modificador_id="padrao",
        foco_modo=None,
    ):
        """Pontua ações possíveis para o herói e devolve lista ordenada (maior score primeiro)."""
        vivos_ini = [i for i in inimigos if i.vivo and i.hp > 0]
        vivos_ali = [a for a in esquadrao if a.vivo and a.hp > 0]
        if not vivos_ini:
            return []

        pers = PERSONALIDADES.get(heroi.personalidade, PERSONALIDADES["Corajoso"])
        ratio_hp = heroi.hp / max(1, heroi.hp_max_combate)
        opcoes = []

        # Modificadores de diretriz
        d_atk = {"ofensiva": 18, "equilibrado": 4, "defensiva": -8, "preservar": -16}.get(diretriz, 0)
        d_def = {"ofensiva": -10, "equilibrado": 2, "defensiva": 16, "preservar": 28}.get(diretriz, 0)
        d_sup = {"ofensiva": -6, "equilibrado": 5, "defensiva": 14, "preservar": 22}.get(diretriz, 0)

        # Penalidade/bônus por modificador de andar
        mod_escudo_bias = -15 if modificador_id == "veneno" else 0
        mod_atk_bias = 12 if modificador_id == "sangue" else 0
        mod_skill_bias = 10 if modificador_id == "nevoa" else 0
        estresse_mortes = mortes_na_missao * 5

        for alvo in vivos_ini:
            ratio_ini = alvo.hp / max(1, alvo.hp_max)
            foco_bonus = bonus_score_foco(alvo, vivos_ini, foco_modo)
            bonus_exec = 14 if (heroi.talento_oculto == "executor" and ratio_ini < 0.40) else 0
            bonus_finalizar = 16 if ratio_ini <= 0.30 else (8 if ratio_ini <= 0.50 else 0)
            bonus_chefe = 6 if alvo.chefe else 0
            bonus_furia = 10 if getattr(heroi, "furia_vingadora", 0) > 0 else 0

            # Ataque básico
            score_atk = (
                42.0
                + pers["atk_bias"]
                + d_atk
                + mod_atk_bias
                + bonus_finalizar
                + bonus_exec
                + bonus_chefe
                + bonus_furia
                + foco_bonus
            )
            opcoes.append({
                "acao": "ataque_basico",
                "alvo": alvo,
                "score": round(score_atk, 1),
                "motivo": f"Atacar {alvo.nome}" + (" [FOCO]" if foco_bonus > 0 else ""),
            })

            # Habilidade ofensiva de classe
            if heroi.cooldown_habilidade == 0 and heroi.classe in ("Guerreiro", "Arqueiro", "Mago"):
                bonus_tatico = 12 if heroi.talento_oculto == "tatico" else 0
                bonus_classe = 0
                if heroi.classe == "Mago":
                    bonus_classe = min(22, len(vivos_ini) * 8)
                elif heroi.classe == "Arqueiro" and alvo.defesa >= 7:
                    bonus_classe = 14
                elif heroi.classe == "Guerreiro" and ratio_hp < 0.70:
                    bonus_classe = 14

                score_hab = (
                    56.0
                    + pers["atk_bias"]
                    + d_atk
                    + mod_atk_bias
                    + mod_skill_bias
                    + bonus_tatico
                    + bonus_classe
                    + bonus_finalizar
                    + bonus_exec
                    + bonus_chefe
                    + foco_bonus
                )
                opcoes.append({
                    "acao": "habilidade",
                    "alvo": alvo,
                    "score": round(score_hab, 1),
                    "motivo": f"{CLASSES[heroi.classe]['habilidade_nome']} em {alvo.nome}" + (" [FOCO]" if foco_bonus > 0 else ""),
                })

        # Habilidade de suporte/cura do Clérigo
        if heroi.cooldown_habilidade == 0 and heroi.classe == "Clérigo":
            mais_ferido = min(vivos_ali, key=lambda a: a.hp / max(1, a.hp_max_combate))
            r_ferido = mais_ferido.hp / max(1, mais_ferido.hp_max_combate)
            laco_val = obter_laco(heroi.lacos, heroi.id, mais_ferido.id)
            bonus_laco = max(-10, min(18, laco_val * 0.25))
            urgencia = (1.0 - r_ferido) * 65.0
            score_cura = 38.0 + urgencia + pers["sup_bias"] + d_sup + bonus_laco + mod_skill_bias
            opcoes.append({
                "acao": "habilidade",
                "alvo": mais_ferido,
                "score": round(score_cura, 1),
                "motivo": f"Bênção de Luz em {mais_ferido.nome}",
            })

        # Defender (erguer guarda + escudo)
        urgencia_def = (1.0 - ratio_hp) * 48.0
        bonus_sobrev = 14 if (heroi.talento_oculto == "sobrevivencia" and ratio_hp < 0.45) else 0
        score_def = (
            26.0
            + urgencia_def
            + pers["def_bias"]
            + d_def
            + mod_escudo_bias
            + estresse_mortes
            + bonus_sobrev
        )
        opcoes.append({
            "acao": "defender",
            "alvo": heroi,
            "score": round(score_def, 1),
            "motivo": "Postura defensiva (+Escudo)",
        })

        # Suporte / acalmar aliado traumatizado ou ferido
        outros = [a for a in vivos_ali if a.id != heroi.id]
        if outros:
            carente = max(
                outros,
                key=lambda a: (a.trauma * 0.7) + (1.0 - a.hp / max(1, a.hp_max_combate)) * 55,
            )
            laco_c = obter_laco(heroi.lacos, heroi.id, carente.id)
            bonus_laco_s = max(-8, min(15, laco_c * 0.2))
            r_c = carente.hp / max(1, carente.hp_max_combate)
            if r_c < 0.65 or carente.trauma >= 35:
                score_sup = (
                    24.0
                    + (1.0 - r_c) * 30.0
                    + carente.trauma * 0.30
                    + pers["sup_bias"]
                    + d_sup
                    + bonus_laco_s
                    + estresse_mortes * 0.5
                )
                opcoes.append({
                    "acao": "suporte",
                    "alvo": carente,
                    "score": round(score_sup, 1),
                    "motivo": f"Apoiar {carente.nome} (+HP/-Trauma)",
                })

        opcoes.sort(key=lambda x: x["score"], reverse=True)
        return opcoes
