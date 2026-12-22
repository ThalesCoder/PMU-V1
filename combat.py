import random
import time

from ai import UtilityAI
from data import (
    CLASSES,
    COOLDOWNS_HABILIDADES,
    INIMIGOS_BASE,
    MODIFICADORES_ANDAR,
    ajustar_laco,
    chance_erro_na_nevoa,
    obter_laco,
    sortear_modificador_andar,
)
from entities import Inimigo, criar_inimigos_andar
from game import (
    RastreadorMVP,
    aplicar_buff_proximo_andar,
    aplicar_composicao_em_combate,
    avancar_turno_foco,
    configurar_chefe_marco,
    inicializar_estado_foco,
    processar_mecanica_chefe,
    sortear_sala_evento,
)


def registrar_ganho_laco(heroi_a, heroi_b, delta, log_fn=print):
    if heroi_a is None or heroi_b is None or heroi_a.id == heroi_b.id:
        return
    novo = ajustar_laco(heroi_a, heroi_b, delta)
    sinal = "+" if delta >= 0 else ""
    log_fn(f"   💞 Laço {heroi_a.nome} ↔ {heroi_b.nome}: {sinal}{delta} (total: {novo})")


def reduzir_trauma(heroi, qtd, log_fn=print):
    if heroi.trauma <= 0:
        return
    antes = heroi.trauma
    heroi.trauma = max(0, heroi.trauma - int(qtd))
    if antes != heroi.trauma:
        log_fn(f"   🕊️ {heroi.nome} reduziu trauma ({antes} → {heroi.trauma}).")


def anunciar_despertar(heroi, rng=None, log_fn=print):
    ok, msg = heroi.aplicar_despertar(rng=rng)
    if ok:
        log_fn(msg)
    return ok


class SessaoCombate:
    def __init__(self, andar, modificador_id, esquadrao, inimigos, diretriz="equilibrado"):
        self.andar = int(andar)
        self.modificador_id = modificador_id
        self.modificador = MODIFICADORES_ANDAR.get(modificador_id, MODIFICADORES_ANDAR["padrao"])
        self.esquadrao = list(esquadrao)
        self.inimigos = list(inimigos)
        self.diretriz = diretriz
        self.turno = 0

        # Defesa do Selo Rúnico
        self.selo_max = 120 + (self.andar - 1) * 18
        self.selo_runico = self.selo_max if modificador_id == "defesa" else 0
        self.reforcos_spawnados = False

        self.saques_ouro = 0
        self.saques_gemas = 0
        self.saques_materiais = {}
        self.itens_caidos = []
        self.traumas_novos = []
        self.despertados_sessao = []
        self.mortes_na_missao = 0
        self.mortos_ids = set()
        self.mortos_nomes = []

        self.resultado = None  # None | "vitoria" | "derrota" | "recuo"
        self.encerrada = False
        self.blocos_log = []

        # Recursos táticos & MVP
        self.foco_modo = None
        self.foco_turnos_restantes = 0
        self.foco_cooldown = 0
        self.mvp = RastreadorMVP(self.esquadrao)
        self.comp_bonus = {"sinergias": [], "atk_mult": 1.0, "def_mult": 1.0, "escudo_inicial": 0, "bonus_ouro_mult": 1.0}
        self.buff_msgs = []
        self.chefe_marco_nome = None

    def adicionar_bloco(self, titulo, linhas):
        self.blocos_log.append({"titulo": titulo, "linhas": list(linhas)})


class MotorCombate:
    def __init__(self, jogo, log_fn=print, delay=0.0, mostrar_scores_ai=False, rng=None):
        self.jogo = jogo
        self.log_fn = log_fn
        self.delay = float(delay)
        self.mostrar_scores_ai = bool(mostrar_scores_ai)
        self.rng = rng or random

    def _pausar(self):
        if self.delay > 0:
            time.sleep(self.delay)

    def _emitir(self, buffer, msg):
        buffer.append(msg)
        if self.log_fn:
            self.log_fn(msg)

    def _aplicar_dano_em_heroi(self, sessao, heroi, dano_bruto, ignora_escudo=False, buffer=None):
        log = buffer if buffer is not None else []
        def_ef = heroi.defesa_combate
        dano = max(1, int(round(dano_bruto - def_ef * 0.45))) if not ignora_escudo else max(1, int(dano_bruto))

        absorvido = 0
        restante = dano
        if not ignora_escudo and heroi.escudo > 0:
            if heroi.escudo >= dano:
                absorvido = dano
                heroi.escudo -= dano
                restante = 0
            else:
                absorvido = heroi.escudo
                restante = dano - absorvido
                heroi.escudo = 0

        if absorvido > 0:
            sessao.mvp.registrar_mitigacao(heroi, absorvido)

        heroi.hp = max(0, heroi.hp - restante)
        if heroi.hp == 0:
            self._registrar_morte_heroi(sessao, heroi, log)
        elif not heroi.quase_morte_ativado and heroi.hp / max(1, heroi.hp_max_combate) <= 0.25:
            heroi.quase_morte_ativado = True
            if heroi.talento_oculto == "sobrevivencia":
                heroi.escudo += 18
                self._emitir(log, f"   🛡️ [Instinto de Sobrevivência] {heroi.nome} ergueu +18 Escudo!")
            if not heroi.despertado and self.rng.random() < 0.35:
                ok, txt = heroi.aplicar_despertar(rng=self.rng)
                if ok:
                    sessao.despertados_sessao.append(heroi.nome)
                    self._emitir(log, f"   {txt}")
        return restante, absorvido

    def _registrar_morte_heroi(self, sessao, heroi, log):
        if heroi.id in sessao.mortos_ids:
            return
        heroi.vivo = False
        sessao.mortos_ids.add(heroi.id)
        sessao.mortos_nomes.append(heroi.nome)
        sessao.mortes_na_missao += 1
        self._emitir(log, f"   ☠️ {heroi.nome} ({heroi.classe}) CAIU em combate! (Permadeath)")

        for item in heroi.itens_totais():
            sessao.itens_caidos.append(item)

        for ali in sessao.esquadrao:
            if ali.vivo and ali.id != heroi.id:
                laco = obter_laco(ali.lacos, ali.id, heroi.id)
                ganho_trauma = 12 if ali.talento_oculto != "inquebravel" else 5
                if laco >= 35:
                    ganho_trauma += 8
                    ali.furia_vingadora = 3
                    self._emitir(log, f"   🔥 {ali.nome} entrou em FÚRIA VINGADORA pela queda de {heroi.nome}!")
                ali.trauma = min(100, ali.trauma + ganho_trauma)
                ali.choque = max(ali.choque, 1 if laco >= 20 else 0)
                sessao.traumas_novos.append((ali.nome, ganho_trauma))

    def _aplicar_dano_em_inimigo(self, sessao, heroi, inimigo, dano_bruto, ignora_def_frac=0.0, buffer=None):
        log = buffer if buffer is not None else []
        def_ef = inimigo.defesa * (1.0 - ignora_def_frac)
        mult_sangue = 1.25 if sessao.modificador_id == "sangue" else 1.0
        mult_exec = 1.25 if (heroi.talento_oculto == "executor" and inimigo.hp / max(1, inimigo.hp_max) < 0.40) else 1.0
        mult_fren = 1.18 if (heroi.talento_oculto == "frenesi" and heroi.hp / max(1, heroi.hp_max_combate) < 0.50) else 1.0
        mult_ving = 1.22 if heroi.furia_vingadora > 0 else 1.0

        dano = max(2, int(round((dano_bruto - def_ef * 0.42) * mult_sangue * mult_exec * mult_fren * mult_ving)))
        inimigo.hp = max(0, inimigo.hp - dano)
        sessao.mvp.registrar_dano(heroi, dano)

        if inimigo.hp == 0 and inimigo.vivo:
            inimigo.vivo = False
            heroi.abates += 1
            sessao.mvp.registrar_abate(heroi)
            self._emitir(log, f"   💥 {inimigo.nome} foi derrotado por {heroi.nome}!")
        return dano

    def iniciar_sessao(self, esquadrao, diretriz="equilibrado", modificador_id=None):
        if modificador_id is None:
            modificador_id = sortear_modificador_andar(
                self.jogo.andar, ultimo_modificador=self.jogo.ultimo_modificador, rng=self.rng
            )
        self.jogo.ultimo_modificador = modificador_id

        for h in esquadrao:
            h.preparar_combate()

        # Buff de sala de evento (consome ao entrar)
        buff_msgs = aplicar_buff_proximo_andar(esquadrao, self.jogo.buff_proximo_andar)
        self.jogo.buff_proximo_andar = None

        # Sinergia de composição de classes
        comp_bonus = aplicar_composicao_em_combate(esquadrao)

        inimigos = criar_inimigos_andar(self.jogo.andar, modificador_id, rng=self.rng)
        chefe_marco_nome = None
        if self.jogo.andar % 5 == 0 and inimigos:
            chefes = [i for i in inimigos if i.chefe]
            if chefes:
                spec = configurar_chefe_marco(chefes[0], self.jogo.andar)
                if spec:
                    chefe_marco_nome = spec["nome"]

        sessao = SessaoCombate(self.jogo.andar, modificador_id, esquadrao, inimigos, diretriz=diretriz)
        sessao.comp_bonus = comp_bonus
        sessao.buff_msgs = buff_msgs
        sessao.chefe_marco_nome = chefe_marco_nome
        inicializar_estado_foco(sessao)

        log = []
        mod = sessao.modificador
        self._emitir(log, f"{mod['icone']} Andar {sessao.andar} — {mod['nome']}: {mod['desc']}")
        if chefe_marco_nome:
            self._emitir(log, f"👑 CHEFE NOMEADO DETECTADO: {chefe_marco_nome}!")
        if buff_msgs:
            self._emitir(log, "🔮 Efeitos de evento ativos: " + " | ".join(buff_msgs))
        if comp_bonus["sinergias"]:
            nomes_s = ", ".join(s[0] for s in comp_bonus["sinergias"])
            self._emitir(log, f"🧩 Sinergias de classe ativas: {nomes_s}")

        # Emboscada: inimigos atacam primeiro!
        if modificador_id == "emboscada":
            self._emitir(log, "⚡ EMBOSCADA! Os inimigos surpreendem o esquadrão!")
            self._executar_acoes_inimigos(sessao, log, apenas_emboscada=True)
            self._checar_fim(sessao, log)

        sessao.adicionar_bloco("Abertura do Andar", log)
        return sessao

    def preparar_inicio_turno(self, sessao, log):
        sessao.turno += 1
        for h in sessao.esquadrao:
            if h.vivo:
                if h.cooldown_habilidade > 0:
                    h.cooldown_habilidade -= 1
                if h.furia_vingadora > 0:
                    h.furia_vingadora -= 1
                if h.choque > 0:
                    h.choque -= 1

        if sessao.modificador_id == "veneno":
            dano_miasma = 4 + sessao.andar
            self._emitir(log, f"☠️ Miasma Venenoso causa {dano_miasma} de dano (ignora Escudo)!")
            for h in sessao.esquadrao:
                if h.vivo:
                    self._aplicar_dano_em_heroi(sessao, h, dano_miasma, ignora_escudo=True, buffer=log)

        if sessao.modificador_id == "defesa" and sessao.turno == 3 and not sessao.reforcos_spawnados:
            sessao.reforcos_spawnados = True
            escala = 1.0 + (sessao.andar - 1) * 0.20
            base = self.rng.choice(INIMIGOS_BASE[:4])
            ref = Inimigo(
                nome=f"Reforço {base['nome']}",
                tipo=base["tipo"],
                hp_max=int(round(base["hp"] * escala * 0.8)),
                atk=int(round(base["atk"] * escala * 0.9)),
                defesa=int(round(base["defesa"] * escala * 0.85)),
            )
            sessao.inimigos.append(ref)
            self._emitir(log, f"🚨 Onda de reforço chegou: {ref.nome} avança contra o Selo Rúnico!")

    def _executar_acao_heroi(self, sessao, heroi, log):
        vivos_ini = [i for i in sessao.inimigos if i.vivo and i.hp > 0]
        if not vivos_ini:
            return

        # Checagem de pânico (trauma alto ou choque)
        chance_panico = max(0.0, (heroi.trauma - 55) * 0.008)
        if heroi.choque > 0:
            chance_panico += 0.15
        if heroi.talento_oculto == "aco":
            chance_panico *= 0.4
        if heroi.talento_oculto == "inquebravel":
            chance_panico *= 0.35

        if self.rng.random() < chance_panico:
            heroi.em_panico = True
            heroi.escudo += 8
            sessao.mvp.registrar_mitigacao(heroi, 0)
            self._emitir(log, f"😰 {heroi.nome} hesitou em pânico e recuou (+8 Escudo defensivo).")
            return
        heroi.em_panico = False

        opcoes = UtilityAI.avaliar_acoes(
            heroi,
            sessao.esquadrao,
            sessao.inimigos,
            diretriz=sessao.diretriz,
            mortes_na_missao=sessao.mortes_na_missao,
            modificador_id=sessao.modificador_id,
            foco_modo=sessao.foco_modo,
        )
        if not opcoes:
            return

        escolha = opcoes[0]
        if self.mostrar_scores_ai:
            top_txt = " | ".join(f"{o['motivo']} ({o['score']})" for o in opcoes[:2])
            self._emitir(log, f"   [AI {heroi.nome}] {top_txt}")

        acao = escolha["acao"]
        alvo = escolha["alvo"]

        if acao == "defender":
            ganho = 14 + int(heroi.defesa_combate * 0.7)
            heroi.escudo += ganho
            self._emitir(log, f"🛡️ {heroi.nome} assumiu postura defensiva (+{ganho} Escudo).")
            return

        if acao == "suporte":
            cura = int(round(12 + heroi.atk_combate * 0.35))
            antes = alvo.hp
            alvo.hp = min(alvo.hp_max_combate, alvo.hp + cura)
            real = alvo.hp - antes
            alvo.trauma = max(0, alvo.trauma - 8)
            sessao.mvp.registrar_cura(heroi, real)
            ajustar_laco(heroi, alvo, 3)
            self._emitir(log, f"🩹 {heroi.nome} apoiou {alvo.nome} (+{real} HP, -8 trauma).")
            return

        if acao == "habilidade":
            heroi.cooldown_habilidade = COOLDOWNS_HABILIDADES.get(heroi.classe, 3)
            if heroi.classe == "Clérigo":
                cura = int(round(26 + heroi.atk_combate * 1.15))
                antes = alvo.hp
                alvo.hp = min(alvo.hp_max_combate, alvo.hp + cura)
                real = alvo.hp - antes
                alvo.escudo += 16
                sessao.mvp.registrar_cura(heroi, real)
                ajustar_laco(heroi, alvo, 4)
                self._emitir(log, f"✨ {heroi.nome} usou Bênção de Luz em {alvo.nome} (+{real} HP, +16 Escudo)!")
                return

            if heroi.classe == "Mago":
                alvos = vivos_ini[:3]
                self._emitir(log, f"🔮 {heroi.nome} lançou Explosão Arcana!")
                for inimigo in alvos:
                    dano = self._aplicar_dano_em_inimigo(
                        sessao, heroi, inimigo, heroi.atk_combate * 0.95, ignora_def_frac=0.35, buffer=log
                    )
                    self._emitir(log, f"   → {inimigo.nome}: -{dano} HP")
                return

            if heroi.classe == "Arqueiro":
                dano = self._aplicar_dano_em_inimigo(
                    sessao, heroi, alvo, heroi.atk_combate * 1.60, ignora_def_frac=0.50, buffer=log
                )
                self._emitir(log, f"🏹 {heroi.nome} disparou Flecha Perfurante em {alvo.nome}: -{dano} HP!")
                return

            if heroi.classe == "Guerreiro":
                heroi.escudo += 22
                dano = self._aplicar_dano_em_inimigo(
                    sessao, heroi, alvo, heroi.atk_combate * 1.35, ignora_def_frac=0.0, buffer=log
                )
                self._emitir(log, f"⚔️ {heroi.nome} usou Golpe de Égide em {alvo.nome}: -{dano} HP (+22 Escudo)!")
                return

        # Ataque básico (sujeito a erro na Névoa)
        p_erro = chance_erro_na_nevoa(heroi, sessao.modificador_id)
        if p_erro > 0 and self.rng.random() < p_erro:
            self._emitir(log, f"🌫️ {heroi.nome} errou o golpe em {alvo.nome} por causa da névoa!")
            return
        dano = self._aplicar_dano_em_inimigo(sessao, heroi, alvo, heroi.atk_combate, buffer=log)
        self._emitir(log, f"🗡️ {heroi.nome} atacou {alvo.nome}: -{dano} HP.")

    def _executar_acoes_inimigos(self, sessao, log, apenas_emboscada=False):
        vivos_ini = [i for i in sessao.inimigos if i.vivo and i.hp > 0]
        for ini in vivos_ini:
            vivos_ali = [h for h in sessao.esquadrao if h.vivo and h.hp > 0]
            if not vivos_ali:
                break

            mult_sangue = 1.25 if sessao.modificador_id == "sangue" else 1.0
            dano_bruto = ini.atk * mult_sangue * (0.75 if apenas_emboscada else 1.0)

            # Em Defesa do Selo, parte dos ataques mira o Selo Rúnico
            if sessao.modificador_id == "defesa" and sessao.selo_runico > 0 and self.rng.random() < 0.45:
                dano_selo = max(4, int(round(dano_bruto * 0.85)))
                sessao.selo_runico = max(0, sessao.selo_runico - dano_selo)
                self._emitir(log, f"🧱 {ini.nome} golpeou o Selo Rúnico: -{dano_selo} ({sessao.selo_runico}/{sessao.selo_max}).")
                continue

            # Guerreiros atraem um pouco mais de agressão
            pesos = [2.0 if h.classe == "Guerreiro" else 1.0 for h in vivos_ali]
            alvo = self.rng.choices(vivos_ali, weights=pesos, k=1)[0]
            restante, absorvido = self._aplicar_dano_em_heroi(sessao, alvo, dano_bruto, buffer=log)
            extra = f" ({absorvido} bloqueado)" if absorvido > 0 else ""
            self._emitir(log, f"👹 {ini.nome} atacou {alvo.nome}: -{restante} HP{extra}.")

        # Mecânicas de chefe nomeado (Fúria e Ataque em Área)
        if not apenas_emboscada:
            for ini in [i for i in sessao.inimigos if i.vivo and i.chefe and getattr(i, "marco_spec", None)]:
                linhas_chefe = []
                processar_mecanica_chefe(
                    ini, sessao.esquadrao, sessao.turno,
                    log_fn=linhas_chefe.append, mvp_tracker=sessao.mvp
                )
                for linha in linhas_chefe:
                    self._emitir(log, linha)

    def _checar_fim(self, sessao, log):
        vivos_ali = [h for h in sessao.esquadrao if h.vivo and h.hp > 0]
        vivos_ini = [i for i in sessao.inimigos if i.vivo and i.hp > 0]

        if not vivos_ali:
            self._finalizar_sessao(sessao, "derrota", log)
            return True
        if sessao.modificador_id == "defesa" and sessao.selo_runico <= 0:
            self._emitir(log, "💔 O Selo Rúnico se despedaçou!")
            self._finalizar_sessao(sessao, "derrota", log)
            return True
        if not vivos_ini:
            self._finalizar_sessao(sessao, "vitoria", log)
            return True
        return False

    def _finalizar_sessao(self, sessao, resultado, log):
        if sessao.encerrada:
            return
        sessao.encerrada = True
        sessao.resultado = resultado
        sessao.mvp.atualizar_vivos(sessao.esquadrao)

        # Permadeath efetiva no elenco + memorial
        for h in sessao.esquadrao:
            if not h.vivo:
                if h in self.jogo.herois:
                    self.jogo.herois.remove(h)
                self.jogo.memorial.append({
                    "nome": h.nome,
                    "classe": h.classe,
                    "estrelas": h.estrelas,
                    "andar": sessao.andar,
                    "abates": h.abates,
                })

        if resultado == "vitoria":
            mult_duplo = 2.0 if sessao.modificador_id == "chefe_duplo" else 1.0
            mult_marco = 1.5 if sessao.chefe_marco_nome else 1.0
            mult_comp = sessao.comp_bonus.get("bonus_ouro_mult", 1.0)
            ouro_base = (45 + sessao.andar * 22) * mult_duplo * mult_marco
            sessao.saques_ouro = int(round(ouro_base * mult_comp))
            sessao.saques_gemas = int(round((25 + (35 if sessao.andar % 5 == 0 else 0)) * (1.2 if mult_duplo > 1 else 1.0)))

            mats = {
                "Sucata de Ferro": self.rng.randint(1, 3),
                "Couro Sombrio": self.rng.randint(0, 2),
            }
            if sessao.andar >= 2 and self.rng.random() < 0.65:
                mats["Pedra Rúnica"] = self.rng.randint(1, 2 if sessao.andar % 5 == 0 else 1)
            if sessao.andar % 5 == 0 or (sessao.andar >= 4 and self.rng.random() < 0.30):
                mats["Essência Abissal"] = 1
            sessao.saques_materiais = {k: v for k, v in mats.items() if v > 0}

            self.jogo.ouro += sessao.saques_ouro
            self.jogo.gemas += sessao.saques_gemas
            for m, q in sessao.saques_materiais.items():
                self.jogo.materiais[m] = self.jogo.materiais.get(m, 0) + q

            # Itens de aliados caídos são recuperados APENAS na vitória
            for item in sessao.itens_caidos:
                self.jogo.armazem.append(item)

            sobreviventes = [h for h in sessao.esquadrao if h.vivo]
            for h in sobreviventes:
                h.missoes_sobrevividas += 1
                h.ganhar_xp(35 + sessao.andar * 12)
                reduzir_trauma(h, 6, log_fn=lambda msg: self._emitir(log, msg))
                if not h.despertado and self.rng.random() < 0.12:
                    if anunciar_despertar(h, rng=self.rng, log_fn=lambda msg: self._emitir(log, msg)):
                        sessao.despertados_sessao.append(h.nome)

            if len(sobreviventes) >= 2:
                for i in range(len(sobreviventes)):
                    for j in range(i + 1, len(sobreviventes)):
                        ajustar_laco(sobreviventes[i], sobreviventes[j], 4)

            self._emitir(log, f"🏆 VITÓRIA no Andar {sessao.andar}! +{sessao.saques_ouro} Ouro, +{sessao.saques_gemas} Gemas.")
            if sessao.itens_caidos:
                self._emitir(log, f"🎒 {len(sessao.itens_caidos)} equipamento(s) de aliados caídos foram recuperados.")

            self.jogo.andar += 1
            # Sorteia possível sala de evento antes do próximo andar
            self.jogo.sala_evento_ativa = sortear_sala_evento(self.jogo.andar, rng=self.rng)
            if self.jogo.sala_evento_ativa:
                self._emitir(log, f"🧭 Próximo patamar: sala de evento encontrada — {self.jogo.sala_evento_ativa['nome']}!")
        elif resultado == "recuo":
            self._emitir(log, f"🏳️ Recuo tático do Andar {sessao.andar}. Itens de aliados caídos foram perdidos.")
            for h in sessao.esquadrao:
                if h.vivo:
                    h.trauma = min(100, h.trauma + 5)
        else:
            self._emitir(log, f"💀 DERROTA no Andar {sessao.andar}. Itens de caídos foram perdidos na Torre.")
            for h in sessao.esquadrao:
                if h.vivo:
                    h.trauma = min(100, h.trauma + 10)

        # Restaura sobreviventes para o Lobby
        for h in sessao.esquadrao:
            if h.vivo:
                h.restaurar_pos_combate()

        self.jogo.salvar_jogo()

    def executar_turno(self, sessao, diretriz=None):
        if sessao.encerrada:
            return sessao
        if diretriz is not None:
            sessao.diretriz = diretriz

        log = []
        self.preparar_inicio_turno(sessao, log)
        if self._checar_fim(sessao, log):
            sessao.adicionar_bloco(f"Turno {sessao.turno}", log)
            return sessao

        if sessao.foco_modo:
            self._emitir(log, f"🎯 Sinal de Foco ativo: {sessao.foco_modo} ({sessao.foco_turnos_restantes} turno(s) restante(s)).")

        for h in sessao.esquadrao:
            if h.vivo and h.hp > 0:
                self._executar_acao_heroi(sessao, h, log)
                if self._checar_fim(sessao, log):
                    sessao.adicionar_bloco(f"Turno {sessao.turno}", log)
                    return sessao

        self._executar_acoes_inimigos(sessao, log)
        self._checar_fim(sessao, log)
        avancar_turno_foco(sessao)

        sessao.adicionar_bloco(f"Turno {sessao.turno}", log)
        self._pausar()
        return sessao

    def recuar_sessao(self, sessao):
        if sessao.encerrada:
            return sessao
        log = []
        self._finalizar_sessao(sessao, "recuo", log)
        sessao.adicionar_bloco("Recuo", log)
        return sessao

    def selecionar_esquadrao(self):
        vivos = self.jogo.herois
        print("\n=== Selecione até 4 heróis (ex.: 1,2,3) ===")
        for idx, h in enumerate(vivos, start=1):
            print(f"{idx}. {h.nome} ({h.classe} {h.estrelas}★ Nv.{h.nivel}) HP {h.hp_max} | ATK {h.atk} | DEF {h.defesa}")
        bruto = input("Escolha (Enter para os 4 primeiros): ").strip()
        if not bruto:
            return vivos[:4]
        escolhidos = []
        for parte in bruto.split(","):
            if parte.strip().isdigit():
                pos = int(parte.strip()) - 1
                if 0 <= pos < len(vivos) and vivos[pos] not in escolhidos:
                    escolhidos.append(vivos[pos])
        return escolhidos[:4] if escolhidos else vivos[:4]

    def executar_andar(self, diretriz="equilibrado"):
        esquadrao = self.selecionar_esquadrao()
        if not esquadrao:
            print("Nenhum herói disponível!")
            return None
        sessao = self.iniciar_sessao(esquadrao, diretriz=diretriz)
        while not sessao.encerrada:
            self.executar_turno(sessao)
        mvp = sessao.mvp.obter_mvp()
        if mvp:
            print(f"\n🏅 MVP do Andar: {mvp['nome']} ({mvp['classe']}) — Score {mvp['score']} "
                  f"(Dano {mvp['dano']} | Mitigado {mvp['mitigado']} | Cura {mvp['cura']} | Abates {mvp['abates']})")
        return sessao
