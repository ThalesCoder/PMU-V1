import random


class UtilityAI:
    """
    Avalia ações básicas, ações de objetivo (Proteger o Selo) e habilidades especiais considerando:
    - Estado interno (HP%, escudo, classe, personalidade, equipamentos)
    - Modificador ambiental/objetivo do andar (névoa, veneno, emboscada, sangue, defesa, chefe duplo)
    - Talentos ocultos despertos e Aura de Liderança
    - Laços ativos, Fúria Vingadora, Choque de Luto e Trauma persistente
    - Contexto tático e Diretriz do Mestre
    """

    @staticmethod
    def avaliar_acoes(heroi, esquadrao, inimigos, ordem_mestre, aliado_morreu, contexto_andar=None):
        ctx = contexto_andar or {}
        mod_chave = ctx.get("modificador", "padrao")
        emboscada_recente = ctx.get("emboscada_recente", False)
        selo = ctx.get("selo")

        vivos_aliados = [a for a in esquadrao if a.vivo]
        vivos_inimigos = [i for i in inimigos if i.vivo]
        hp_pct = heroi.hp / heroi.hp_max_total
        hp_efetivo_pct = min(1.0, (heroi.hp + heroi.escudo) / heroi.hp_max_total)

        bonus_atk_eq = heroi.bonus_atk_equip
        bonus_def_eq = heroi.bonus_def_equip
        bonus_aggro_eq = heroi.bonus_aggro_equip
        trauma_nv = heroi.trauma["nivel"] if (heroi.trauma and not heroi.possui_talento("inquebravel")) else 0
        ofensivo_extra = 12.0 if heroi.determinacao_inquebravel else 0.0
        e_tatico = heroi.possui_talento("tatico")

        candidatas = []

        # --------------------------------------------------
        # 1. ATAQUE PADRÃO
        # --------------------------------------------------
        if e_tatico:
            alvo_fraco = max(
                vivos_inimigos,
                key=lambda x: (
                    (1 if x.def_reduzida_turnos > 0 else 0),
                    (1 if x.hp / x.hp_max < 0.35 else 0),
                    -x.hp,
                )
            )
        else:
            alvo_fraco = min(vivos_inimigos, key=lambda x: x.hp)

        alvo_fraco_pct = alvo_fraco.hp / alvo_fraco.hp_max
        score_ataque = 48.0 + min(10.0, bonus_atk_eq * 0.4) + ofensivo_extra
        if heroi.classe in ("Arqueiro", "Mago"):
            score_ataque += 12.0
        if alvo_fraco_pct < 0.30:
            score_ataque += 25.0
        if heroi.possui_talento("executor") and alvo_fraco_pct < 0.45:
            score_ataque += 18.0 + (8.0 if mod_chave == "sangue" else 0.0)
        if heroi.possui_talento("frenesi"):
            score_ataque += 14.0
        if heroi.furia_vinganca:
            score_ataque += 12.0

        if mod_chave == "nevoa" and not e_tatico:
            score_ataque -= 6.0
        elif mod_chave == "veneno":
            score_ataque += 8.0
        elif mod_chave == "sangue":
            score_ataque += 10.0

        if ordem_mestre == "2":
            score_ataque += 18.0
        elif ordem_mestre == "3":
            score_ataque -= 12.0
        score_ataque += random.uniform(-3.0, 3.0)
        candidatas.append(("Ataque Padrão", score_ataque, alvo_fraco))

        # --------------------------------------------------
        # 2. GOLPE IMPRUDENTE (+35% ATK, -25% DEF)
        # --------------------------------------------------
        alvo_forte = max(vivos_inimigos, key=lambda x: x.hp)
        score_imprudente = 36.0 + min(10.0, bonus_atk_eq * 0.5) + ofensivo_extra
        if heroi.personalidade == "Impulsivo":
            score_imprudente += 32.0
        elif heroi.personalidade == "Corajoso" and hp_pct < 0.55:
            score_imprudente += 26.0
        elif heroi.personalidade in ("Cauteloso", "Covarde"):
            score_imprudente -= 20.0

        if heroi.possui_talento("frenesi"):
            score_imprudente += 14.0
        if heroi.furia_vinganca:
            score_imprudente += 24.0
        elif trauma_nv > 0 and heroi.personalidade == "Impulsivo":
            score_imprudente += 12.0 * trauma_nv

        if mod_chave == "nevoa":
            score_imprudente -= (4.0 if e_tatico else 12.0)
        elif mod_chave == "veneno":
            score_imprudente += 8.0
        elif mod_chave == "sangue":
            score_imprudente += 14.0
        elif mod_chave == "defesa":
            score_imprudente -= 10.0

        if (hp_efetivo_pct < 0.35
                and heroi.personalidade not in ("Impulsivo", "Corajoso")
                and not heroi.furia_vinganca
                and not heroi.possui_talento("inquebravel")):
            score_imprudente -= 25.0
        if ordem_mestre == "2":
            score_imprudente += 20.0
        score_imprudente += random.uniform(-3.0, 3.0)
        candidatas.append(("Golpe Imprudente", score_imprudente, alvo_forte))

        # --------------------------------------------------
        # 3. POSTURA DEFENSIVA (+45% DEF, +12% HP)
        # --------------------------------------------------
        urgencia_sobrevivencia = 85.0 * ((1.0 - hp_efetivo_pct) ** 1.8)
        score_defesa = urgencia_sobrevivencia
        if heroi.personalidade == "Cauteloso":
            score_defesa += 22.0
        elif heroi.personalidade == "Impulsivo":
            score_defesa -= 15.0
        if bonus_def_eq >= 8:
            score_defesa += 4.0
        if heroi.possui_talento("sobrevivencia") and hp_pct < 0.40:
            score_defesa += 12.0

        if mod_chave == "nevoa":
            score_defesa += 6.0
        elif mod_chave == "veneno":
            score_defesa += 10.0
        elif mod_chave == "sangue":
            score_defesa -= 10.0
        elif mod_chave == "defesa" and hp_pct < 0.60:
            score_defesa += 8.0
        if emboscada_recente and hp_pct < 0.75:
            score_defesa += 10.0

        if heroi.furia_vinganca:
            score_defesa -= 16.0
        elif not heroi.possui_talento("inquebravel"):
            if heroi.choque_luto:
                score_defesa += 16.0
            if trauma_nv > 0:
                score_defesa += 8.0 * trauma_nv

        if ordem_mestre == "3":
            score_defesa += 24.0
        elif ordem_mestre == "2":
            score_defesa -= 15.0
        score_defesa += random.uniform(-3.0, 3.0)
        candidatas.append(("Postura Defensiva", score_defesa, heroi))

        # --------------------------------------------------
        # 4. CURAR / SOCORRER ALIADO
        # --------------------------------------------------
        limite_cura = 0.94 if mod_chave == "veneno" else 0.85
        feridos = [a for a in vivos_aliados if (a.hp / a.hp_max_total) < limite_cura]
        if feridos:
            mais_ferido = max(
                feridos,
                key=lambda a: (1.0 - (a.hp / a.hp_max_total)) + (0.09 * heroi.obter_nivel_laco(a))
            )
            ferido_pct = mais_ferido.hp / mais_ferido.hp_max_total
            nv_laco_cura = heroi.obter_nivel_laco(mais_ferido)
            urgencia_cura = 105.0 * ((1.0 - ferido_pct) ** 1.5)

            if heroi.classe == "Clérigo":
                score_cura = urgencia_cura + 25.0 + (9.0 * nv_laco_cura)
                if mod_chave == "veneno":
                    score_cura += 22.0
            else:
                score_cura = urgencia_cura - 38.0 + (12.0 * nv_laco_cura)
                if mod_chave == "veneno":
                    score_cura += 12.0

            if emboscada_recente and ferido_pct < 0.70:
                score_cura += 12.0
            if heroi.personalidade == "Impulsivo":
                score_cura -= 15.0
            score_cura += random.uniform(-3.0, 3.0)
            candidatas.append(("Curar Aliado", score_cura, mais_ferido))

        # --------------------------------------------------
        # 5. PROTEGER ALIADO
        # --------------------------------------------------
        outros_feridos = [a for a in vivos_aliados if a.id != heroi.id and (a.hp / a.hp_max_total) < 0.50]
        if outros_feridos:
            alvo_proteger = max(
                outros_feridos,
                key=lambda a: (1.0 - (a.hp / a.hp_max_total)) + (0.12 * heroi.obter_nivel_laco(a))
            )
            aliado_pct = alvo_proteger.hp / alvo_proteger.hp_max_total
            nv_laco_prot = heroi.obter_nivel_laco(alvo_proteger)
            score_proteger = 68.0 * (1.0 - aliado_pct) + (14.0 * nv_laco_prot)

            if heroi.classe == "Guerreiro":
                score_proteger += 24.0
            if bonus_aggro_eq > 0:
                score_proteger += 10.0 * bonus_aggro_eq
            if heroi.possui_talento("lideranca"):
                score_proteger += 12.0
            if heroi.personalidade == "Corajoso":
                score_proteger += 16.0
            elif heroi.personalidade == "Covarde":
                score_proteger -= 30.0

            if mod_chave == "nevoa":
                score_proteger -= 8.0
            elif mod_chave == "chefe_duplo":
                score_proteger += 10.0
            if emboscada_recente:
                score_proteger += 14.0

            if trauma_nv > 0 and heroi.personalidade in ("Corajoso", "Cauteloso"):
                score_proteger += 8.0 * trauma_nv
            elif trauma_nv > 0 and heroi.personalidade == "Covarde":
                score_proteger -= 10.0 * trauma_nv

            score_proteger -= 45.0 * (1.0 - hp_efetivo_pct)
            if ordem_mestre == "3":
                score_proteger += 15.0
            score_proteger += random.uniform(-3.0, 3.0)
            candidatas.append(("Proteger Aliado", score_proteger, alvo_proteger))

        # --------------------------------------------------
        # 5b. PROTEGER O SELO (Exclusiva da Missão de Defesa)
        # --------------------------------------------------
        if mod_chave == "defesa" and selo and selo["hp"] > 0:
            selo_pct = selo["hp"] / selo["hp_max"]
            score_selo = 44.0 + (68.0 * (1.0 - selo_pct))
            if selo_pct < 0.50:
                score_selo += 24.0
            if heroi.classe == "Guerreiro":
                score_selo += 22.0
            if bonus_aggro_eq > 0:
                score_selo += 10.0 * bonus_aggro_eq
            if heroi.possui_talento("lideranca"):
                score_selo += 12.0
            if heroi.personalidade == "Corajoso":
                score_selo += 16.0
            elif heroi.personalidade == "Cauteloso":
                score_selo += 6.0
            elif heroi.personalidade == "Impulsivo":
                score_selo -= 10.0
            elif heroi.personalidade == "Covarde":
                score_selo -= 25.0

            if not heroi.possui_talento("inquebravel"):
                score_selo -= 40.0 * (1.0 - hp_efetivo_pct)
            if ordem_mestre == "3":
                score_selo += 18.0
            elif ordem_mestre == "2":
                score_selo -= 14.0
            score_selo += random.uniform(-3.0, 3.0)
            candidatas.append(("Proteger o Selo", score_selo, None))

        # --------------------------------------------------
        # 6. HESITAR / PÂNICO (Vontade Inquebrável é imune)
        # --------------------------------------------------
        if not heroi.possui_talento("inquebravel"):
            score_panico = 95.0 * ((1.0 - hp_efetivo_pct) ** 2.2)
            if heroi.personalidade == "Covarde":
                score_panico += 32.0
            elif heroi.personalidade == "Corajoso":
                score_panico -= 30.0

            score_panico -= min(12.0, (bonus_atk_eq + bonus_def_eq) * 0.35)
            score_panico -= 6.0 * heroi.maior_nivel_laco_ativo

            if heroi.lider_presente:
                score_panico -= 10.0
            if heroi.possui_talento("sobrevivencia") and hp_pct < 0.40:
                score_panico -= 25.0

            if emboscada_recente:
                score_panico += 12.0
            if mod_chave == "chefe_duplo":
                score_panico += (10.0 if heroi.personalidade == "Covarde" else 4.0)
            if mod_chave == "veneno":
                score_panico += 6.0
            if mod_chave == "nevoa":
                score_panico += 4.0

            if heroi.furia_vinganca:
                score_panico -= 28.0
            else:
                if heroi.choque_luto:
                    score_panico += 26.0
                if trauma_nv > 0:
                    peso_trauma = 6.0 if heroi.personalidade == "Corajoso" else 11.0
                    score_panico += peso_trauma * trauma_nv

            if aliado_morreu:
                score_panico += 14.0
            if ordem_mestre in ("2", "3"):
                score_panico -= 12.0
            score_panico += random.uniform(-3.0, 3.0)
            candidatas.append(("Hesitar (Pânico)", score_panico, None))

        # --------------------------------------------------
        # 7. HABILIDADES ESPECIAIS DA CLASSE (CD == 0)
        # --------------------------------------------------
        candidatas.extend(
            UtilityAI._avaliar_habilidades_classe(
                heroi, vivos_aliados, vivos_inimigos, ordem_mestre, hp_efetivo_pct, ctx
            )
        )

        candidatas.sort(key=lambda item: item[1], reverse=True)
        return candidatas

    @staticmethod
    def _avaliar_habilidades_classe(heroi, vivos_aliados, vivos_inimigos, ordem_mestre, hp_efetivo_pct, ctx):
        opcoes = []
        mod_chave = ctx.get("modificador", "padrao")
        emboscada_recente = ctx.get("emboscada_recente", False)
        selo = ctx.get("selo")

        bonus_atk_eq = heroi.bonus_atk_equip
        bonus_def_eq = heroi.bonus_def_equip
        bonus_aggro_eq = heroi.bonus_aggro_equip
        qtd_inimigos = len(vivos_inimigos)
        bonus_furia = (16.0 if heroi.furia_vinganca else 0.0) + (12.0 if heroi.determinacao_inquebravel else 0.0)
        bonus_tatico = 14.0 if heroi.possui_talento("tatico") else 0.0
        bonus_ofensivo_mod = 10.0 if mod_chave == "sangue" else (6.0 if mod_chave == "veneno" else 0.0)

        # --- GUERREIRO ---
        if heroi.classe == "Guerreiro":
            if heroi.habilidade_pronta("Golpe Esmagador"):
                alvo = max(
                    vivos_inimigos,
                    key=lambda x: (1 if x.def_reduzida_turnos == 0 else 0, x.defesa_efetiva, x.hp)
                )
                score = 56.0 + min(10.0, bonus_atk_eq * 0.45) + bonus_furia + bonus_tatico + bonus_ofensivo_mod
                if alvo.defesa_efetiva >= 8 and alvo.def_reduzida_turnos == 0:
                    score += 20.0
                elif alvo.def_reduzida_turnos > 0:
                    score -= 18.0
                if alvo.chefe:
                    score += 14.0 + (10.0 if mod_chave == "chefe_duplo" else 0.0)
                if mod_chave == "nevoa" and not heroi.possui_talento("tatico"):
                    score -= 6.0
                if heroi.personalidade == "Impulsivo":
                    score += 12.0
                elif heroi.personalidade == "Corajoso":
                    score += 8.0
                elif heroi.personalidade == "Covarde":
                    score -= 10.0
                if hp_efetivo_pct < 0.30 and not heroi.furia_vinganca:
                    score -= 15.0
                if ordem_mestre == "2":
                    score += 18.0
                elif ordem_mestre == "3":
                    score -= 10.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Golpe Esmagador", score, alvo))

            if heroi.habilidade_pronta("Bastião de Ferro"):
                score = 70.0 * ((1.0 - hp_efetivo_pct) ** 1.3)
                outros_em_perigo = [
                    a for a in vivos_aliados if a.id != heroi.id and (a.hp / a.hp_max_total) < 0.55
                ]
                if outros_em_perigo:
                    score += 34.0
                    if any(a.classe in ("Mago", "Arqueiro", "Clérigo") for a in outros_em_perigo):
                        score += 16.0
                    max_laco = max((heroi.obter_nivel_laco(a) for a in outros_em_perigo), default=0)
                    score += 12.0 * max_laco
                if mod_chave == "defesa" and selo and selo["hp"] > 0:
                    score += 22.0 + (18.0 if selo["hp"] / selo["hp_max"] < 0.50 else 0.0)
                elif mod_chave == "chefe_duplo":
                    score += 12.0
                if emboscada_recente:
                    score += 18.0
                if mod_chave == "sangue":
                    score -= 8.0
                score += 8.0 * max(0, qtd_inimigos - 1)
                score += 8.0 * bonus_aggro_eq
                if heroi.possui_talento("lideranca"):
                    score += 12.0
                if bonus_def_eq >= 6:
                    score += 6.0
                if heroi.personalidade == "Corajoso":
                    score += 16.0
                elif heroi.personalidade == "Cauteloso":
                    score += 18.0
                elif heroi.personalidade == "Impulsivo":
                    score -= 18.0
                elif heroi.personalidade == "Covarde":
                    score -= 20.0
                if heroi.furia_vinganca:
                    score -= 14.0
                if ordem_mestre == "3":
                    score += 24.0
                elif ordem_mestre == "2":
                    score -= 16.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Bastião de Ferro", score, heroi))

        # --- ARQUEIRO ---
        elif heroi.classe == "Arqueiro":
            if heroi.habilidade_pronta("Tiro Perfurante"):
                alvo = max(
                    vivos_inimigos,
                    key=lambda x: (
                        x.defesa_efetiva * 2.2
                        + (15.0 if x.hp / x.hp_max < 0.40 else 0.0)
                        + (10.0 if x.chefe else 0.0)
                    )
                )
                score = 55.0 + min(12.0, bonus_atk_eq * 0.45) + bonus_furia + bonus_tatico + bonus_ofensivo_mod
                score += min(26.0, alvo.defesa_efetiva * 2.2)
                if mod_chave == "nevoa":
                    score += 8.0
                elif mod_chave == "chefe_duplo":
                    score += 12.0
                if alvo.hp / alvo.hp_max < 0.40:
                    score += 18.0
                if heroi.possui_talento("executor") and (alvo.hp / alvo.hp_max) < 0.45:
                    score += 14.0
                if alvo.chefe:
                    score += 10.0
                if heroi.personalidade == "Impulsivo":
                    score += 8.0
                elif heroi.personalidade == "Cauteloso":
                    score += 6.0
                if ordem_mestre == "2":
                    score += 16.0
                elif ordem_mestre == "3":
                    score -= 8.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Tiro Perfurante", score, alvo))

            if heroi.habilidade_pronta("Saraivada de Flechas"):
                score = 22.0 + (22.0 * qtd_inimigos) + bonus_furia + bonus_tatico + bonus_ofensivo_mod
                if mod_chave in ("nevoa", "defesa", "chefe_duplo"):
                    score += 10.0
                if bonus_atk_eq >= 8:
                    score += 6.0
                if heroi.personalidade == "Impulsivo":
                    score += 10.0
                if ordem_mestre == "2":
                    score += 16.0
                elif ordem_mestre == "3":
                    score -= 12.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Saraivada de Flechas", score, None))

        # --- MAGO ---
        elif heroi.classe == "Mago":
            if heroi.habilidade_pronta("Bola de Fogo"):
                def_media = sum(i.defesa_efetiva for i in vivos_inimigos) / qtd_inimigos
                score = 25.0 + (23.0 * qtd_inimigos) + bonus_furia + bonus_tatico + bonus_ofensivo_mod
                if mod_chave in ("nevoa", "defesa", "chefe_duplo"):
                    score += 10.0
                if def_media >= 7:
                    score += 10.0
                if heroi.personalidade == "Impulsivo":
                    score += 14.0
                elif heroi.personalidade == "Corajoso":
                    score += 8.0
                elif heroi.personalidade == "Cauteloso":
                    score -= 6.0
                if ordem_mestre == "2":
                    score += 18.0
                elif ordem_mestre == "3":
                    score -= 14.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Bola de Fogo", score, None))

            if heroi.habilidade_pronta("Barreira Arcana"):
                sem_escudo = [a for a in vivos_aliados if a.escudo == 0]
                if sem_escudo:
                    alvo = max(
                        sem_escudo,
                        key=lambda a: (
                            (1.0 - (a.hp / a.hp_max_total))
                            + (0.14 if a.id == heroi.id else 0.0)
                            + (0.10 * heroi.obter_nivel_laco(a))
                        )
                    )
                    alvo_pct = alvo.hp / alvo.hp_max_total
                    nv_laco_barreira = heroi.obter_nivel_laco(alvo)
                    score = 100.0 * ((1.0 - alvo_pct) ** 1.4) + (10.0 * nv_laco_barreira)
                    if mod_chave == "veneno":
                        score -= 10.0
                    elif mod_chave in ("chefe_duplo", "defesa"):
                        score += 10.0
                    elif mod_chave == "nevoa":
                        score += 6.0
                    if emboscada_recente:
                        score += 16.0
                    if alvo.id == heroi.id and alvo_pct < 0.65:
                        score += 18.0
                    if alvo_pct < 0.60:
                        score += 18.0
                    elif qtd_inimigos >= 2 and alvo.classe in ("Mago", "Arqueiro"):
                        score += 22.0
                    if heroi.personalidade == "Cauteloso":
                        score += 22.0
                    elif heroi.personalidade == "Corajoso":
                        score += 6.0
                    elif heroi.personalidade == "Impulsivo":
                        score -= 18.0
                    if heroi.furia_vinganca:
                        score -= 12.0
                    if ordem_mestre == "3":
                        score += 24.0
                    elif ordem_mestre == "2":
                        score -= 16.0
                    score += random.uniform(-3.0, 3.0)
                    opcoes.append(("Barreira Arcana", score, alvo))

        # --- CLÉRIGO ---
        elif heroi.classe == "Clérigo":
            if heroi.habilidade_pronta("Luz Restauradora"):
                limite_luz = 0.94 if mod_chave == "veneno" else 0.85
                feridos = [a for a in vivos_aliados if (a.hp / a.hp_max_total) < limite_luz]
                if feridos:
                    dano_equipe = sum(1.0 - (a.hp / a.hp_max_total) for a in vivos_aliados)
                    max_laco_feridos = max((heroi.obter_nivel_laco(a) for a in feridos), default=0)
                    score = 18.0 + (62.0 * dano_equipe) + (8.0 * max_laco_feridos)
                    if mod_chave == "veneno":
                        score += 24.0
                    elif mod_chave == "defesa":
                        score += 10.0
                    if emboscada_recente:
                        score += 16.0
                    if heroi.possui_talento("lideranca"):
                        score += 12.0
                    if len(feridos) >= 2:
                        score += 18.0
                    else:
                        score -= (6.0 if mod_chave == "veneno" else 18.0)
                    if heroi.personalidade == "Cauteloso":
                        score += 10.0
                    elif heroi.personalidade == "Impulsivo":
                        score -= 12.0
                    if ordem_mestre == "3":
                        score += 18.0
                    elif ordem_mestre == "2":
                        score -= 10.0
                    score += random.uniform(-3.0, 3.0)
                    opcoes.append(("Luz Restauradora", score, None))

            if heroi.habilidade_pronta("Julgamento Sagrado"):
                alvo = min(vivos_inimigos, key=lambda x: x.hp)
                feridos_moderados = [
                    a for a in vivos_aliados if 0.35 <= (a.hp / a.hp_max_total) < 0.88
                ]
                score = 50.0 + min(8.0, bonus_atk_eq * 0.35) + bonus_furia + bonus_tatico + bonus_ofensivo_mod
                if mod_chave == "nevoa":
                    score += 8.0
                elif mod_chave == "veneno":
                    score += 8.0
                if feridos_moderados:
                    score += 24.0
                if alvo.hp / alvo.hp_max < 0.35:
                    score += 12.0
                if heroi.possui_talento("executor") and (alvo.hp / alvo.hp_max) < 0.45:
                    score += 12.0
                if heroi.personalidade == "Corajoso":
                    score += 12.0
                elif heroi.personalidade == "Impulsivo":
                    score += 8.0
                if ordem_mestre == "2":
                    score += 12.0
                elif ordem_mestre == "3":
                    score += 5.0
                score += random.uniform(-3.0, 3.0)
                opcoes.append(("Julgamento Sagrado", score, alvo))

        return opcoes