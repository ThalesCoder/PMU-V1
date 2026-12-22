import streamlit as st

from combat import MotorCombate
from data import (
    CLASSES,
    CUSTO_GACHA_DEZ,
    CUSTO_GACHA_UNITARIO,
    LIMITE_INVENTARIO_HEROI,
    MATERIAIS,
    MODIFICADORES_ANDAR,
    RECEITAS_FORJA,
    REQUISITOS_PROMOCAO,
    TALENTOS_OCULTOS,
    TAMANHO_ESQUADRAO_MAX,
    classificar_laco,
)
from game import (
    FOCO_COOLDOWN_TURNOS,
    PITY_LIMITE_3_ESTRELAS,
    VERSAO_SAVE_ATUAL,
    JogoBase,
    ativar_sinal_foco,
    avaliar_composicao_esquadrao,
    calcular_desmonte,
    obter_chefe_marco,
    resolver_evento_sala,
)

# ==========================================================
# ESTADO WEB (EM MEMÓRIA DA SESSÃO + BACKUP .JSON)
# ==========================================================
class EstadoJogoWeb(JogoBase):
    """Mantém o progresso na sessão do navegador sem gravar arquivo compartilhado no servidor."""

    def __init__(self):
        self.ultimo_save_json = ""
        super().__init__(inicializar_elenco=True)
        self.salvar_jogo()

    def novo_jogo(self, inicializar_elenco=True):
        super().novo_jogo(inicializar_elenco=inicializar_elenco)
        self.ultimo_save_json = self.gerar_json_save()

    def salvar_jogo(self):
        self.ultimo_save_json = self.gerar_json_save()
        return self.ultimo_save_json


def notificar(tipo, texto):
    st.session_state.flash = (tipo, texto)


def estrelas_txt(n):
    return "★" * int(n)


def clamp_ratio(valor, maximo):
    if maximo <= 0:
        return 0.0
    return max(0.0, min(1.0, float(valor) / float(maximo)))


def formatar_op_heroi(h):
    tal = f" | {TALENTOS_OCULTOS[h.talento_oculto]['nome']}" if h.talento_oculto else ""
    return f"{h.nome} ({CLASSES[h.classe]['icone']} {h.classe} {estrelas_txt(h.estrelas)} Nv.{h.nivel}{tal})"


def renderizar_card_mvp(sessao):
    mvp = sessao.mvp.obter_mvp()
    if mvp:
        st.success(
            f"🏅 **MVP do Andar {sessao.andar}: {mvp['nome']}** ({mvp['classe']}) — "
            f"Score **{mvp['score']}** | Dano: {mvp['dano']} | Mitigado: {mvp['mitigado']} | "
            f"Cura: {mvp['cura']} | Abates: {mvp['abates']}"
        )
    tabela = []
    for row in sessao.mvp.resumo_ordenado():
        tabela.append({
            "Herói": row["nome"],
            "Classe": row["classe"],
            "Status": "Vivo" if row["vivo"] else "Caído",
            "Dano": row["dano"],
            "Mitigado": row["mitigado"],
            "Cura": row["cura"],
            "Abates": row["abates"],
            "Score": row["score"],
        })
    if tabela:
        st.table(tabela)


def renderizar_combate(jogo, sessao):
    mod = sessao.modificador
    st.subheader(f"{mod['icone']} Andar {sessao.andar} — {mod['nome']} (Turno {sessao.turno})")
    st.caption(mod["desc"])

    if sessao.chefe_marco_nome:
        st.warning(f"👑 Chefe Nomeado: **{sessao.chefe_marco_nome}**")
    if sessao.buff_msgs:
        st.info("🔮 Efeitos de evento ativos: " + " | ".join(sessao.buff_msgs))
    if sessao.comp_bonus["sinergias"]:
        st.caption("🧩 Sinergias: " + " | ".join(f"**{n}** ({d})" for n, d in sessao.comp_bonus["sinergias"]))

    if sessao.modificador_id == "defesa":
        st.markdown(f"**🧱 Selo Rúnico:** {sessao.selo_runico}/{sessao.selo_max}")
        st.progress(clamp_ratio(sessao.selo_runico, sessao.selo_max))

    col_ali, col_ini = st.columns(2)
    with col_ali:
        st.markdown("### 🛡️ Esquadrão")
        for h in sessao.esquadrao:
            if h.vivo:
                st.markdown(
                    f"**{h.nome}** ({h.classe} {estrelas_txt(h.estrelas)}) — "
                    f"HP `{h.hp}/{h.hp_max_combate}` | Escudo `{h.escudo}` | CD `{h.cooldown_habilidade}`"
                )
                st.progress(clamp_ratio(h.hp, h.hp_max_combate))
                tags = []
                if h.trauma >= 35:
                    tags.append(f"Trauma {h.trauma}")
                if h.furia_vingadora > 0:
                    tags.append(f"Fúria Vingadora ({h.furia_vingadora}t)")
                if h.em_panico:
                    tags.append("Pânico")
                if h.talento_oculto:
                    tags.append(TALENTOS_OCULTOS[h.talento_oculto]["nome"])
                if tags:
                    st.caption(" • ".join(tags))
            else:
                st.markdown(f"~~☠️ {h.nome} ({h.classe})~~ — Caído")

    with col_ini:
        st.markdown("### 👹 Inimigos")
        for ini in sessao.inimigos:
            if ini.vivo:
                prefixo = "👑 " if ini.chefe else ""
                extras = []
                if getattr(ini, "furia_ativada", False):
                    extras.append("🔥 FÚRIA")
                spec = getattr(ini, "marco_spec", None)
                if spec and spec.get("aoe_intervalo"):
                    faltam = spec["aoe_intervalo"] - (sessao.turno % spec["aoe_intervalo"])
                    extras.append(f"AoE em {faltam}t")
                extra_txt = (" | " + " • ".join(extras)) if extras else ""
                st.markdown(f"**{prefixo}{ini.nome}** — HP `{ini.hp}/{ini.hp_max}` | ATK `{ini.atk}`{extra_txt}")
                st.progress(clamp_ratio(ini.hp, ini.hp_max))
            else:
                st.markdown(f"~~{ini.nome}~~ — Derrotado")

    st.divider()

    if not sessao.encerrada:
        # 4 Diretrizes do Mestre
        st.markdown(f"**Diretriz atual:** `{sessao.diretriz.capitalize()}`")
        d_cols = st.columns(4)
        for col, (chave, rotulo) in zip(
            d_cols,
            [
                ("ofensiva", "⚔️ Ofensiva"),
                ("equilibrado", "⚖️ Equilibrada"),
                ("defensiva", "🛡️ Defensiva"),
                ("preservar", "🩹 Preservar"),
            ],
        ):
            if col.button(rotulo, key=f"dir_{chave}", use_container_width=True):
                sessao.diretriz = chave
                st.rerun()

        # Sinal de Foco (comando tático com cooldown)
        st.markdown("**🎯 Sinal de Foco (bônus de alvo na Utility AI)**")
        if sessao.foco_modo:
            st.caption(
                f"Foco ativo: **{sessao.foco_modo}** ({sessao.foco_turnos_restantes} turno(s) restante(s)) | "
                f"Recarga: {sessao.foco_cooldown}t"
            )
        elif sessao.foco_cooldown > 0:
            st.caption(f"Recarga do Sinal de Foco: {sessao.foco_cooldown} turno(s).")
        else:
            st.caption(f"Pronto para uso (duração: 2 turnos | recarga: {FOCO_COOLDOWN_TURNOS} turnos).")

        f1, f2 = st.columns(2)
        if f1.button("🎯 Focar Chefe", disabled=sessao.foco_cooldown > 0, use_container_width=True):
            ok, msg = ativar_sinal_foco(sessao, "chefe")
            notificar("success" if ok else "warning", msg)
            st.rerun()
        if f2.button("🎯 Focar Mais Fraco", disabled=sessao.foco_cooldown > 0, use_container_width=True):
            ok, msg = ativar_sinal_foco(sessao, "mais_fraco")
            notificar("success" if ok else "warning", msg)
            st.rerun()

        st.markdown("")
        a1, a2, a3 = st.columns(3)
        motor = MotorCombate(
            jogo,
            log_fn=lambda _: None,
            delay=0.0,
            mostrar_scores_ai=st.session_state.mostrar_scores_ai,
        )
        if a1.button("▶️ Próximo Turno", type="primary", use_container_width=True):
            motor.executar_turno(sessao)
            st.rerun()
        if a2.button("⏭️ Resolver Até o Fim", use_container_width=True):
            limite = 60
            while not sessao.encerrada and limite > 0:
                motor.executar_turno(sessao)
                limite -= 1
            st.rerun()
        if a3.button("🏳️ Recuar do Andar", use_container_width=True):
            motor.recuar_sessao(sessao)
            st.rerun()
    else:
        if sessao.resultado == "vitoria":
            st.success(
                f"🏆 Vitória no Andar {sessao.andar}! Saque: **+{sessao.saques_ouro} Ouro**, "
                f"**+{sessao.saques_gemas} Gemas**."
            )
            if sessao.saques_materiais:
                mats_txt = ", ".join(f"+{q} {m}" for m, q in sessao.saques_materiais.items())
                st.info(f"📦 Materiais obtidos: {mats_txt}")
            if sessao.itens_caidos:
                st.info(f"🎒 {len(sessao.itens_caidos)} item(ns) de aliados caídos foram recuperados.")
            if jogo.sala_evento_ativa:
                st.warning(f"🧭 Sala de evento descoberta antes do próximo andar: **{jogo.sala_evento_ativa['nome']}**!")
        elif sessao.resultado == "recuo":
            st.warning(f"🏳️ Você recuou do Andar {sessao.andar}. Itens de aliados caídos foram perdidos.")
        else:
            st.error(f"💀 Derrota no Andar {sessao.andar}. Itens de aliados caídos foram perdidos.")

        st.markdown("### 📊 Relatório da Expedição (MVP)")
        renderizar_card_mvp(sessao)

        if st.button("🏰 Voltar ao Lobby", type="primary", use_container_width=True):
            evento_lobby = jogo.verificar_evento_lobby()
            if evento_lobby:
                notificar("info", evento_lobby)
            st.session_state.sessao_combate = None
            st.rerun()

    st.markdown("### 📜 Registro de Combate")
    for idx, bloco in enumerate(reversed(sessao.blocos_log)):
        with st.expander(bloco["titulo"], expanded=(idx == 0)):
            for linha in bloco["linhas"]:
                st.write(linha)


# ==========================================================
# INICIALIZAÇÃO DO STREAMLIT
# ==========================================================
st.set_page_config(page_title="Pick Me Up — Torre & Lobby", page_icon="🗼", layout="wide")

if "jogo" not in st.session_state:
    st.session_state.jogo = EstadoJogoWeb()
if "sessao_combate" not in st.session_state:
    st.session_state.sessao_combate = None
if "flash" not in st.session_state:
    st.session_state.flash = None
if "ultimo_invocado" not in st.session_state:
    st.session_state.ultimo_invocado = None
if "mostrar_scores_ai" not in st.session_state:
    st.session_state.mostrar_scores_ai = False

jogo = st.session_state.jogo
sessao = st.session_state.sessao_combate

# ==========================================================
# BARRA LATERAL (SAVE JSON LOCAL & OPÇÕES)
# ==========================================================
with st.sidebar:
    st.header("💾 Save & Backup (.json)")
    st.caption(f"Formato do save: `versao_save = {VERSAO_SAVE_ATUAL}`")
    st.download_button(
        label="⬇️ Baixar pick_me_up_save.json",
        data=jogo.ultimo_save_json,
        file_name="pick_me_up_save.json",
        mime="application/json",
        use_container_width=True,
    )
    if sessao is not None and not sessao.encerrada:
        st.caption("Durante o combate, o download preserva o save anterior à entrada na Torre.")

    arquivo_enviado = st.file_uploader("Carregar save (.json)", type=["json"], key="upload_save_json")
    if arquivo_enviado is not None:
        if st.button("📥 Aplicar save enviado", use_container_width=True):
            try:
                conteudo = arquivo_enviado.read().decode("utf-8")
                ok, msg = jogo.importar_save_json(conteudo)
                if ok:
                    jogo.salvar_jogo()
                    st.session_state.sessao_combate = None
                    st.session_state.ultimo_invocado = None
                    notificar("success", msg)
                else:
                    notificar("error", msg)
            except Exception as e:
                notificar("error", f"Falha ao ler arquivo: {e}")
            st.rerun()

    st.divider()
    st.session_state.mostrar_scores_ai = st.checkbox(
        "Mostrar scores da Utility AI", value=st.session_state.mostrar_scores_ai
    )

    st.divider()
    confirmar_reset = st.checkbox("Confirmar reset total da campanha", key="chk_reset")
    if st.button("🔄 Iniciar Novo Jogo", disabled=not confirmar_reset, use_container_width=True):
        jogo.novo_jogo()
        st.session_state.sessao_combate = None
        st.session_state.ultimo_invocado = None
        notificar("info", "Nova campanha iniciada!")
        st.rerun()

# ==========================================================
# CABEÇALHO GLOBAL
# ==========================================================
st.title("Pick Me Up — Lobby & Torre")

if st.session_state.flash:
    tipo_f, msg_f = st.session_state.flash
    getattr(st, tipo_f, st.info)(msg_f)
    st.session_state.flash = None

mod_nome = (
    sessao.modificador["nome"]
    if sessao is not None
    else (MODIFICADORES_ANDAR.get(jogo.ultimo_modificador, {}).get("nome", "—"))
)
m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Andar", jogo.andar)
m2.metric("Modificador", mod_nome)
m3.metric("Ouro", jogo.ouro)
m4.metric("Gemas", jogo.gemas)
m5.metric("Heróis", len(jogo.herois))

# ==========================================================
# ROTEAMENTO PRINCIPAL (ARENA OU LOBBY)
# ==========================================================
if sessao is not None:
    renderizar_combate(jogo, sessao)
else:
    if not jogo.herois:
        st.error("Seu elenco está vazio!")
        if st.button("🆘 Recrutar sobrevivente de emergência (1★ grátis)", type="primary"):
            h = jogo.gerar_heroi(estrelas=1, adicionar=True)
            jogo.salvar_jogo()
            notificar("success", f"{h.nome} ({h.classe}) atendeu ao chamado!")
            st.rerun()

    aba_torre, aba_elenco, aba_gacha, aba_treino, aba_forja, aba_inv, aba_asc, aba_sint = st.tabs([
        "🗼 Torre", "👥 Elenco", "🎲 Gacha", "🏋️ Treino",
        "⚒️ Forja", "🎒 Inventário", "⬆️ Ascensão", "🧬 Síntese",
    ])

    # ---------------- TORRE ----------------
    with aba_torre:
        st.subheader(f"Preparação — Andar {jogo.andar}")

        chefe_prev = obter_chefe_marco(jogo.andar)
        if chefe_prev:
            st.warning(
                f"👑 **Andar-Marco! Chefe Nomeado:** {chefe_prev['nome']} — "
                f"mecânica `{chefe_prev['mecanica']}`."
            )

        if jogo.sala_evento_ativa:
            ev = jogo.sala_evento_ativa
            st.info(f"🧭 **Sala de Evento: {ev['nome']}**\n\n{ev['desc']}")
            cols_ev = st.columns(len(ev["opcoes"]))
            for idx, (col, opt) in enumerate(zip(cols_ev, ev["opcoes"])):
                if col.button(opt["rotulo"], key=f"ev_{ev['id']}_{idx}", use_container_width=True):
                    ok, msg = resolver_evento_sala(jogo, ev["id"], idx)
                    if ok:
                        jogo.salvar_jogo()
                        notificar("success", msg)
                    else:
                        notificar("warning", msg)
                    st.rerun()
            st.divider()

        if jogo.buff_proximo_andar:
            st.caption(f"🔮 Efeito pendente para este andar: `{jogo.buff_proximo_andar}`")

        if jogo.herois:
            mapa_h = {h.id: h for h in jogo.herois}
            ids_padrao = [h.id for h in jogo.herois[:TAMANHO_ESQUADRAO_MAX]]
            escolhidos_ids = st.multiselect(
                f"Escolha até {TAMANHO_ESQUADRAO_MAX} heróis para a expedição:",
                options=list(mapa_h.keys()),
                default=ids_padrao,
                max_selections=TAMANHO_ESQUADRAO_MAX,
                format_func=lambda hid: formatar_op_heroi(mapa_h[hid]),
            )
            esquadrao = [mapa_h[hid] for hid in escolhidos_ids]

            comp = avaliar_composicao_esquadrao(esquadrao)
            if comp["sinergias"]:
                st.markdown("**🧩 Sinergias de Composição Ativas:**")
                for nome_s, desc_s in comp["sinergias"]:
                    st.write(f"• **{nome_s}:** {desc_s}")
            else:
                st.caption("Combine classes diferentes (ex.: Guerreiro + Arqueiro/Mago ou Clérigo) para liberar bônus de composição.")

            diretriz_ini = st.selectbox(
                "Diretriz inicial do Mestre:",
                options=["equilibrado", "ofensiva", "defensiva", "preservar"],
                format_func=lambda x: x.capitalize(),
            )
            if st.button("⚔️ Entrar na Torre", type="primary", disabled=(len(esquadrao) == 0)):
                jogo.ultimo_save_json = jogo.gerar_json_save()
                motor = MotorCombate(
                    jogo,
                    log_fn=lambda _: None,
                    delay=0.0,
                    mostrar_scores_ai=st.session_state.mostrar_scores_ai,
                )
                st.session_state.sessao_combate = motor.iniciar_sessao(esquadrao, diretriz=diretriz_ini)
                st.rerun()

    # ---------------- ELENCO ----------------
    with aba_elenco:
        st.subheader(f"Elenco Ativo ({len(jogo.herois)})")
        mapa_nomes = {h.id: h.nome for h in jogo.herois}
        for h in jogo.herois:
            with st.expander(formatar_op_heroi(h), expanded=False):
                c1, c2, c3 = st.columns(3)
                c1.write(f"**HP:** {h.hp_max} | **ATK:** {h.atk} | **DEF:** {h.defesa}")
                c2.write(f"**Personalidade:** {h.personalidade} | **Potencial:** {h.potencial}x")
                c3.write(f"**Trauma:** {h.trauma}/100 | **XP:** {h.xp}/{h.xp_para_proximo_nivel()}")
                st.write(
                    f"**Arma:** {h.equip_arma.nome + ' (' + h.equip_arma.resumo_bonus() + ')' if h.equip_arma else '—'} | "
                    f"**Armadura:** {h.equip_armadura.nome + ' (' + h.equip_armadura.resumo_bonus() + ')' if h.equip_armadura else '—'}"
                )
                if h.talento_oculto:
                    sp = TALENTOS_OCULTOS[h.talento_oculto]
                    st.write(f"**Talento Despertado:** {sp['nome']} — {sp['desc']}")
                lacos_validos = [(mapa_nomes.get(oid, "Caído"), val) for oid, val in h.lacos.items() if val != 0]
                if lacos_validos:
                    txt_l = ", ".join(f"{n}: {v} ({classificar_laco(v)})" for n, v in lacos_validos)
                    st.write(f"**Laços:** {txt_l}")
                st.caption(f"Abates: {h.abates} | Missões sobrevividas: {h.missoes_sobrevividas} | Mochila: {len(h.inventario)}/{LIMITE_INVENTARIO_HEROI}")

        st.divider()
        st.subheader(f"🕯️ Memorial de Caídos ({len(jogo.memorial)})")
        if jogo.memorial:
            st.table(jogo.memorial)
        else:
            st.caption("Nenhum herói caiu ainda.")

    # ---------------- GACHA ----------------
    with aba_gacha:
        st.subheader("Invocação de Heróis")
        st.caption("Chances base: 55% 1★ | 30% 2★ | 12% 3★ | 3% 4★ (garante 3★ ou 4★ no 10º tiro seguido).")
        prog = clamp_ratio(jogo.invocacoes_sem_3_estrelas, PITY_LIMITE_3_ESTRELAS)
        st.progress(prog, text=f"Pity 3★+: {jogo.invocacoes_sem_3_estrelas}/{PITY_LIMITE_3_ESTRELAS}")

        g1, g2 = st.columns(2)
        if g1.button(f"✨ Invocar 1x ({CUSTO_GACHA_UNITARIO} Gemas)", disabled=jogo.gemas < CUSTO_GACHA_UNITARIO, use_container_width=True):
            ok, msg, novatos = jogo.invocar_gacha(1)
            if ok:
                st.session_state.ultimo_invocado = novatos
                notificar("success", msg)
            else:
                notificar("warning", msg)
            st.rerun()
        if g2.button(f"🌟 Invocar 10x ({CUSTO_GACHA_DEZ} Gemas)", disabled=jogo.gemas < CUSTO_GACHA_DEZ, use_container_width=True):
            ok, msg, novatos = jogo.invocar_gacha(10)
            if ok:
                st.session_state.ultimo_invocado = novatos
                notificar("success", msg)
            else:
                notificar("warning", msg)
            st.rerun()

        if st.session_state.ultimo_invocado:
            st.markdown("### Últimas Invocações")
            for nh in st.session_state.ultimo_invocado:
                st.write(
                    f"• **{nh.nome}** — {CLASSES[nh.classe]['icone']} {nh.classe} | "
                    f"{estrelas_txt(nh.estrelas)} | {nh.personalidade} | Potencial `{nh.potencial}x`"
                )

    # ---------------- TREINO ----------------
    with aba_treino:
        st.subheader("Campo de Treino (30 Ouro por sessão)")
        if jogo.herois:
            mapa_t = {h.id: h for h in jogo.herois}
            hid_t = st.selectbox("Selecione o herói:", list(mapa_t.keys()), format_func=lambda k: formatar_op_heroi(mapa_t[k]), key="sel_treino")
            foco_t = st.radio("Foco do treino:", ["equilibrado", "ataque", "defesa"], horizontal=True)
            if st.button("🏋️ Treinar (30 Ouro)", disabled=jogo.ouro < 30):
                jogo.ouro -= 30
                res = mapa_t[hid_t].treinar(foco_t)
                ev_l = jogo.verificar_evento_lobby()
                jogo.salvar_jogo()
                msg = f"{mapa_t[hid_t].nome} treinou ({foco_t}): +{res['hp']} HP, +{res['atk']} ATK, +{res['def']} DEF"
                if res["subiu"]:
                    msg += f" (+{res['subiu']} nível!)"
                if ev_l:
                    msg += f" | {ev_l}"
                notificar("success", msg)
                st.rerun()

    # ---------------- FORJA ----------------
    with aba_forja:
        st.subheader("Forja de Equipamentos")
        m_cols = st.columns(len(MATERIAIS))
        for col, mat in zip(m_cols, MATERIAIS):
            col.metric(mat, jogo.materiais.get(mat, 0))
        st.divider()
        for rid, spec in RECEITAS_FORJA.items():
            mats_str = ", ".join(f"{q}x {m}" for m, q in spec["materiais"].items())
            bonus_str = f"HP +{spec['bonus_hp']} | ATK +{spec['bonus_atk']} | DEF +{spec['bonus_def']}"
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{spec['nome']}** [{spec['raridade']} • {spec['slot'].capitalize()}] — {bonus_str}  \nCusto: {spec['ouro']} Ouro, {mats_str}")
            if c2.button("⚒️ Forjar", key=f"forja_{rid}", use_container_width=True):
                ok, msg, _ = jogo.forjar_item(rid)
                notificar("success" if ok else "warning", msg)
                st.rerun()

    # ---------------- INVENTÁRIO ----------------
    with aba_inv:
        st.subheader(f"Armazém ({len(jogo.armazem)} item(ns))")
        if not jogo.armazem:
            st.caption("O armazém está vazio. Forje equipamentos ou conquiste vitórias na Torre.")
        elif jogo.herois:
            mapa_i = {h.id: h for h in jogo.herois}
            alvo_hid = st.selectbox("Equipar no herói:", list(mapa_i.keys()), format_func=lambda k: formatar_op_heroi(mapa_i[k]), key="sel_equip_h")
            alvo_h = mapa_i[alvo_hid]
            for item in list(jogo.armazem):
                ouro_d, mats_d = calcular_desmonte(item)
                mats_dt = ", ".join(f"+{q} {m}" for m, q in mats_d.items())
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.markdown(f"**{item.nome}** [{item.raridade} • {item.slot}] — {item.resumo_bonus()}")
                if c2.button("Equipar", key=f"eq_{item.id}", use_container_width=True):
                    ok, msg = alvo_h.equipar(item, armazem=jogo.armazem)
                    jogo.salvar_jogo()
                    notificar("success" if ok else "warning", msg)
                    st.rerun()
                if c3.button(f"Desmontar (+{ouro_d}o)", key=f"des_{item.id}", help=f"Rende {ouro_d} Ouro e {mats_dt}", use_container_width=True):
                    ok, msg = jogo.desmontar_item(item.id)
                    notificar("success" if ok else "warning", msg)
                    st.rerun()

        st.divider()
        st.markdown("### Desequipar de Heróis")
        for h in jogo.herois:
            if h.equip_arma or h.equip_armadura:
                c1, c2, c3 = st.columns([2, 1, 1])
                c1.write(f"**{h.nome}**")
                if h.equip_arma and c2.button(f"Tirar {h.equip_arma.nome}", key=f"uneq_w_{h.id}"):
                    _, msg = h.desequipar("arma", jogo.armazem)
                    jogo.salvar_jogo()
                    notificar("info", msg)
                    st.rerun()
                if h.equip_armadura and c3.button(f"Tirar {h.equip_armadura.nome}", key=f"uneq_a_{h.id}"):
                    _, msg = h.desequipar("armadura", jogo.armazem)
                    jogo.salvar_jogo()
                    notificar("info", msg)
                    st.rerun()

    # ---------------- ASCENSÃO ----------------
    with aba_asc:
        st.subheader("Promoção de Estrelas (1★ → 6★) & Despertar")
        if jogo.herois:
            mapa_a = {h.id: h for h in jogo.herois}
            hid_a = st.selectbox("Herói:", list(mapa_a.keys()), format_func=lambda k: formatar_op_heroi(mapa_a[k]), key="sel_asc")
            ha = mapa_a[hid_a]
            if ha.estrelas < 6:
                req = REQUISITOS_PROMOCAO[ha.estrelas]
                req_m = ", ".join(f"{q}x {m}" for m, q in req["materiais"].items())
                st.write(f"**Próxima estrela:** {ha.estrelas + 1}★ | Requer Nível `{req['nivel']}`, `{req['ouro']}` Ouro e `{req_m}`.")
                pode, motivo = ha.pode_promover(jogo.ouro, jogo.materiais)
                if not pode:
                    st.caption(f"Pendente: {motivo}")
                if st.button("⬆️ Promover Estrelas", disabled=not pode, type="primary"):
                    ok, msg, novo_ouro = ha.promover_estrelas(jogo.ouro, jogo.materiais)
                    if ok:
                        jogo.ouro = novo_ouro
                        jogo.salvar_jogo()
                        notificar("success", msg)
                    else:
                        notificar("warning", msg)
                    st.rerun()
            else:
                st.success("Este herói já está em 6★!")

            st.divider()
            if not ha.despertado:
                tem_ess = jogo.materiais.get("Essência Abissal", 0) >= 1
                st.write("Despertar manual de Talento Oculto: **120 Ouro + 1 Essência Abissal**.")
                if st.button("✨ Despertar Talento", disabled=(jogo.ouro < 120 or not tem_ess)):
                    jogo.ouro -= 120
                    jogo.materiais["Essência Abissal"] -= 1
                    _, msg = ha.aplicar_despertar()
                    jogo.salvar_jogo()
                    notificar("success", msg)
                    st.rerun()
            else:
                st.info(f"Talento já despertado: **{TALENTOS_OCULTOS[ha.talento_oculto]['nome']}**.")

    # ---------------- SÍNTESE ----------------
    with aba_sint:
        st.subheader("Síntese de Heróis")
        st.caption("O herói sacrificado é removido permanentemente; seus equipamentos voltam automaticamente para o armazém.")
        if len(jogo.herois) < 2:
            st.caption("Você precisa de pelo menos 2 heróis no elenco para realizar síntese.")
        else:
            mapa_s = {h.id: h for h in jogo.herois}
            base_id = st.selectbox("Herói principal (recebe os bônus):", list(mapa_s.keys()), format_func=lambda k: formatar_op_heroi(mapa_s[k]), key="sel_s_base")
            cand_ids = [k for k in mapa_s.keys() if k != base_id]
            sac_id = st.selectbox("Herói sacrificado:", cand_ids, format_func=lambda k: formatar_op_heroi(mapa_s[k]), key="sel_s_sac")
            conf_s = st.checkbox("Confirmo que o herói sacrificado será perdido permanentemente.", key="chk_sintese")
            if st.button("🧬 Executar Síntese", disabled=not conf_s, type="primary"):
                h_base = mapa_s[base_id]
                h_sac = mapa_s[sac_id]
                for item in h_sac.itens_totais():
                    jogo.armazem.append(item)
                jogo.herois.remove(h_sac)
                msg = h_base.absorver_sintese(h_sac)
                jogo.salvar_jogo()
                notificar("success", msg)
                st.rerun()
