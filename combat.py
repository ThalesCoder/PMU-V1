import random
import time

from ai import UtilityAI
from data import (
    INIMIGOS_BASE,
    LIMITE_PONTOS_LACO,
    MAPA_COOLDOWN_HABILIDADES,
    MODIFICADORES_ANDAR,
    TALENTOS_OCULTOS,
    ajustar_laco,
    chance_erro_na_nevoa,
    classificar_laco,
)
from entities import Inimigo


# ==========================================
# FUNÇÕES COMPARTILHADAS DE LAÇO, TRAUMA E DESPERTAR
# ==========================================

def registrar_ganho_laco(h1, h2, delta, prefixo="    ", log_fn=print):
    if delta > 0 and (h1.possui_talento("lideranca") or h2.possui_talento("lideranca")):
        delta = int(round(delta * 1.30))
    pts, nv, subiu, rotulo = ajustar_laco(h1, h2, delta)
    if subiu and log_fn:
        log_fn(f"{prefixo}*** LAÇO EVOLUÍDO! {h1.nome} & {h2.nome} agora são [{rotulo}] ({pts} pts)! ***")
    return pts, nv, subiu, rotulo


def reduzir_trauma(heroi, motivo, log_fn=print):
    if not heroi.trauma:
        return False
    heroi.trauma["missoes_restantes"] -= 1
    if heroi.trauma["missoes_restantes"] <= 0:
        vitima = heroi.trauma["vitima"]
        heroi.trauma = None
        heroi.superacoes_trauma += 1
        heroi.hp_max += 8
        heroi.atk += 2
        heroi.restaurar_hp()
        if log_fn:
            log_fn(f"  [SUPERAÇÃO] {heroi.nome} superou o luto por {vitima} ({motivo})! (+8 HP Máx | +2 ATK)")
        return True
    if log_fn:
        log_fn(f"  [RECUPERAÇÃO] O trauma de {heroi.nome} diminuiu "
               f"({heroi.trauma['missoes_restantes']} missão(ões) restante(s)).")
    return False


def anunciar_despertar(heroi, info_talento, contexto, log_fn=print):
    if not log_fn:
        return
    log_fn("")
    log_fn("  ************************************************************")
    log_fn(f"  *** [DESPERTAR DE TALENTO OCULTO!] {contexto} ***")
    log_fn(f"  *** {heroi.nome} ({'★' * heroi.estrelas} {heroi.classe}) despertou: [{info_talento['nome']}] ***")
    log_fn(f"  *** Efeito: {info_talento['desc']} ***")
    log_fn("  *** Bônus base: +10 HP Máx | +3 ATK | +2 DEF ***")
    log_fn("  ************************************************************")
    log_fn("")


# ==========================================
# ESTADO DE UMA EXPEDIÇÃO (USADO NO TERMINAL E NA WEB)
# ==========================================

ORDEM_ROTULOS = {
    "1": "Manter Formação",
    "2": "Pressão Total",
    "3": "Defesa Fechada",
    "4": "Recuo Tático",
}


class SessaoCombate:
    def __init__(self, andar, esquadrao, mod_chave, mod_info, inimigos, eh_chefe, eh_chefe_duplo, contexto_andar):
        self.andar = andar
        self.esquadrao = esquadrao
        self.mod_chave = mod_chave
        self.mod_info = mod_info
        self.inimigos = inimigos
        self.eh_chefe = eh_chefe
        self.eh_chefe_duplo = eh_chefe_duplo
        self.contexto_andar = contexto_andar

        self.saque_materiais = {}
        self.saque_equipamentos = []
        self.itens_de_caidos = []
        self.traumas_novos = set()

        self.turno = 1
        self.aliado_morreu_na_missao = False
        self.defesa_vencida = False
        self.selo_destruido = False
        self.finalizado = False
        self.resultado = None  # vitoria, vitoria_defesa, vitoria_defesa_total, selo_destruido, derrota, recuo

        # Logs estruturados em blocos: [{"titulo": str, "linhas": [str, ...]}]
        self.blocos_log = []

    def iniciar_bloco(self, titulo):
        self.blocos_log.append({"titulo": titulo, "linhas": []})

    def registrar_log(self, msg=""):
        if not self.blocos_log:
            self.iniciar_bloco("Log da Expedição")
        self.blocos_log[-1]["linhas"].append(str(msg))


# ==========================================
# MOTOR DE COMBATE DA TORRE
# ==========================================

class MotorCombate:
    def __init__(self, jogo, log_fn=print, delay=0.45):
        self.jogo = jogo
        self._log_fn = log_fn
        self.delay = delay
        self._sessao_log = None

    def _log(self, msg=""):
        if self._sessao_log is not None:
            self._sessao_log.registrar_log(msg)
        if self._log_fn is not None:
            self._log_fn(msg)

    def _pausa(self, segundos=None):
        if self.delay <= 0:
            return
        duracao = self.delay if segundos is None else segundos
        if duracao > 0:
            time.sleep(duracao)

    # ------------------------------------------
    # API DE SESSÃO (SEM input/print/sleep NA WEB)
    # ------------------------------------------

    def iniciar_sessao(self, esquadrao):
        if not esquadrao:
            raise ValueError("O esquadrão precisa de pelo menos 1 herói vivo.")

        for h in esquadrao:
            h.preparar_para_combate(esquadrao)

        mod_chave = self.jogo.modificador_andar
        mod_info = MODIFICADORES_ANDAR[mod_chave]
        inimigos, eh_chefe, eh_chefe_duplo, contexto_andar = self._gerar_inimigos_e_contexto(mod_chave)

        sessao = SessaoCombate(
            andar=self.jogo.andar,
            esquadrao=list(esquadrao),
            mod_chave=mod_chave,
            mod_info=mod_info,
            inimigos=inimigos,
            eh_chefe=eh_chefe,
            eh_chefe_duplo=eh_chefe_duplo,
            contexto_andar=contexto_andar,
        )

        self._sessao_log = sessao
        try:
            sessao.iniciar_bloco(f"Entrada — Andar {sessao.andar} [{mod_info['nome']}]")
            self._exibir_resumo_entrada(sessao)

            if mod_chave == "emboscada":
                self.executar_emboscada(sessao.esquadrao, sessao.inimigos, sessao.contexto_andar)

            self.preparar_inicio_turno(sessao)
        finally:
            self._sessao_log = None

        return sessao

    def preparar_inicio_turno(self, sessao):
        selo = sessao.contexto_andar["selo"]
        turnos_objetivo = sessao.contexto_andar["turnos_objetivo"]

        if (sessao.mod_chave == "defesa"
                and sessao.turno in (3, 5)
                and sessao.turno <= turnos_objetivo
                and sum(1 for i in sessao.inimigos if i.vivo) < 3):
            reforco = Inimigo(sessao.andar)
            reforco.nome = f"[REFORÇO] {reforco.nome}"
            sessao.inimigos.append(reforco)
            sessao.iniciar_bloco(f"Reforços — Turno {sessao.turno}")
            self._log(f"  [REFORÇO INIMIGO] {reforco.nome} (HP {reforco.hp}) surgiu avançando contra o {selo['nome']}!")

        for h in sessao.esquadrao:
            if h.vivo:
                h.resetar_estado_turno()
                h.atualizar_sinergia_combate(sessao.esquadrao)

    def executar_turno(self, sessao, ordem="1"):
        if sessao.finalizado:
            return sessao

        ordem = str(ordem).strip()
        if ordem == "4":
            return self.recuar_sessao(sessao)

        if ordem not in ("1", "2", "3"):
            ordem = "1"

        mod_atk, mod_def_ordem, mod_def_selo = 1.0, 1.0, 1.0
        if ordem == "2":
            mod_atk, mod_def_ordem = 1.25, 0.80
        elif ordem == "3":
            mod_atk, mod_def_ordem, mod_def_selo = 0.80, 1.35, 0.75

        self._sessao_log = sessao
        try:
            sessao.iniciar_bloco(f"Turno {sessao.turno} — {ORDEM_ROTULOS[ordem]}")

            # --- FASE AUTÔNOMA DOS HERÓIS (UTILITY AI) ---
            for h in sessao.esquadrao:
                if not h.vivo or not any(i.vivo for i in sessao.inimigos):
                    continue
                self._pausa()

                ranking_acoes = UtilityAI.avaliar_acoes(
                    heroi=h,
                    esquadrao=sessao.esquadrao,
                    inimigos=sessao.inimigos,
                    ordem_mestre=ordem,
                    aliado_morreu=sessao.aliado_morreu_na_missao,
                    contexto_andar=sessao.contexto_andar,
                )

                acao_escolhida, score_vencedor, alvo = ranking_acoes[0]

                if self.jogo.mostrar_scores_ia and len(ranking_acoes) > 1:
                    segunda_acao, segundo_score, _ = ranking_acoes[1]
                    self._log(
                        f"    [Utility AI | {h.nome}] {acao_escolhida} ({score_vencedor:.1f} pts) "
                        f"> {segunda_acao} ({segundo_score:.1f} pts)"
                    )

                abatidos = self.executar_acao_heroi(
                    h, acao_escolhida, alvo, sessao.esquadrao, sessao.inimigos, mod_atk, sessao.contexto_andar
                )
                for abatido in abatidos:
                    self.coletar_drops_inimigo(abatido, sessao.saque_materiais, sessao.saque_equipamentos)

            # --- FASE DOS INIMIGOS ---
            morte_ini, selo_destruido = self.executar_fase_inimigos(
                sessao.esquadrao, sessao.inimigos, mod_def_ordem, mod_def_selo,
                sessao.contexto_andar, sessao.itens_de_caidos, sessao.traumas_novos
            )
            if morte_ini:
                sessao.aliado_morreu_na_missao = True
            if selo_destruido:
                sessao.selo_destruido = True

            # --- FASE DO MIASMA VENENOSO ---
            if not sessao.selo_destruido and sessao.mod_chave == "veneno":
                morte_ven = self.executar_miasma_venenoso(
                    sessao.esquadrao, sessao.inimigos, sessao.itens_de_caidos, sessao.traumas_novos,
                    sessao.saque_materiais, sessao.saque_equipamentos
                )
                if morte_ven:
                    sessao.aliado_morreu_na_missao = True

            sessao.contexto_andar["emboscada_recente"] = False

            selo = sessao.contexto_andar["selo"]
            turnos_objetivo = sessao.contexto_andar["turnos_objetivo"]
            if (sessao.mod_chave == "defesa"
                    and not sessao.selo_destruido
                    and selo and selo["hp"] > 0
                    and any(h.vivo for h in sessao.esquadrao)
                    and sessao.turno >= turnos_objetivo):
                sessao.defesa_vencida = True
                self._log(
                    f"\n  *** [RITUAL COMPLETO!] O {selo['nome']} repeliu os invasores "
                    f"restantes após {turnos_objetivo} turnos! ***"
                )

            batalha_encerrada = (
                sessao.selo_destruido
                or sessao.defesa_vencida
                or (not any(h.vivo for h in sessao.esquadrao))
                or (not any(i.vivo for i in sessao.inimigos))
            )

            if batalha_encerrada:
                sessao.iniciar_bloco("Resultado da Expedição")
                self._finalizar_resultado_missao(sessao)
            else:
                for h in sessao.esquadrao:
                    if h.vivo:
                        h.atualizar_cooldowns()
                for ini in sessao.inimigos:
                    if ini.vivo:
                        ini.atualizar_status()

                sessao.turno += 1
                self.preparar_inicio_turno(sessao)
        finally:
            self._sessao_log = None

        return sessao

    def recuar_sessao(self, sessao):
        if sessao.finalizado:
            return sessao

        self._sessao_log = sessao
        try:
            sessao.iniciar_bloco("Recuo Tático")
            self._log("[RECUO TÁTICO] Você ordenou retirada imediata! O esquadrão escapou com vida, mas abandonou o saque.")
            if sessao.itens_de_caidos:
                self._log(
                    f"  [!] Na fuga, {len(sessao.itens_de_caidos)} equipamento(s) de aliados caídos foram perdidos para sempre."
                )
            for h in sessao.esquadrao:
                if h.vivo:
                    h.finalizar_combate()
            sessao.finalizado = True
            sessao.resultado = "recuo"
            self.jogo.salvar_jogo()
        finally:
            self._sessao_log = None

        return sessao

    # ------------------------------------------
    # INTERFACE DE TERMINAL (MANTIDA PARA main.py)
    # ------------------------------------------

    def selecionar_esquadrao(self):
        if not self.jogo.herois:
            print("\n[!] Você não tem heróis vivos! Invoque no Gacha primeiro.")
            return []

        mod_info = MODIFICADORES_ANDAR[self.jogo.modificador_andar]
        esquadrao = []
        print(f"\n--- MONTAR ESQUADRÃO PARA O ANDAR {self.jogo.andar} (Máx: 3 heróis) ---")
        print(f"[INTEL DO ANDAR] {mod_info['nome'].upper()}: {mod_info['desc']}")
        if mod_info["mult_ouro"] > 1.0 or mod_info["bonus_gemas"] > 0:
            pct_ouro = int(round((mod_info["mult_ouro"] - 1.0) * 100))
            print(f"                 Bônus de recompensa: +{pct_ouro}% Ouro | +{mod_info['bonus_gemas']} Gemas")

        while len(esquadrao) < 3 and len(esquadrao) < len(self.jogo.herois):
            disponiveis = [h for h in self.jogo.herois if h not in esquadrao]
            for i, h in enumerate(disponiveis):
                print(f"[{i + 1}] {h}")
                print(f"     {h.resumo_equipamentos()}")
                print(f"     Skills: {h.resumo_habilidades()}")
                sinergias = []
                for sel in esquadrao:
                    nv, rot, bonus = classificar_laco(h.obter_pontos_laco(sel))
                    if nv > 0:
                        sinergias.append(f"{sel.nome} [{rot} +{int(bonus * 100)}%]")
                if sinergias:
                    print(f"     Sinergia c/ esquadrão: {', '.join(sinergias)}")
            print("[0] Iniciar missão com esquadrão atual")

            escolha = input(f"Selecionar membro ({len(esquadrao)}/3): ").strip()
            if escolha == "0":
                break
            if escolha.isdigit() and 1 <= int(escolha) <= len(disponiveis):
                esquadrao.append(disponiveis[int(escolha) - 1])
        return esquadrao

    def executar_andar(self):
        esquadrao = self.selecionar_esquadrao()
        if not esquadrao:
            return

        sessao = self.iniciar_sessao(esquadrao)

        while not sessao.finalizado:
            self._exibir_estado_turno(
                sessao.turno, sessao.mod_info, sessao.esquadrao, sessao.inimigos, sessao.contexto_andar
            )
            print("\nDiretriz do Mestre:")
            desc_ordem3 = (
                "Defesa Fechada (-ATK/+DEF/Selo -25% dano)"
                if sessao.mod_chave == "defesa"
                else "Defesa Fechada (-ATK/+DEF)"
            )
            print(f"[1] Manter Formação  [2] Pressão Total (+ATK/-DEF)  [3] {desc_ordem3}  [4] Recuar da Torre")
            ordem = input("Ordem: ").strip()
            self.executar_turno(sessao, ordem)

    # ------------------------------------------
    # REGRAS DE COMBATE
    # ------------------------------------------

    def processar_trauma_morte(self, caido, esquadrao, traumas_novos):
        for h in list(self.jogo.herois):
            if h.id == caido.id:
                continue

            pts = h.obter_pontos_laco(caido)
            nv_laco, rotulo_laco, _ = classificar_laco(pts)
            h.lacos.pop(caido.id, None)

            if h in esquadrao and h.vivo:
                if h.possui_talento("inquebravel"):
                    h.determinacao_inquebravel = True
                    if nv_laco >= 1:
                        self._log(f"  [VONTADE INQUEBRÁVEL] {h.nome} recusou o desespero diante da queda de {caido.nome}!")
                        self._log("    -> Imune ao choque e ao medo; +12% ATK / +10% DEF neste combate!")
                    continue

                if nv_laco >= 1:
                    missoes = nv_laco + 1
                    h.aplicar_trauma(caido.nome, nv_laco, missoes)
                    traumas_novos.add(h.id)

                    if nv_laco >= 2 and h.personalidade in ("Corajoso", "Impulsivo"):
                        h.furia_vinganca = True
                        h.choque_luto = False
                        self._log(f"  [FÚRIA VINGADORA!] {h.nome} testemunhou a morte de {caido.nome} [{rotulo_laco}]!")
                        self._log("    -> +20% ATK / -10% DEF neste combate; medo substituído por raiva!")
                    else:
                        h.choque_luto = True
                        self._log(f"  [CHOQUE / TRAUMA Nv.{nv_laco}] {h.nome} ficou devastado com a queda de {caido.nome} [{rotulo_laco}]!")
                        self._log(f"    -> -10% ATK/DEF e alto risco de pânico (Trauma por {missoes} missão(ões)).")
            elif nv_laco >= 2 and not h.possui_talento("inquebravel"):
                h.aplicar_trauma(caido.nome, 1, 1)
                self._log(f"  [LUTO NO LOBBY] A notícia da morte de {caido.nome} abalou {h.nome} (Trauma Nv.1 por 1 missão).")

        for sobrevivente in esquadrao:
            if sobrevivente.vivo and sobrevivente.id != caido.id:
                sobrevivente.atualizar_sinergia_combate(esquadrao)

    def processar_morte_heroi(self, alvo_h, esquadrao, itens_de_caidos, traumas_novos, causa):
        alvo_h.hp = 0
        alvo_h.vivo = False

        for slot in ("Arma", "Armadura"):
            if alvo_h.equipamentos[slot]:
                itens_de_caidos.append(alvo_h.equipamentos[slot])
                alvo_h.equipamentos[slot] = None
        if alvo_h.inventario:
            itens_de_caidos.extend(alvo_h.inventario)
            alvo_h.inventario.clear()

        if alvo_h in self.jogo.herois:
            self.jogo.herois.remove(alvo_h)
        self.jogo.memorial.append((alvo_h, self.jogo.andar))
        self._log(
            f"\n  [† MORTE PERMANENTE †] {alvo_h.nome} ({'★' * alvo_h.estrelas}) "
            f"{causa} no Andar {self.jogo.andar} e foi apagado para sempre!"
        )
        self.processar_trauma_morte(alvo_h, esquadrao, traumas_novos)
        self._log("")

    def checar_quase_morte_e_despertar(self, alvo_h, esquadrao):
        ratio = alvo_h.hp / alvo_h.hp_max_total
        if ratio <= 0.35:
            alvo_h.esteve_quase_morto = True
            if (not alvo_h.talento_desperto
                    and ratio <= 0.30
                    and (alvo_h.expedicoes_sobrevividas >= 1 or alvo_h.abates >= 3)
                    and random.random() < 0.25):
                info = alvo_h.aplicar_despertar(
                    f"à beira da morte no Andar {self.jogo.andar}",
                    em_combate=True
                )
                if info:
                    anunciar_despertar(alvo_h, info, "DIANTE DA MORTE NA TORRE!", log_fn=self._log)
                    alvo_h.atualizar_sinergia_combate(esquadrao)

    def verificar_despertar_pos_vitoria(self, heroi, superou_trauma):
        if heroi.talento_desperto:
            return

        chance = 0.0
        motivo = ""
        andar = self.jogo.andar

        if heroi.abateu_chefe_na_missao and heroi.esteve_quase_morto:
            chance = 1.0
            motivo = f"à beira da morte ao abater um Chefe no Andar {andar}"
        elif superou_trauma:
            chance = 0.55
            motivo = f"ao superar o luto após o Andar {andar}"
        elif heroi.abateu_chefe_na_missao:
            chance = 0.45
            motivo = f"após abater um Chefe no Andar {andar}"
        elif heroi.esteve_quase_morto and heroi.expedicoes_sobrevividas >= 1:
            chance = 0.35
            motivo = f"após sobreviver por um fio no Andar {andar}"
        elif heroi.abates >= 8 or heroi.expedicoes_sobrevividas >= 4:
            chance = 0.25
            motivo = f"pela maestria veterana no Andar {andar}"

        if chance > 0 and random.random() < chance:
            info = heroi.aplicar_despertar(motivo, em_combate=False)
            if info:
                anunciar_despertar(heroi, info, f"Provado na Torre ({motivo})", log_fn=self._log)

    def _logar_curas_abate(self, heroi, cura_exec, cura_sangue):
        if cura_exec:
            self._log(f"    + [Executor Implacável] {heroi.nome} absorveu o ímpeto (+{cura_exec} HP).")
        if cura_sangue:
            self._log(f"    + [Lua de Sangue] Sede de batalha restaurou {heroi.nome} (+{cura_sangue} HP).")

    def aplicar_dano_inimigo(self, heroi, alvo, atk_efetivo, fator_def=0.5, acao="Ataque Padrão", mod_chave="padrao"):
        if mod_chave == "nevoa" and random.random() < chance_erro_na_nevoa(heroi, acao):
            return 0, False, 0, 0, True

        atk_calc = atk_efetivo * (1.25 if mod_chave == "sangue" else 1.0)
        def_alvo = alvo.defesa_efetiva * (0.85 if mod_chave == "sangue" else 1.0)
        fator_def_calc = fator_def

        if heroi.possui_talento("tatico") and (alvo.def_reduzida_turnos > 0 or alvo.defesa_efetiva >= 8):
            atk_calc *= 1.12
        if heroi.possui_talento("executor") and (alvo.hp / alvo.hp_max) < 0.45:
            atk_calc *= 1.35
        if heroi.possui_talento("frenesi"):
            fator_def_calc *= 0.75

        dano = max(1, int(atk_calc - (def_alvo * fator_def_calc) + random.randint(-2, 3)))
        alvo.hp -= dano
        morto = False
        cura_exec = 0
        cura_sangue = 0

        if alvo.hp <= 0:
            alvo.hp = 0
            heroi.abates += 1
            if alvo.chefe:
                heroi.abates_chefe += 1
                heroi.abateu_chefe_na_missao = True
            if heroi.possui_talento("executor"):
                cura_exec = max(6, int(heroi.hp_max_total * 0.12))
                heroi.hp = min(heroi.hp_max_total, heroi.hp + cura_exec)
            if mod_chave == "sangue":
                cura_sangue = max(4, int(heroi.hp_max_total * 0.08))
                heroi.hp = min(heroi.hp_max_total, heroi.hp + cura_sangue)
            morto = True
        return dano, morto, cura_exec, cura_sangue, False

    def executar_acao_heroi(self, heroi, acao, alvo, esquadrao, inimigos, mod_atk, contexto_andar):
        abatidos = []
        mod_chave = contexto_andar["modificador"]

        if acao in MAPA_COOLDOWN_HABILIDADES:
            cd_base = MAPA_COOLDOWN_HABILIDADES[acao]
            if heroi.possui_talento("tatico"):
                cd_base = max(1, cd_base - 1)
            heroi.cooldowns[acao] = cd_base
            heroi.habilidade_usada_turno = acao

        # --- AÇÕES BÁSICAS ---
        if acao == "Hesitar (Pânico)":
            motivo = "pelo trauma" if (heroi.trauma or heroi.choque_luto) else "por medo"
            self._log(f"  > {heroi.nome} [{heroi.personalidade}] entrou em PÂNICO ({motivo}) e travou no lugar!")
            return abatidos

        if heroi.possui_talento("sobrevivencia") and (heroi.hp / heroi.hp_max_total) < 0.40:
            regen = max(4, int(heroi.hp_max_total * 0.08))
            heroi.hp = min(heroi.hp_max_total, heroi.hp + regen)
            self._log(f"    [Instinto de Sobrevivência] {heroi.nome} recuperou o fôlego (+{regen} HP).")

        if acao == "Postura Defensiva":
            cura = int(heroi.hp_max_total * 0.12)
            heroi.hp = min(heroi.hp_max_total, heroi.hp + cura)
            heroi.mult_def_turno = 1.45
            if mod_chave == "veneno":
                heroi.veneno_mitigado_turno = True
                self._log(f"  > {heroi.nome} assumiu Postura Defensiva (+45% DEF, +{cura} HP e -50% veneno no turno).")
            else:
                self._log(f"  > {heroi.nome} assumiu Postura Defensiva (+45% DEF) e recuperou {cura} HP.")
            return abatidos

        if acao == "Curar Aliado":
            mult_classe = 1.45 if heroi.classe == "Clérigo" else 0.70
            cura = max(5, int(heroi.atk_combate * mult_classe))
            alvo.hp = min(alvo.hp_max_total, alvo.hp + cura)
            extra_veneno = ""
            if mod_chave == "veneno":
                alvo.veneno_mitigado_turno = True
                extra_veneno = " e mitigou o veneno"
            tipo_cura = "conjurou cura divina em" if heroi.classe == "Clérigo" else "aplicou primeiros socorros em"
            self._log(f"  > {heroi.nome} {tipo_cura} {alvo.nome} (+{cura} HP{extra_veneno})!")
            if alvo.id != heroi.id:
                registrar_ganho_laco(heroi, alvo, 4, log_fn=self._log)
            return abatidos

        if acao == "Proteger Aliado":
            heroi.mult_def_turno = 1.30
            heroi.bonus_aggro_turno = 6
            self._log(f"  > {heroi.nome} avançou à frente de {alvo.nome}, atraindo a atenção dos inimigos (+Aggro, +30% DEF)!")
            if alvo.id != heroi.id:
                registrar_ganho_laco(heroi, alvo, 5, log_fn=self._log)
            return abatidos

        if acao == "Proteger o Selo":
            heroi.mult_def_turno = 1.35
            heroi.bonus_aggro_turno = 14
            heroi.protegendo_selo_turno = True
            self._log(f"  > [DEFESA] {heroi.nome} posicionou-se diante do Selo Rúnico (+14 Aggro, +35% DEF), interceptando invasores!")
            for aliado in esquadrao:
                if aliado.vivo and aliado.id != heroi.id:
                    registrar_ganho_laco(heroi, aliado, 2, log_fn=self._log)
            return abatidos

        # --- HABILIDADES ESPECIAIS: GUERREIRO ---
        if acao == "Golpe Esmagador":
            atk_ef = heroi.atk_combate * mod_atk * 1.65
            dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
                heroi, alvo, atk_ef, fator_def=0.5, acao=acao, mod_chave=mod_chave
            )
            if errou:
                self._log(f"  > [SKILL] {heroi.nome} desferiu Golpe Esmagador, mas {alvo.nome} desapareceu na Névoa Densa (ERROU | CD: {heroi.cooldowns[acao]})!")
                return abatidos
            self._log(f"  > [SKILL] {heroi.nome} desferiu Golpe Esmagador em {alvo.nome} ({dano} de dano | CD: {heroi.cooldowns[acao]})!")
            if morto:
                self._log(f"    * {alvo.nome} foi esmagado por {heroi.nome}!")
                self._logar_curas_abate(heroi, c_exec, c_sangue)
                abatidos.append(alvo)
            else:
                alvo.def_reduzida_turnos = 2
                self._log(f"    ~ Armadura de {alvo.nome} rachada (-35% DEF por 2 turnos)!")
            return abatidos

        if acao == "Bastião de Ferro":
            cura = int(heroi.hp_max_total * 0.15)
            heroi.hp = min(heroi.hp_max_total, heroi.hp + cura)
            heroi.mult_def_turno = 1.70
            heroi.bonus_aggro_turno = 12
            if mod_chave == "defesa":
                heroi.protegendo_selo_turno = True
            self._log(f"  > [SKILL] {heroi.nome} ergueu Bastião de Ferro (+70% DEF, +12 Aggro, +{cura} HP | CD: {heroi.cooldowns[acao]})!")
            return abatidos

        # --- HABILIDADES ESPECIAIS: ARQUEIRO ---
        if acao == "Tiro Perfurante":
            atk_ef = heroi.atk_combate * mod_atk * 1.55
            dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
                heroi, alvo, atk_ef, fator_def=0.0, acao=acao, mod_chave=mod_chave
            )
            if errou:
                self._log(f"  > [SKILL] {heroi.nome} disparou Tiro Perfurante na Névoa Densa, mas errou {alvo.nome} (CD: {heroi.cooldowns[acao]})!")
                return abatidos
            self._log(f"  > [SKILL] {heroi.nome} disparou Tiro Perfurante em {alvo.nome} ({dano} de dano real | CD: {heroi.cooldowns[acao]})!")
            if morto:
                self._log(f"    * {alvo.nome} foi abatido por {heroi.nome}!")
                self._logar_curas_abate(heroi, c_exec, c_sangue)
                abatidos.append(alvo)
            return abatidos

        if acao == "Saraivada de Flechas":
            vivos_ini = [i for i in inimigos if i.vivo]
            atk_ef = heroi.atk_combate * mod_atk * 0.90
            self._log(f"  > [SKILL] {heroi.nome} lançou Saraivada de Flechas em todos os inimigos (CD: {heroi.cooldowns[acao]})!")
            for ini in vivos_ini:
                dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
                    heroi, ini, atk_ef, fator_def=0.45, acao=acao, mod_chave=mod_chave
                )
                if errou:
                    self._log(f"    - {ini.nome} escapou da flecha na Névoa!")
                    continue
                self._log(f"    - {ini.nome} sofreu {dano} de dano!")
                if morto:
                    self._log(f"      * {ini.nome} foi abatido por {heroi.nome}!")
                    self._logar_curas_abate(heroi, c_exec, c_sangue)
                    abatidos.append(ini)
            return abatidos

        # --- HABILIDADES ESPECIAIS: MAGO ---
        if acao == "Bola de Fogo":
            vivos_ini = [i for i in inimigos if i.vivo]
            atk_ef = heroi.atk_combate * mod_atk * 1.15
            self._log(f"  > [SKILL] {heroi.nome} conjurou Bola de Fogo em área (CD: {heroi.cooldowns[acao]})!")
            for ini in vivos_ini:
                dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
                    heroi, ini, atk_ef, fator_def=0.125, acao=acao, mod_chave=mod_chave
                )
                if errou:
                    self._log(f"    - {ini.nome} evitou o impacto na Névoa!")
                    continue
                self._log(f"    - {ini.nome} queimou sofrendo {dano} de dano!")
                if morto:
                    self._log(f"      * {ini.nome} foi incinerado por {heroi.nome}!")
                    self._logar_curas_abate(heroi, c_exec, c_sangue)
                    abatidos.append(ini)
            return abatidos

        if acao == "Barreira Arcana":
            valor_escudo = max(12, int(heroi.atk_combate * 1.2 + alvo.hp_max_total * 0.15))
            alvo.escudo += valor_escudo
            self._log(f"  > [SKILL] {heroi.nome} envolveu {alvo.nome} em Barreira Arcana (+{valor_escudo} Escudo | CD: {heroi.cooldowns[acao]})!")
            if alvo.id != heroi.id:
                registrar_ganho_laco(heroi, alvo, 4, log_fn=self._log)
            return abatidos

        # --- HABILIDADES ESPECIAIS: CLÉRIGO ---
        if acao == "Luz Restauradora":
            vivos_aliados = [a for a in esquadrao if a.vivo]
            cura = max(8, int(heroi.atk_combate * 1.15))
            extra_txt = " e reduziu o veneno" if mod_chave == "veneno" else ""
            self._log(f"  > [SKILL] {heroi.nome} invocou Luz Restauradora no esquadrão (+{cura} HP a todos{extra_txt} | CD: {heroi.cooldowns[acao]})!")
            for aliado in vivos_aliados:
                antes = aliado.hp
                aliado.hp = min(aliado.hp_max_total, aliado.hp + cura)
                if mod_chave == "veneno":
                    aliado.veneno_mitigado_turno = True
                self._log(f"    + {aliado.nome}: {antes} -> {aliado.hp}/{aliado.hp_max_total} HP")
                if aliado.id != heroi.id:
                    registrar_ganho_laco(heroi, aliado, 2, log_fn=self._log)
            return abatidos

        if acao == "Julgamento Sagrado":
            atk_ef = heroi.atk_combate * mod_atk * 1.45
            dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
                heroi, alvo, atk_ef, fator_def=0.15, acao=acao, mod_chave=mod_chave
            )
            if errou:
                self._log(f"  > [SKILL] {heroi.nome} lançou Julgamento Sagrado, mas {alvo.nome} escapou na Névoa (CD: {heroi.cooldowns[acao]})!")
            else:
                self._log(f"  > [SKILL] {heroi.nome} atingiu {alvo.nome} com Julgamento Sagrado ({dano} de dano | CD: {heroi.cooldowns[acao]})!")
                if morto:
                    self._log(f"    * {alvo.nome} foi purificado por {heroi.nome}!")
                    self._logar_curas_abate(heroi, c_exec, c_sangue)
                    abatidos.append(alvo)

            vivos_aliados = [a for a in esquadrao if a.vivo]
            if vivos_aliados:
                aliado_cura = min(vivos_aliados, key=lambda x: x.hp / x.hp_max_total)
                if aliado_cura.hp < aliado_cura.hp_max_total or mod_chave == "veneno":
                    cura = max(4, int(heroi.atk_combate * 0.55))
                    aliado_cura.hp = min(aliado_cura.hp_max_total, aliado_cura.hp + cura)
                    extra_v = " e mitigou o veneno" if mod_chave == "veneno" else ""
                    if mod_chave == "veneno":
                        aliado_cura.veneno_mitigado_turno = True
                    self._log(f"    + Luz residual curou {aliado_cura.nome} (+{cura} HP{extra_v}).")
                    if aliado_cura.id != heroi.id:
                        registrar_ganho_laco(heroi, aliado_cura, 2, log_fn=self._log)
            return abatidos

        # --- ATAQUES BÁSICOS ---
        atk_efetivo = heroi.atk_combate * mod_atk
        if acao == "Golpe Imprudente":
            atk_efetivo *= 1.35
            heroi.mult_def_turno = 0.75

        dano, morto, c_exec, c_sangue, errou = self.aplicar_dano_inimigo(
            heroi, alvo, atk_efetivo, fator_def=0.5, acao=acao, mod_chave=mod_chave
        )
        if errou:
            self._log(f"  > {heroi.nome} tentou [{acao}] contra {alvo.nome}, mas errou na Névoa Densa!")
            return abatidos
        self._log(f"  > {heroi.nome} executou [{acao}] contra {alvo.nome} causando {dano} de dano!")
        if morto:
            self._log(f"    * {alvo.nome} foi abatido por {heroi.nome}!")
            self._logar_curas_abate(heroi, c_exec, c_sangue)
            abatidos.append(alvo)
        return abatidos

    def coletar_drops_inimigo(self, abatido, saque_materiais, saque_equipamentos):
        mats_drop, eq_drop = abatido.gerar_drops(self.jogo.andar)
        if mats_drop:
            for m, q in mats_drop.items():
                saque_materiais[m] = saque_materiais.get(m, 0) + q
            txt_mats = ", ".join(f"+{q} {m}" for m, q in mats_drop.items())
            self._log(f"    [DROP] {txt_mats}")
        if eq_drop:
            saque_equipamentos.append(eq_drop)
            self._log(f"    [DROP RARO!] {eq_drop}")

    def aplicar_bonus_materiais_modificador(self, mod_chave, saque_materiais):
        if mod_chave == "emboscada":
            saque_materiais["Pedra Rúnica"] = saque_materiais.get("Pedra Rúnica", 0) + 1
            if random.random() < 0.40:
                saque_materiais["Essência Abissal"] = saque_materiais.get("Essência Abissal", 0) + 1
        elif mod_chave == "sangue":
            if self.jogo.andar >= 3 or random.random() < 0.60:
                saque_materiais["Essência Abissal"] = saque_materiais.get("Essência Abissal", 0) + 1
        elif mod_chave == "defesa":
            saque_materiais["Sucata de Ferro"] = saque_materiais.get("Sucata de Ferro", 0) + 2
            saque_materiais["Pedra Rúnica"] = saque_materiais.get("Pedra Rúnica", 0) + 1
        elif mod_chave == "veneno":
            saque_materiais["Couro Sombrio"] = saque_materiais.get("Couro Sombrio", 0) + 1
            if random.random() < 0.50:
                saque_materiais["Pedra Rúnica"] = saque_materiais.get("Pedra Rúnica", 0) + 1

    def _gerar_inimigos_e_contexto(self, mod_chave):
        andar = self.jogo.andar
        qtd_inimigos = min(4, 1 + (andar // 2) + random.randint(0, 1))
        eh_chefe_duplo = (mod_chave == "chefe_duplo")
        eh_chefe = (andar % 3 == 0) or eh_chefe_duplo

        inimigos = []
        if eh_chefe_duplo:
            dois_modelos = random.sample(INIMIGOS_BASE, k=2)
            for modelo in dois_modelos:
                inimigos.append(
                    Inimigo(andar, chefe=True, escala_chefe=1.28, tipo_forcado=modelo["nome"])
                )
            if andar >= 5:
                inimigos.append(Inimigo(andar))
        else:
            if mod_chave == "emboscada":
                qtd_inimigos = min(5, qtd_inimigos + 1)
            inimigos = [Inimigo(andar) for _ in range(qtd_inimigos)]
            if eh_chefe:
                inimigos.append(Inimigo(andar, chefe=True))

        selo = None
        turnos_objetivo = 0
        if mod_chave == "defesa":
            turnos_objetivo = 4 if andar <= 4 else 5
            hp_selo = 100 + (andar * 25)
            selo = {
                "nome": "Selo Rúnico",
                "hp_max": hp_selo,
                "hp": hp_selo,
                "defesa": 4 + andar,
            }

        contexto_andar = {
            "modificador": mod_chave,
            "emboscada_recente": False,
            "selo": selo,
            "turnos_objetivo": turnos_objetivo,
        }
        return inimigos, eh_chefe, eh_chefe_duplo, contexto_andar

    def _exibir_resumo_entrada(self, sessao):
        selo = sessao.contexto_andar["selo"]
        turnos_objetivo = sessao.contexto_andar["turnos_objetivo"]
        self._log("==========================================")
        self._log(f" ENTRANDO NO ANDAR {sessao.andar} {'(ANDAR DE CHEFE!)' if sessao.eh_chefe else ''}")
        self._log(f" MODIFICADOR: [{sessao.mod_info['nome'].upper()}]")
        self._log(f" -> {sessao.mod_info['desc']}")
        self._log("==========================================")
        for h in sessao.esquadrao:
            if h.talento_desperto:
                self._log(f" [TALENTO] {h.nome}: {h.nome_talento_exibicao()} ativo!")
            if h.lacos_ativos_combate:
                lacos_txt = ", ".join(f"{nome} [{rot}]" for nome, rot, _ in h.lacos_ativos_combate)
                self._log(f" [SINERGIA] {h.nome}: ATK {h.atk_combate} / DEF {h.defesa_combate} (laços: {lacos_txt})")
            if h.trauma:
                self._log(f" [ALERTA] {h.nome} entra abalado: {h.resumo_trauma()}")
        for ini in sessao.inimigos:
            self._log(f" - {ini.nome} (HP: {ini.hp}/{ini.hp_max} | ATK: {ini.atk} | DEF: {ini.defesa})")
        if selo:
            self._log(
                f" - [OBJETIVO] Proteja o {selo['nome']} (HP: {selo['hp']}/{selo['hp_max']} | DEF: {selo['defesa']}) "
                f"por {turnos_objetivo} turnos!"
            )

    def executar_emboscada(self, esquadrao, inimigos, contexto_andar):
        contexto_andar["emboscada_recente"] = True
        self._log("\n  [!!! ALTAR DE EMBOSCADA !!!] Os monstros saltaram das sombras antes do esquadrão reagir!")
        atacantes = random.sample(inimigos, k=min(2, len(inimigos)))
        for ini in atacantes:
            vivos_herois = [h for h in esquadrao if h.vivo]
            if not vivos_herois:
                break
            self._pausa(0.4)
            alvo_h = random.choice(vivos_herois)
            dano_bruto = max(1, int((ini.atk * 0.58) - (alvo_h.defesa_combate * 0.35) + random.randint(-1, 2)))
            if alvo_h.possui_talento("tatico") or alvo_h.possui_talento("sobrevivencia"):
                dano_bruto = max(1, int(dano_bruto * 0.65))
                aviso_t = " (instinto reduziu o impacto!)"
            else:
                aviso_t = ""
            teto_emboscada = max(1, int(alvo_h.hp_max_total * 0.45))
            dano_emb = min(dano_bruto, teto_emboscada)

            if alvo_h.escudo > 0:
                absorvido = min(alvo_h.escudo, dano_emb)
                alvo_h.escudo -= absorvido
                dano_hp = dano_emb - absorvido
                alvo_h.hp = max(1, alvo_h.hp - dano_hp)
                self._log(
                    f"  < [SURPRESA] {ini.nome} emboscou {alvo_h.nome} ({dano_emb}: Escudo absorveu {absorvido}, "
                    f"-{dano_hp} HP){aviso_t}!"
                )
            else:
                alvo_h.hp = max(1, alvo_h.hp - dano_emb)
                self._log(f"  < [SURPRESA] {ini.nome} emboscou {alvo_h.nome} causando {dano_emb} de dano{aviso_t}!")
            self.checar_quase_morte_e_despertar(alvo_h, esquadrao)

    def _exibir_estado_turno(self, turno, mod_info, esquadrao, inimigos, contexto_andar):
        mod_chave = contexto_andar["modificador"]
        selo = contexto_andar["selo"]
        turnos_objetivo = contexto_andar["turnos_objetivo"]
        tag_turno_def = f"/{turnos_objetivo}" if mod_chave == "defesa" else ""
        print(f"\n--- TURNO {turno}{tag_turno_def} | [{mod_info['nome']}] ---")
        if selo:
            print(f"  [OBJETIVO] {selo['nome']}: {selo['hp']}/{selo['hp_max']} HP | DEF {selo['defesa']}")

        for h in esquadrao:
            if h.vivo:
                escudo_txt = f" | Escudo: {h.escudo}" if h.escudo > 0 else ""
                estados = []
                if h.talento_desperto:
                    estados.append(TALENTOS_OCULTOS[h.talento_oculto]["nome"])
                if h.lacos_ativos_combate:
                    estados.append(f"SINERGIA x{h.mult_laco_atk:.2f}")
                if h.lider_presente:
                    estados.append("AURA LÍDER")
                if h.determinacao_inquebravel:
                    estados.append("DETERMINAÇÃO")
                if h.furia_vinganca:
                    estados.append("FÚRIA VINGADORA")
                if h.choque_luto:
                    estados.append("CHOQUE")
                if h.trauma:
                    estados.append(f"TRAUMA Nv.{h.trauma['nivel']}")
                estado_txt = f" [{' | '.join(estados)}]" if estados else ""

                cds_txt = " | ".join(
                    f"{nome}: {'PRONTA' if cd == 0 else f'CD {cd}'}"
                    for nome, cd in h.cooldowns.items()
                )
                print(
                    f"  [ALIADO] {h.nome} ({'★' * h.estrelas} {h.classe}/{h.personalidade}){estado_txt}: "
                    f"{h.hp}/{h.hp_max_total} HP{escudo_txt} | ATK {h.atk_combate} | DEF {h.defesa_combate}"
                )
                print(f"           Skills -> {cds_txt}")
        for ini in inimigos:
            if ini.vivo:
                debuff_txt = (
                    f" [DEF -35% por {ini.def_reduzida_turnos}t]"
                    if ini.def_reduzida_turnos > 0 else ""
                )
                print(f"  [INIMIGO] {ini.nome}: {ini.hp}/{ini.hp_max} HP | DEF {ini.defesa_efetiva}{debuff_txt}")

    def executar_fase_inimigos(
        self, esquadrao, inimigos, mod_def_ordem, mod_def_selo,
        contexto_andar, itens_de_caidos, traumas_novos
    ):
        mod_chave = contexto_andar["modificador"]
        selo = contexto_andar["selo"]
        aliado_morreu = False
        selo_destruido = False

        for ini in inimigos:
            vivos_herois = [h for h in esquadrao if h.vivo]
            if not ini.vivo or not vivos_herois:
                continue
            self._pausa()

            if mod_chave == "nevoa" and random.random() < 0.22:
                self._log(f"  < {ini.nome} atacou às cegas na Névoa Densa e errou!")
                continue

            if mod_chave == "defesa" and selo and selo["hp"] > 0:
                alguem_protegendo = any(h.protegendo_selo_turno for h in vivos_herois)
                aggro_selo = 1 if alguem_protegendo else 5
                opcoes = vivos_herois + ["SELO"]
                pesos = [max(1, h.aggro_total + h.bonus_aggro_turno) for h in vivos_herois] + [aggro_selo]
                alvo_escolhido = random.choices(opcoes, weights=pesos, k=1)[0]
            elif mod_chave == "nevoa" and random.random() < 0.50:
                alvo_escolhido = random.choice(vivos_herois)
            else:
                pesos = [max(1, h.aggro_total + h.bonus_aggro_turno) for h in vivos_herois]
                alvo_escolhido = random.choices(vivos_herois, weights=pesos, k=1)[0]

            atk_ini_ef = ini.atk * (1.25 if mod_chave == "sangue" else 1.0)

            if alvo_escolhido == "SELO":
                dano_selo = max(1, int((atk_ini_ef - selo["defesa"] * 0.45 + random.randint(-2, 2)) * mod_def_selo))
                selo["hp"] = max(0, selo["hp"] - dano_selo)
                self._log(
                    f"  < [!] {ini.nome} golpeou o {selo['nome']} causando {dano_selo} de dano "
                    f"({selo['hp']}/{selo['hp_max']} HP restante)!"
                )
                if selo["hp"] <= 0:
                    selo_destruido = True
                    break
                continue

            alvo_h = alvo_escolhido
            def_efetiva = alvo_h.defesa_combate * mod_def_ordem * alvo_h.mult_def_turno
            if mod_chave == "sangue":
                def_efetiva *= 0.85
            dano_ini = max(1, int(atk_ini_ef - (def_efetiva * 0.5) + random.randint(-2, 2)))

            if alvo_h.escudo > 0:
                absorvido = min(alvo_h.escudo, dano_ini)
                alvo_h.escudo -= absorvido
                dano_hp = dano_ini - absorvido
                alvo_h.hp -= dano_hp
                self._log(
                    f"  < {ini.nome} golpeou {alvo_h.nome} ({dano_ini} bruto: "
                    f"Escudo absorveu {absorvido}, -{dano_hp} HP | Escudo restante: {alvo_h.escudo})!"
                )
            else:
                alvo_h.hp -= dano_ini
                self._log(f"  < {ini.nome} golpeou {alvo_h.nome} causando {dano_ini} de dano!")

            if alvo_h.hp <= 0:
                aliado_morreu = True
                self.processar_morte_heroi(
                    alvo_h, esquadrao, itens_de_caidos, traumas_novos,
                    causa=f"caiu diante de {ini.nome}"
                )
            else:
                self.checar_quase_morte_e_despertar(alvo_h, esquadrao)

        return aliado_morreu, selo_destruido

    def executar_miasma_venenoso(
        self, esquadrao, inimigos, itens_de_caidos, traumas_novos,
        saque_materiais, saque_equipamentos
    ):
        aliado_morreu = False
        self._log("\n  [MIASMA VENENOSO]")
        for h in esquadrao:
            if not h.vivo:
                continue
            dano_v = max(2, int(h.hp_max_total * 0.06))
            notas = []
            if h.veneno_mitigado_turno:
                dano_v = max(1, int(dano_v * 0.50))
                notas.append("mitigado")
            if h.possui_talento("sobrevivencia"):
                dano_v = max(1, int(dano_v * 0.50))
                notas.append("Instinto")
            elif h.possui_talento("aco"):
                dano_v = max(1, int(dano_v * 0.70))
                notas.append("Corpo de Aço")
            nota_txt = f" ({', '.join(notas)})" if notas else ""
            h.hp -= dano_v
            self._log(f"    ~ {h.nome} sofreu {dano_v} de veneno (ignora Escudo){nota_txt} -> {max(0, h.hp)}/{h.hp_max_total} HP")
            if h.hp <= 0:
                aliado_morreu = True
                self.processar_morte_heroi(
                    h, esquadrao, itens_de_caidos, traumas_novos,
                    causa="sucumbiu ao Miasma Venenoso"
                )
            else:
                self.checar_quase_morte_e_despertar(h, esquadrao)

        for ini in inimigos:
            if not ini.vivo:
                continue
            pct_ini = 0.035 if ini.chefe else 0.05
            dano_vi = max(2, int(ini.hp_max * pct_ini))
            ini.hp -= dano_vi
            self._log(f"    ~ {ini.nome} sofreu {dano_vi} de veneno -> {max(0, ini.hp)}/{ini.hp_max} HP")
            if ini.hp <= 0:
                ini.hp = 0
                self._log(f"      * {ini.nome} caiu intoxicado pelo Miasma!")
                self.coletar_drops_inimigo(ini, saque_materiais, saque_equipamentos)

        return aliado_morreu

    def _finalizar_resultado_missao(self, sessao):
        sobreviventes = [h for h in sessao.esquadrao if h.vivo]
        selo = sessao.contexto_andar["selo"]

        if sessao.selo_destruido:
            sessao.resultado = "selo_destruido"
            self._log(f"[OBJETIVO DESTRUÍDO] O {selo['nome']} foi pulverizado!")
            self._log("Os sobreviventes recuaram às pressas sem recompensas nem avanço de andar.")
            if sessao.itens_de_caidos:
                self._log(f"  [!] Na retirada forçada, {len(sessao.itens_de_caidos)} equipamento(s) de aliados caídos foram perdidos.")
            for h in sobreviventes:
                h.finalizar_combate()
        elif sobreviventes:
            ouro_base = 90 + (sessao.andar * 35) + (100 if sessao.eh_chefe else 0)
            gemas_base = 40 + (20 if sessao.eh_chefe else 0)

            ouro_ganho = int(round(ouro_base * sessao.mod_info["mult_ouro"]))
            gemas_ganhas = gemas_base + sessao.mod_info["bonus_gemas"]
            self.jogo.ouro += ouro_ganho
            self.jogo.gemas += gemas_ganhas

            if sessao.defesa_vencida:
                sessao.resultado = "vitoria_defesa"
                self._log(f"[VITÓRIA NA DEFESA] Andar {sessao.andar} [{sessao.mod_info['nome']}] protegido com sucesso!")
            elif sessao.mod_chave == "defesa":
                sessao.resultado = "vitoria_defesa_total"
                self._log("[VITÓRIA TOTAL NA DEFESA] Todos os invasores foram repelidos antes do fim do ritual!")
            else:
                sessao.resultado = "vitoria"
                self._log(f"[VITÓRIA] Andar {sessao.andar} [{sessao.mod_info['nome']}] conquistado!")
            self._log(f"Recompensas: +{ouro_ganho} Ouro | +{gemas_ganhas} Gemas")

            self.aplicar_bonus_materiais_modificador(sessao.mod_chave, sessao.saque_materiais)

            for h in sobreviventes:
                h.expedicoes_sobrevividas += 1

            if len(sobreviventes) >= 2:
                ganho_laco = 22 if sessao.eh_chefe_duplo else (20 if sessao.eh_chefe else 14)
                self._log(f"\nLaços fortalecidos pela sobrevivência (base +{ganho_laco} pts):")
                for i in range(len(sobreviventes)):
                    for j in range(i + 1, len(sobreviventes)):
                        h1, h2 = sobreviventes[i], sobreviventes[j]
                        pts, _, _, rot = registrar_ganho_laco(h1, h2, ganho_laco, prefixo="  ", log_fn=self._log)
                        self._log(f"  - {h1.nome} & {h2.nome}: {pts}/{LIMITE_PONTOS_LACO} pts [{rot}]")

            for h in sobreviventes:
                superou = False
                if h.trauma and h.id not in sessao.traumas_novos:
                    superou = reduzir_trauma(h, "superou uma expedição viva", log_fn=self._log)
                self.verificar_despertar_pos_vitoria(h, superou)

            if sessao.saque_materiais:
                for m, q in sessao.saque_materiais.items():
                    self.jogo.materiais[m] = self.jogo.materiais.get(m, 0) + q
                txt_saque = ", ".join(f"+{q} {m}" for m, q in sessao.saque_materiais.items())
                self._log(f"Materiais saqueados: {txt_saque}")

            if sessao.saque_equipamentos:
                self.jogo.armazem.extend(sessao.saque_equipamentos)
                self._log(f"Equipamentos enviados ao Armazém ({len(sessao.saque_equipamentos)}):")
                for eq in sessao.saque_equipamentos:
                    self._log(f"  + {eq}")

            if sessao.itens_de_caidos:
                self.jogo.armazem.extend(sessao.itens_de_caidos)
                self._log(f"Os sobreviventes recuperaram {len(sessao.itens_de_caidos)} equipamento(s) dos aliados caídos para o Armazém.")

            self.jogo.andar += 1
            self.jogo.sortear_modificador()

            for h in sobreviventes:
                h.finalizar_combate()
        else:
            sessao.resultado = "derrota"
            self._log("[DERROTA TOTAL] Todo o esquadrão foi aniquilado na Torre.")
            self._log("Todos os drops da expedição e equipamentos dos heróis caídos foram perdidos para sempre.")

        sessao.finalizado = True
        self.jogo.salvar_jogo()
        self.jogo.verificar_evento_lobby()