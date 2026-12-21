#py -m streamlit run app.py --server.port 8505 --server.enableCORS false --server.enableXsrfProtection false
import json
import random

import streamlit as st

from combat import MotorCombate, anunciar_despertar, reduzir_trauma, registrar_ganho_laco
from data import (
    CLASSES,
    LIMITE_INVENTARIO_HEROI,
    LIMITE_PONTOS_LACO,
    MATERIAIS,
    MAX_ESTRELAS,
    MODIFICADORES_ANDAR,
    NOMES,
    PERSONALIDADES,
    RECEITAS_FORJA,
    REQUISITOS_DESPERTAR,
    REQUISITOS_PROMOCAO,
    SAVE_FILE,
    TALENTOS_OCULTOS,
    ajustar_laco,
    classificar_laco,
    sortear_modificador_andar,
)
from entities import Equipamento, Heroi, criar_equipamento_da_receita


# ==========================================
# UTILITÁRIOS VISUAIS
# ==========================================

def clamp01(valor):
    return max(0.0, min(1.0, float(valor)))


def notificar(tipo, texto):
    st.session_state.flash = (tipo, texto)


def calcular_desmonte(item):
    if item.raridade == "Comum":
        return 20, {"Sucata de Ferro": 1}
    elif item.raridade == "Raro":
        return 40, {"Sucata de Ferro": 2, "Couro Sombrio": 1}
    elif item.raridade == "Épico":
        return 75, {"Sucata de Ferro": 2, "Pedra Rúnica": 2}
    return 130, {"Pedra Rúnica": 2, "Essência Abissal": 2}


# ==========================================
# ESTADO DO JOGO EM SESSÃO (COMPATÍVEL COM JSON)
# ==========================================

class EstadoJogoWeb:
    """Mesma interface consumida por MotorCombate, mas persistindo em memória + export/import JSON."""

    def __init__(self):
        self.mostrar_scores_ia = True
        self.modificador_andar = "padrao"
        self.ultimo_save_json = ""
        self.ultimo_evento_lobby = []
        self.novo_jogo()

    def novo_jogo(self):
        self.gemas = 300
        self.ouro = 250
        self.andar = 1
        self.nivel_treino = 1
        self.nivel_forja = 1
        self.materiais = {mat: 0 for mat in MATERIAIS}
        self.materiais["Sucata de Ferro"] = 3
        self.materiais["Couro Sombrio"] = 2
        self.armazem = []
        self.herois = []
        self.memorial = []
        self.nomes_usados = set()
        self.modificador_andar = None
        self.sortear_modificador()
        self.ultimo_evento_lobby = []

        inicial = self.gerar_heroi(forcar_estrelas=1)
        self.herois.append(inicial)
        self.salvar_jogo()

    def sortear_modificador(self):
        self.modificador_andar = sortear_modificador_andar(self.andar, self.modificador_andar)

    def gerar_json_save(self):
        estado = {
            "gemas": self.gemas,
            "ouro": self.ouro,
            "andar": self.andar,
            "modificador_andar": self.modificador_andar,
            "nivel_treino": self.nivel_treino,
            "nivel_forja": self.nivel_forja,
            "materiais": self.materiais,
            "armazem": [item.to_dict() for item in self.armazem],
            "nomes_usados": list(self.nomes_usados),
            "herois": [h.to_dict() for h in self.herois],
            "memorial": [
                {"heroi": h.to_dict(), "andar": andar_morte}
                for h, andar_morte in self.memorial
            ],
        }
        return json.dumps(estado, ensure_ascii=False, indent=2)

    def salvar_jogo(self, silencioso=True):
        # Mantém o último snapshot salvo em memória (não grava arquivo no servidor).
        self.ultimo_save_json = self.gerar_json_save()

    def importar_save_json(self, conteudo_texto):
        try:
            estado = json.loads(conteudo_texto)
            if not isinstance(estado, dict):
                return False, "Formato inválido: o JSON raiz precisa ser um objeto."

            gemas = estado["gemas"]
            ouro = estado["ouro"]
            andar = estado["andar"]
            nivel_treino = estado["nivel_treino"]
            nivel_forja = estado.get("nivel_forja", 1)

            mats_salvos = estado.get("materiais", {})
            materiais = {mat: mats_salvos.get(mat, 0) for mat in MATERIAIS}
            armazem = [Equipamento.from_dict(i) for i in estado.get("armazem", [])]
            nomes_usados = set(estado["nomes_usados"])
            herois = [Heroi.from_dict(d) for d in estado["herois"]]
            memorial = [
                (Heroi.from_dict(item["heroi"]), item["andar"])
                for item in estado["memorial"]
            ]

            self.gemas = gemas
            self.ouro = ouro
            self.andar = andar
            self.nivel_treino = nivel_treino
            self.nivel_forja = nivel_forja
            self.materiais = materiais
            self.armazem = armazem
            self.nomes_usados = nomes_usados
            self.herois = herois
            self.memorial = memorial

            mod_salvo = estado.get("modificador_andar")
            if mod_salvo in MODIFICADORES_ANDAR:
                self.modificador_andar = mod_salvo
            else:
                self.modificador_andar = None
                self.sortear_modificador()

            self.ultimo_evento_lobby = []
            self.salvar_jogo()
            return True, f"Save carregado com sucesso! (Andar {self.andar} | {len(self.herois)} herói(s) vivo(s))"
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as e:
            return False, f"Não foi possível carregar o save: {e}"

    def tem_materiais(self, req_mats):
        return all(self.materiais.get(mat, 0) >= qtd for mat, qtd in req_mats.items())

    def consumir_recursos(self, ouro, req_mats):
        self.ouro -= ouro
        for mat, qtd in req_mats.items():
            self.materiais[mat] -= qtd

    def pode_forjar(self, receita):
        return self.ouro >= receita["custo_ouro"] and self.tem_materiais(receita["materiais"])

    def gerar_heroi(self, forcar_estrelas=None):
        disponiveis = [n for n in NOMES if n not in self.nomes_usados]
        if not disponiveis:
            nome = f"Recruta #{random.randint(100, 999)}"
        else:
            nome = random.choice(disponiveis)
            self.nomes_usados.add(nome)

        if forcar_estrelas:
            estrelas = forcar_estrelas
        else:
            roll = random.random()
            if roll < 0.55:
                estrelas = 1
            elif roll < 0.85:
                estrelas = 2
            elif roll < 0.97:
                estrelas = 3
            else:
                estrelas = 4

        classe = random.choice(list(CLASSES.keys()))
        personalidade = random.choice(PERSONALIDADES)
        potencial = round(random.uniform(1.0, 1.5), 2)
        return Heroi(nome, estrelas, classe, personalidade, potencial)

    def verificar_evento_lobby(self):
        if not self.herois or random.random() > 0.65:
            return

        linhas = []

        def log(msg=""):
            if msg:
                linhas.append(msg.strip())

        traumatizados = [h for h in self.herois if h.trauma]

        if traumatizados and len(self.herois) >= 2 and random.random() < 0.45:
            abatido = random.choice(traumatizados)
            outros = [h for h in self.herois if h.id != abatido.id]
            apoio = max(outros, key=lambda x: abatido.obter_pontos_laco(x))
            log(f"{apoio.nome} sentou-se ao lado de {abatido.nome} após a perda de {abatido.trauma['vitima']}.")
            reduzir_trauma(abatido, f"apoio de {apoio.nome}", log_fn=log)
            pts, _, _, _ = registrar_ganho_laco(apoio, abatido, 12, prefixo="", log_fn=log)
            log(f"Afinidade entre {apoio.nome} e {abatido.nome}: +12 ({pts} pts).")

        elif self.memorial and random.random() < 0.30:
            sobrevivente = random.choice(self.herois)
            caido, andar_morte = self.memorial[-1]
            ganho_atk = random.randint(2, 4)
            ganho_hp = random.randint(6, 12)
            sobrevivente.atk += ganho_atk
            sobrevivente.hp_max += ganho_hp
            sobrevivente.restaurar_hp()
            log(f"{sobrevivente.nome} passou horas diante do memorial de {caido.nome} (morto no Andar {andar_morte}).")
            log(f"A perda endureceu sua determinação: +{ganho_hp} HP Máx | +{ganho_atk} ATK.")
            if sobrevivente.trauma and sobrevivente.trauma["vitima"] == caido.nome:
                reduzir_trauma(sobrevivente, "catarse no memorial", log_fn=log)

        elif len(self.herois) >= 2:
            h1, h2 = random.sample(self.herois, 2)
            tipo = random.choice(["sparring", "mentoria", "atrito", "descoberta", "sucata"])

            if tipo == "sparring":
                ganho1 = max(1, int(2 * h1.potencial))
                ganho2 = max(1, int(2 * h2.potencial))
                h1.atk += ganho1
                h2.atk += ganho2
                log(f"{h1.nome} e {h2.nome} travaram um duelo de treino na praça do Lobby!")
                log(f"{h1.nome} (+{ganho1} ATK) | {h2.nome} (+{ganho2} ATK).")
                pts, _, _, _ = registrar_ganho_laco(h1, h2, 10, prefixo="", log_fn=log)
                log(f"Laço entre {h1.nome} e {h2.nome}: +10 ({pts} pts).")

            elif tipo == "mentoria":
                veterano, novato = (h1, h2) if h1.nivel >= h2.nivel else (h2, h1)
                ganho_def = max(1, int(2 * novato.potencial))
                ganho_hp = int(8 * novato.potencial)
                novato.defesa += ganho_def
                novato.hp_max += ganho_hp
                novato.restaurar_hp()
                log(f"{veterano.nome} ({veterano.classe}) instruiu {novato.nome} sobre postura defensiva na Torre.")
                log(f"{novato.nome} recebeu: +{ganho_hp} HP Máx | +{ganho_def} DEF.")
                pts, _, _, _ = registrar_ganho_laco(veterano, novato, 12, prefixo="", log_fn=log)
                log(f"Laço entre {veterano.nome} e {novato.nome}: +12 ({pts} pts).")

            elif tipo == "atrito":
                ouro_perdido = min(self.ouro, random.randint(15, 35))
                self.ouro -= ouro_perdido
                ganho_atk = random.randint(1, 3)
                h1.atk += ganho_atk
                log(f"Discussão acalorada entre {h1.nome} ({h1.personalidade}) e {h2.nome} ({h2.personalidade})!")
                log(f"Destruíram equipamentos (-{ouro_perdido} Ouro), mas {h1.nome} ganhou +{ganho_atk} ATK.")
                pts, _, _, _ = ajustar_laco(h1, h2, -6)
                log(f"A relação entre {h1.nome} e {h2.nome} esfriou (-6 -> {pts} pts).")

            elif tipo == "descoberta":
                ouro_achado = random.randint(35, 80)
                self.ouro += ouro_achado
                log(f"Enquanto exploravam os arredores do Altar, {h1.nome} e {h2.nome} acharam um cofre antigo!")
                log(f"Recompensa coletada: +{ouro_achado} Ouro.")
                pts, _, _, _ = registrar_ganho_laco(h1, h2, 10, prefixo="", log_fn=log)
                log(f"Laço entre {h1.nome} e {h2.nome}: +10 ({pts} pts).")

            elif tipo == "sucata":
                mat = random.choices(
                    ["Sucata de Ferro", "Couro Sombrio", "Pedra Rúnica"],
                    weights=[50, 35, 15],
                    k=1
                )[0]
                qtd = random.randint(1, 2)
                self.materiais[mat] = self.materiais.get(mat, 0) + qtd
                log(f"{h1.nome} e {h2.nome} recuperaram +{qtd} {mat} nos destroços próximos à Forja.")
                pts, _, _, _ = registrar_ganho_laco(h1, h2, 6, prefixo="", log_fn=log)
                log(f"Laço entre {h1.nome} e {h2.nome}: +6 ({pts} pts).")

        else:
            h = self.herois[0]
            if random.random() < 0.5:
                ganho_hp = int(10 * h.potencial)
                h.hp_max += ganho_hp
                h.restaurar_hp()
                log(f"Sozinho no pátio silencioso, {h.nome} treinou até a exaustão.")
                log(f"Resistência ampliada: +{ganho_hp} HP Máx.")
            else:
                h.potencial = round(min(2.00, h.potencial + 0.03), 2)
                log(f"{h.nome} decifrou anotações antigas na parede do alojamento!")
                log(f"Potencial de crescimento elevado para {h.potencial:.2f}x.")

        self.ultimo_evento_lobby = linhas
        self.salvar_jogo()


# ==========================================
# INICIALIZAÇÃO DO STREAMLIT
# ==========================================

st.set_page_config(page_title="Pick Me Up — Torre & Lobby", page_icon="🗼", layout="wide")

if "jogo" not in st.session_state:
    st.session_state.jogo = EstadoJogoWeb()
if "sessao_combate" not in st.session_state:
    st.session_state.sessao_combate = None
if "flash" not in st.session_state:
    st.session_state.flash = None
if "ultimo_invocado" not in st.session_state:
    st.session_state.ultimo_invocado = None

jogo = st.session_state.jogo
sessao = st.session_state.sessao_combate


# ==========================================
# BARRA LATERAL (SAVE JSON & OPÇÕES)
# ==========================================

with st.sidebar:
    st.header("💾 Save & Opções")
    st.caption("Cada navegador tem seu próprio progresso. Use os botões abaixo para salvar ou levar seu save entre PC e celular.")

    if sessao is not None and not sessao.finalizado:
        st.caption("⚠️ Em combate: o download abaixo contém o save de antes da entrada neste andar.")

    st.download_button(
        label=f"⬇️ Baixar {SAVE_FILE}",
        data=jogo.ultimo_save_json,
        file_name=SAVE_FILE,
        mime="application/json",
    )

    st.divider()
    arquivo_save = st.file_uploader(
        "Carregar save (.json)",
        type=["json"],
        key="uploader_save",
    )
    if arquivo_save is not None:
        if st.button("📥 Aplicar Save Carregado", key="btn_aplicar_save"):
            try:
                texto = arquivo_save.getvalue().decode("utf-8-sig")
            except UnicodeDecodeError:
                notificar("error", "Arquivo inválido: não está em codificação UTF-8.")
                st.rerun()
            else:
                ok, msg = jogo.importar_save_json(texto)
                if ok:
                    st.session_state.sessao_combate = None
                    st.session_state.ultimo_invocado = None
                    notificar("success", msg)
                else:
                    notificar("error", msg)
                st.rerun()

    st.divider()
    novo_toggle = st.toggle("Mostrar scores da Utility AI", value=jogo.mostrar_scores_ia)
    if novo_toggle != jogo.mostrar_scores_ia:
        jogo.mostrar_scores_ia = novo_toggle

    st.divider()
    with st.expander("🗑️ Resetar Progresso"):
        conf_reset = st.checkbox("Confirmo que desejo começar do zero", key="chk_reset")
        if st.button("Iniciar Novo Jogo", disabled=not conf_reset, key="btn_reset"):
            jogo.novo_jogo()
            st.session_state.sessao_combate = None
            st.session_state.ultimo_invocado = None
            notificar("info", "Novo jogo iniciado!")
            st.rerun()


# ==========================================
# CABEÇALHO GLOBAL
# ==========================================

mod_info_atual = MODIFICADORES_ANDAR[jogo.modificador_andar]
st.title("🗼 Pick Me Up — Lobby & Torre")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Andar", jogo.andar)
c2.metric("Modificador", mod_info_atual["nome"])
c3.metric("Ouro", jogo.ouro)
c4.metric("Gemas", jogo.gemas)
c5.metric("Heróis Vivos", len(jogo.herois))

# Mensagens rápidas (feedback do último clique)
if st.session_state.flash:
    tipo_flash, texto_flash = st.session_state.flash
    st.session_state.flash = None
    if tipo_flash == "success":
        st.success(texto_flash)
    elif tipo_flash == "warning":
        st.warning(texto_flash)
    elif tipo_flash == "error":
        st.error(texto_flash)
    else:
        st.info(texto_flash)

# Evento aleatório recente no Lobby
if jogo.ultimo_evento_lobby and sessao is None:
    with st.container(border=True):
        col_ev, col_btn = st.columns([5, 1])
        with col_ev:
            st.markdown("**📣 Evento no Lobby**")
            for linha in jogo.ultimo_evento_lobby:
                st.write(linha)
        with col_btn:
            if st.button("Fechar", key="btn_fechar_evento"):
                jogo.ultimo_evento_lobby = []
                st.rerun()


# ==========================================
# MODO ARENA DE COMBATE
# ==========================================

def renderizar_combate(sessao_ativa):
    mod_info = sessao_ativa.mod_info
    selo = sessao_ativa.contexto_andar["selo"]
    turnos_obj = sessao_ativa.contexto_andar["turnos_objetivo"]

    titulo_andar = f"Andar {sessao_ativa.andar}"
    if sessao_ativa.eh_chefe_duplo:
        titulo_andar += " — CHEFE DUPLO!"
    elif sessao_ativa.eh_chefe:
        titulo_andar += " — ANDAR DE CHEFE!"

    if sessao_ativa.mod_chave == "defesa":
        info_turno = f"Turno {sessao_ativa.turno}/{turnos_obj}"
    else:
        info_turno = f"Turno {sessao_ativa.turno}"

    with st.container(border=True):
        st.subheader(f"⚔️ {titulo_andar} | {info_turno}")
        st.markdown(f"**Modificador:** `{mod_info['nome']}` — {mod_info['desc']}")
        if selo:
            pct_selo = clamp01(selo["hp"] / selo["hp_max"])
            st.progress(pct_selo, text=f"🔷 {selo['nome']}: {selo['hp']}/{selo['hp_max']} HP | DEF {selo['defesa']}")

    col_herois, col_inimigos = st.columns([1.15, 1])

    with col_herois:
        st.markdown("### 🛡️ Esquadrão")
        for h in sessao_ativa.esquadrao:
            with st.container(border=True):
                estrelas = "★" * h.estrelas
                if not h.vivo:
                    st.markdown(f"**† {h.nome}** [{estrelas}] — *Morto em combate*")
                    st.progress(0.0, text=f"HP: 0/{h.hp_max_total}")
                    continue

                estados = []
                if h.talento_desperto:
                    estados.append(f"✨ {TALENTOS_OCULTOS[h.talento_oculto]['nome']}")
                if h.lacos_ativos_combate:
                    estados.append(f"🤝 Sinergia x{h.mult_laco_atk:.2f}")
                if h.lider_presente:
                    estados.append("👑 Aura Líder")
                if h.determinacao_inquebravel:
                    estados.append("🔥 Determinação")
                if h.furia_vinganca:
                    estados.append("😡 Fúria Vingadora")
                if h.choque_luto:
                    estados.append("😰 Choque")
                if h.trauma:
                    estados.append(f"💔 Trauma Nv.{h.trauma['nivel']}")

                st.markdown(f"**{h.nome}** [{estrelas}] — Nv.{h.nivel} {h.classe} ({h.personalidade})")
                if estados:
                    st.caption(" | ".join(estados))

                pct_hp = clamp01(h.hp / h.hp_max_total)
                st.progress(pct_hp, text=f"❤️ HP: {h.hp}/{h.hp_max_total}")
                if h.escudo > 0:
                    pct_esc = clamp01(h.escudo / h.hp_max_total)
                    st.progress(pct_esc, text=f"🟦 Escudo: {h.escudo}")

                st.caption(f"ATK: {h.atk_combate} | DEF: {h.defesa_combate} | Aggro: {h.aggro_total}")
                cds_txt = " | ".join(
                    f"{nome}: {'PRONTA' if cd == 0 else f'CD {cd}'}"
                    for nome, cd in h.cooldowns.items()
                )
                st.caption(f"Skills: {cds_txt}")

    with col_inimigos:
        st.markdown("### 👹 Inimigos")
        for ini in sessao_ativa.inimigos:
            with st.container(border=True):
                if not ini.vivo:
                    st.markdown(f"~~{ini.nome}~~ — *Abatido*")
                    st.progress(0.0, text=f"HP: 0/{ini.hp_max}")
                    continue

                st.markdown(f"**{ini.nome}**")
                pct_ini = clamp01(ini.hp / ini.hp_max)
                st.progress(pct_ini, text=f"HP: {ini.hp}/{ini.hp_max}")
                debuff = f" | ⚠️ DEF -35% ({ini.def_reduzida_turnos}t)" if ini.def_reduzida_turnos > 0 else ""
                st.caption(f"ATK: {ini.atk} | DEF: {ini.defesa_efetiva}{debuff}")

    st.divider()

    if not sessao_ativa.finalizado:
        st.markdown("### 🎯 Diretriz do Mestre")
        label_def = (
            "3️⃣ Defesa Fechada (-ATK/+DEF/Selo -25%)"
            if sessao_ativa.mod_chave == "defesa"
            else "3️⃣ Defesa Fechada (-ATK/+DEF)"
        )
        b1, b2, b3, b4 = st.columns(4)
        ordem_escolhida = None
        if b1.button("1️⃣ Manter Formação", key="btn_ord_1"):
            ordem_escolhida = "1"
        if b2.button("2️⃣ Pressão Total (+ATK/-DEF)", key="btn_ord_2"):
            ordem_escolhida = "2"
        if b3.button(label_def, key="btn_ord_3"):
            ordem_escolhida = "3"
        if b4.button("4️⃣ Recuar da Torre", key="btn_ord_4"):
            ordem_escolhida = "4"

        if ordem_escolhida is not None:
            motor = MotorCombate(jogo, log_fn=None, delay=0.0)
            motor.executar_turno(sessao_ativa, ordem_escolhida)
            st.rerun()
    else:
        if sessao_ativa.resultado in ("vitoria", "vitoria_defesa", "vitoria_defesa_total"):
            st.success("🎉 Expedição concluída com vitória! Recompensas e avanços já foram aplicados.")
        elif sessao_ativa.resultado == "recuo":
            st.warning("🏃 Recuo tático realizado. Os sobreviventes voltaram ao Lobby.")
        elif sessao_ativa.resultado == "selo_destruido":
            st.error("💥 O Selo Rúnico foi destruído! Retirada forçada sem recompensas.")
        else:
            st.error("☠️ Derrota total. Todo o esquadrão caiu na Torre.")

        if st.button("⬅️ Voltar ao Lobby", key="btn_voltar_lobby"):
            st.session_state.sessao_combate = None
            st.rerun()

    st.markdown("### 📜 Registro de Combate")
    blocos_reversos = list(reversed(sessao_ativa.blocos_log))
    for i, bloco in enumerate(blocos_reversos):
        texto_bloco = "\n".join(bloco["linhas"])
        if i == 0:
            with st.container(border=True):
                st.markdown(f"**{bloco['titulo']}**")
                st.code(texto_bloco, language=None)
        else:
            with st.expander(bloco["titulo"], expanded=False):
                st.code(texto_bloco, language=None)


# ==========================================
# ABAS DO LOBBY
# ==========================================

def renderizar_aba_torre():
    st.subheader(f"Reconhecimento do Andar {jogo.andar}")
    with st.container(border=True):
        st.markdown(f"**Modificador Ativo:** `{mod_info_atual['nome']}`")
        st.write(mod_info_atual["desc"])
        if mod_info_atual["mult_ouro"] > 1.0 or mod_info_atual["bonus_gemas"] > 0:
            pct_ouro = int(round((mod_info_atual["mult_ouro"] - 1.0) * 100))
            st.caption(f"Bônus de recompensa: +{pct_ouro}% Ouro | +{mod_info_atual['bonus_gemas']} Gemas")
        if jogo.andar % 3 == 0:
            st.warning("⚠️ Este é um andar múltiplo de 3: presença garantida de Chefe!")

    if not jogo.herois:
        st.error("Você não tem heróis vivos! Vá para a aba **Gacha** e use a Invocação de Emergência.")
        return

    mapa_herois = {h.id: h for h in jogo.herois}
    selecionados_ids = st.multiselect(
        "Selecione até 3 heróis para o esquadrão:",
        options=[h.id for h in jogo.herois],
        default=[h.id for h in jogo.herois[:3]],
        max_selections=3,
        format_func=lambda hid: (
            f"{mapa_herois[hid].nome} [{'★' * mapa_herois[hid].estrelas}] "
            f"Nv.{mapa_herois[hid].nivel} {mapa_herois[hid].classe} ({mapa_herois[hid].personalidade})"
        ),
        key="sel_esquadrao_ids",
    )

    esquadrao = [mapa_herois[hid] for hid in selecionados_ids]
    if esquadrao:
        cols = st.columns(len(esquadrao))
        for col, h in zip(cols, esquadrao):
            with col:
                with st.container(border=True):
                    st.markdown(f"**{h.nome}** [{'★' * h.estrelas}]")
                    st.caption(f"{h.classe} | {h.personalidade} | Nv.{h.nivel}")
                    st.progress(clamp01(h.hp / h.hp_max_total), text=f"HP: {h.hp_max_total}")
                    st.caption(f"ATK {h.atk_total} | DEF {h.defesa_total} | Aggro {h.aggro_total}")
                    st.caption(f"Talento: {h.nome_talento_exibicao()}")
                    if h.trauma:
                        st.warning(h.resumo_trauma())
                    sinergias = []
                    for outro in esquadrao:
                        if outro.id == h.id:
                            continue
                        nv, rot, bonus = classificar_laco(h.obter_pontos_laco(outro))
                        if nv > 0:
                            sinergias.append(f"{outro.nome} ({rot} +{int(bonus * 100)}%)")
                    if sinergias:
                        st.caption("🤝 " + ", ".join(sinergias))

    if st.button("⚔️ Entrar na Torre", disabled=(len(esquadrao) == 0), key="btn_entrar_torre"):
        motor = MotorCombate(jogo, log_fn=None, delay=0.0)
        st.session_state.sessao_combate = motor.iniciar_sessao(esquadrao)
        st.rerun()


def renderizar_aba_elenco():
    st.subheader("Elenco Ativo, Laços e Memorial")
    if not jogo.herois:
        st.info("Nenhum herói vivo no momento.")
    else:
        vivos_por_id = {x.id: x for x in jogo.herois}
        for h in jogo.herois:
            with st.container(border=True):
                st.markdown(f"### {h.nome} [{'★' * h.estrelas}] — Nv.{h.nivel} {h.classe} ({h.personalidade})")
                st.progress(clamp01(h.hp / h.hp_max_total), text=f"HP: {h.hp}/{h.hp_max_total}")
                st.caption(
                    f"ATK: {h.atk_total} | DEF: {h.defesa_total} | Aggro: {h.aggro_total} | "
                    f"Potencial: {h.potencial:.2f}x | Exp: {h.expedicoes_sobrevividas} | "
                    f"Abates: {h.abates} | Chefes: {h.abates_chefe}"
                )
                st.caption(f"Skills: {h.resumo_habilidades()}")
                st.caption(f"Equipamentos: {h.resumo_equipamentos()}")
                st.caption(f"Talento: {h.nome_talento_exibicao()} — {h.descricao_talento_exibicao()}")

                if h.trauma:
                    imune_txt = " (anulado por Vontade Inquebrável)" if h.possui_talento("inquebravel") else ""
                    st.warning(f"💔 {h.resumo_trauma()}{imune_txt}")

                lacos_vivos = sorted(
                    ((oid, info) for oid, info in h.lacos.items() if oid in vivos_por_id),
                    key=lambda item: item[1]["pontos"],
                    reverse=True,
                )
                if lacos_vivos:
                    with st.expander(f"🤝 Laços ({len(lacos_vivos)})"):
                        for _, info in lacos_vivos:
                            pts = info["pontos"]
                            nv, rotulo, bonus = classificar_laco(pts)
                            bonus_txt = f"+{int(bonus * 100)}% ATK/DEF" if nv > 0 else "sem bônus ainda"
                            st.progress(
                                clamp01(pts / LIMITE_PONTOS_LACO),
                                text=f"{info['nome']}: {pts}/{LIMITE_PONTOS_LACO} pts [{rotulo} | {bonus_txt}]",
                            )

    st.divider()
    st.subheader("🪦 Memorial dos Caídos (Permadeath)")
    if not jogo.memorial:
        st.caption("Nenhuma baixa registrada até o momento.")
    else:
        for h, andar_morte in jogo.memorial:
            tal_txt = f" | {h.nome_talento_exibicao()}" if h.talento_desperto else ""
            st.write(
                f"† **{h.nome}** [{'★' * h.estrelas}] ({h.classe}{tal_txt}) — "
                f"Morto no Andar {andar_morte} (Abates: {h.abates}, Exp: {h.expedicoes_sobrevividas})"
            )


def renderizar_aba_gacha():
    st.subheader("✨ Altar de Invocação (Gacha)")
    custo = 100
    st.write(f"Gemas disponíveis: **{jogo.gemas}** | Custo por invocação: **{custo} Gemas**")
    st.caption("Chances: 55% ★ | 30% ★★ | 12% ★★★ | 3% ★★★★")

    emergencia = (jogo.gemas < custo and len(jogo.herois) == 0)
    if emergencia:
        st.warning("Elenco vazio e sem gemas! Invocação de Emergência (1★ gratuita) liberada.")
        if st.button("Invocação de Emergência", key="btn_gacha_emerg"):
            heroi = jogo.gerar_heroi(forcar_estrelas=1)
            jogo.herois.append(heroi)
            st.session_state.ultimo_invocado = heroi
            jogo.salvar_jogo()
            notificar("success", f"Invocação de Emergência: {heroi.nome} ({heroi.classe}) chegou ao Lobby!")
            st.rerun()
    else:
        if st.button("Invocar Herói (100 Gemas)", disabled=(jogo.gemas < custo), key="btn_gacha"):
            jogo.gemas -= custo
            heroi = jogo.gerar_heroi()
            jogo.herois.append(heroi)
            st.session_state.ultimo_invocado = heroi
            jogo.salvar_jogo()
            jogo.verificar_evento_lobby()
            if heroi.estrelas >= 3:
                notificar("success", f"BRILHO RARO! Você invocou {heroi.nome} [{'★' * heroi.estrelas}] ({heroi.classe})!")
            else:
                notificar("info", f"Você invocou {heroi.nome} [{'★' * heroi.estrelas}] ({heroi.classe}).")
            st.rerun()

    if st.session_state.ultimo_invocado is not None:
        h = st.session_state.ultimo_invocado
        with st.container(border=True):
            st.markdown(f"**Último Invocado:** {h.nome} [{'★' * h.estrelas}] — {h.classe} ({h.personalidade})")
            st.caption(f"HP {h.hp_max_total} | ATK {h.atk_total} | DEF {h.defesa_total} | Potencial {h.potencial:.2f}x")
            st.caption(f"Skills: {h.resumo_habilidades()}")


def renderizar_aba_treino():
    st.subheader(f"🏋️ Campo de Treinamento (Nível {jogo.nivel_treino})")
    custo_up = jogo.nivel_treino * 150
    col_a, col_b = st.columns([2, 1])
    col_a.write(f"Ouro disponível: **{jogo.ouro}** | Bônus da instalação: **+{int((jogo.nivel_treino - 1) * 15)}%** nos ganhos")
    if col_b.button(f"Melhorar Campo ({custo_up} Ouro)", disabled=(jogo.ouro < custo_up), key="btn_up_treino"):
        jogo.ouro -= custo_up
        jogo.nivel_treino += 1
        jogo.salvar_jogo()
        jogo.verificar_evento_lobby()
        notificar("success", f"Campo de Treinamento evoluído para Nível {jogo.nivel_treino}!")
        st.rerun()

    st.divider()
    if not jogo.herois:
        st.info("Nenhum herói disponível para treinar.")
        return

    for h in jogo.herois:
        custo = h.nivel * 40
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{h.nome}** [{'★' * h.estrelas}] — Nv.{h.nivel} {h.classe} (Pot {h.potencial:.2f}x)")
                st.caption(f"HP {h.hp_max_total} | ATK {h.atk_total} | DEF {h.defesa_total}")
            with c2:
                if st.button(f"Treinar ({custo} Ouro)", disabled=(jogo.ouro < custo), key=f"btn_tr_{h.id}"):
                    jogo.ouro -= custo
                    ghp, gatk, gdef = h.treinar(jogo.nivel_treino)
                    jogo.salvar_jogo()
                    jogo.verificar_evento_lobby()
                    notificar("success", f"{h.nome} subiu para Nv.{h.nivel}! (+{ghp} HP, +{gatk} ATK, +{gdef} DEF)")
                    st.rerun()


def renderizar_aba_forja():
    st.subheader(f"⚒️ Forja do Lobby (Nível {jogo.nivel_forja})")
    cols_mat = st.columns(len(MATERIAIS))
    for col, mat in zip(cols_mat, MATERIAIS):
        col.metric(mat, jogo.materiais.get(mat, 0))

    custo_up = jogo.nivel_forja * 180
    if st.button(f"Melhorar Forja ({custo_up} Ouro)", disabled=(jogo.ouro < custo_up), key="btn_up_forja"):
        jogo.ouro -= custo_up
        jogo.nivel_forja += 1
        jogo.salvar_jogo()
        notificar("success", f"Forja evoluída para Nível {jogo.nivel_forja}!")
        st.rerun()

    st.divider()
    st.markdown("### Receitas Disponíveis")
    for i, r in enumerate(RECEITAS_FORJA):
        pode = jogo.pode_forjar(r)
        custo_mats = ", ".join(f"{q}x {m}" for m, q in r["materiais"].items())
        bonus = Equipamento(r["nome"], r["slot"], "Comum", r["hp"], r["atk"], r["def"], r["aggro"]).resumo_bonus()
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{r['nome']}** [{r['slot']}] — Base: {bonus}")
                st.caption(f"Custo: {r['custo_ouro']} Ouro + {custo_mats}")
            with c2:
                if st.button("Forjar", disabled=not pode, key=f"btn_forjar_{i}"):
                    jogo.consumir_recursos(r["custo_ouro"], r["materiais"])
                    novo_item = criar_equipamento_da_receita(r, jogo.nivel_forja)
                    jogo.armazem.append(novo_item)
                    jogo.salvar_jogo()
                    prefixo = "OBRA-PRIMA! " if novo_item.raridade in ("Épico", "Lendário") else ""
                    notificar("success", f"{prefixo}Forjado: {novo_item}")
                    st.rerun()

    st.divider()
    st.markdown(f"### Armazém do Lobby ({len(jogo.armazem)} item(ns))")
    if not jogo.armazem:
        st.caption("Nenhum equipamento guardado no momento.")
    else:
        for i, item in enumerate(jogo.armazem):
            ouro_r, mats_r = calcular_desmonte(item)
            mats_txt = ", ".join(f"+{q} {m}" for m, q in mats_r.items())
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                c1.write(str(item))
                c1.caption(f"Desmonte: +{ouro_r} Ouro | {mats_txt}")
                if c2.button("Desmontar", key=f"btn_desm_{i}"):
                    removido = jogo.armazem.pop(i)
                    jogo.ouro += ouro_r
                    for m, q in mats_r.items():
                        jogo.materiais[m] = jogo.materiais.get(m, 0) + q
                    jogo.salvar_jogo()
                    notificar("info", f"{removido.nome} desmontado (+{ouro_r} Ouro | {mats_txt}).")
                    st.rerun()


def renderizar_aba_inventario():
    st.subheader("🎒 Equipamentos e Mochilas")
    if not jogo.herois:
        st.info("Nenhum herói vivo no momento.")
        return

    mapa = {h.id: h for h in jogo.herois}
    hid = st.selectbox(
        "Escolha um herói:",
        options=[h.id for h in jogo.herois],
        format_func=lambda x: f"{mapa[x].nome} [{'★' * mapa[x].estrelas}] — {mapa[x].classe}",
        key="sel_inv_heroi",
    )
    heroi = mapa[hid]

    st.caption(
        f"Stats Totais: HP {heroi.hp_max_total} (base {heroi.hp_max} +{heroi.bonus_hp_equip}) | "
        f"ATK {heroi.atk_total} (base {heroi.atk} +{heroi.bonus_atk_equip}) | "
        f"DEF {heroi.defesa_total} (base {heroi.defesa} +{heroi.bonus_def_equip}) | "
        f"Aggro {heroi.aggro_total}"
    )

    col_eq1, col_eq2 = st.columns(2)
    for col, slot in ((col_eq1, "Arma"), (col_eq2, "Armadura")):
        with col:
            with st.container(border=True):
                eq = heroi.equipamentos[slot]
                st.markdown(f"**{slot} Equipada**")
                if eq:
                    st.write(str(eq))
                    if st.button(f"Desequipar {slot}", key=f"btn_deseq_{heroi.id}_{slot}"):
                        heroi.equipamentos[slot] = None
                        heroi.restaurar_hp()
                        if len(heroi.inventario) < LIMITE_INVENTARIO_HEROI:
                            heroi.inventario.append(eq)
                            destino = "a mochila do herói"
                        else:
                            jogo.armazem.append(eq)
                            destino = "o Armazém (mochila cheia)"
                        jogo.salvar_jogo()
                        notificar("info", f"{eq.nome} desequipado para {destino}.")
                        st.rerun()
                else:
                    st.caption("Vazio")

    st.markdown(f"### Mochila de {heroi.nome} ({len(heroi.inventario)}/{LIMITE_INVENTARIO_HEROI})")
    if not heroi.inventario:
        st.caption("Mochila vazia.")
    else:
        for i, item in enumerate(heroi.inventario):
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.write(str(item))
                if c2.button("Equipar", key=f"btn_eq_moch_{heroi.id}_{i}"):
                    escolhido = heroi.inventario.pop(i)
                    antigo = heroi.equipar(escolhido)
                    if antigo:
                        heroi.inventario.append(antigo)
                    jogo.salvar_jogo()
                    notificar("success", f"{heroi.nome} equipou {escolhido.nome}.")
                    st.rerun()
                if c3.button("P/ Armazém", key=f"btn_ret_moch_{heroi.id}_{i}"):
                    escolhido = heroi.inventario.pop(i)
                    jogo.armazem.append(escolhido)
                    jogo.salvar_jogo()
                    notificar("info", f"{escolhido.nome} devolvido ao Armazém.")
                    st.rerun()

    st.divider()
    st.markdown(f"### Armazém do Lobby ({len(jogo.armazem)} item(ns))")
    if not jogo.armazem:
        st.caption("Armazém vazio.")
    else:
        mochila_cheia = len(heroi.inventario) >= LIMITE_INVENTARIO_HEROI
        for i, item in enumerate(jogo.armazem):
            with st.container(border=True):
                c1, c2, c3 = st.columns([3, 1, 1])
                c1.write(str(item))
                if c2.button("Equipar", key=f"btn_eq_arm_{heroi.id}_{i}"):
                    escolhido = jogo.armazem.pop(i)
                    antigo = heroi.equipar(escolhido)
                    if antigo:
                        jogo.armazem.append(antigo)
                    jogo.salvar_jogo()
                    notificar("success", f"{heroi.nome} equipou {escolhido.nome}.")
                    st.rerun()
                if c3.button("P/ Mochila", disabled=mochila_cheia, key=f"btn_mov_arm_{heroi.id}_{i}"):
                    escolhido = jogo.armazem.pop(i)
                    heroi.inventario.append(escolhido)
                    jogo.salvar_jogo()
                    notificar("info", f"{escolhido.nome} movido para a mochila de {heroi.nome}.")
                    st.rerun()


def renderizar_aba_ascensao():
    st.subheader("🌟 Santuário de Ascensão (Promoção & Despertar)")
    if not jogo.herois:
        st.info("Nenhum herói vivo no momento.")
        return

    mapa = {h.id: h for h in jogo.herois}
    hid = st.selectbox(
        "Escolha um herói:",
        options=[h.id for h in jogo.herois],
        format_func=lambda x: f"{mapa[x].nome} [{'★' * mapa[x].estrelas}] — Nv.{mapa[x].nivel} {mapa[x].classe}",
        key="sel_asc_heroi",
    )
    heroi = mapa[hid]

    col_prom, col_desp = st.columns(2)

    with col_prom:
        with st.container(border=True):
            st.markdown("### Promoção de Estrelas")
            if heroi.estrelas >= MAX_ESTRELAS:
                st.success(f"{heroi.nome} já atingiu o auge ({MAX_ESTRELAS}★)!")
            else:
                alvo_est = heroi.estrelas + 1
                req = REQUISITOS_PROMOCAO[alvo_est]
                previa = heroi.simular_ganho_promocao()
                st.markdown(f"**{heroi.estrelas}★ → {alvo_est}★**")
                st.caption(
                    f"Ganho previsto: +{previa['ganho_hp']} HP Máx | +{previa['ganho_atk']} ATK | "
                    f"+{previa['ganho_def']} DEF | +{previa['ganho_pot']:.2f}x Potencial"
                )
                checks = [
                    ("Nível", heroi.nivel >= req["nivel"], f"{heroi.nivel}/{req['nivel']}"),
                    ("Expedições", heroi.expedicoes_sobrevividas >= req["expedicoes"],
                     f"{heroi.expedicoes_sobrevividas}/{req['expedicoes']}"),
                    ("Abates", heroi.abates >= req["abates"], f"{heroi.abates}/{req['abates']}"),
                    ("Ouro", jogo.ouro >= req["ouro"], f"{jogo.ouro}/{req['ouro']}"),
                ]
                for mat, qtd in req["materiais"].items():
                    atual = jogo.materiais.get(mat, 0)
                    checks.append((mat, atual >= qtd, f"{atual}/{qtd}"))

                pode = all(ok for _, ok, _ in checks)
                for rotulo, ok, status_txt in checks:
                    st.write(f"{'✅' if ok else '❌'} {rotulo}: {status_txt}")

                if st.button(f"Promover para {alvo_est}★", disabled=not pode, key=f"btn_prom_{heroi.id}"):
                    jogo.consumir_recursos(req["ouro"], req["materiais"])
                    res = heroi.promover_estrelas()
                    jogo.salvar_jogo()
                    jogo.verificar_evento_lobby()
                    notificar(
                        "success",
                        f"{heroi.nome} ascendeu para {'★' * heroi.estrelas}! "
                        f"(+{res['ganho_hp']} HP, +{res['ganho_atk']} ATK, +{res['ganho_def']} DEF)",
                    )
                    st.rerun()

    with col_desp:
        with st.container(border=True):
            st.markdown("### Rito de Despertar (Talento Oculto)")
            if heroi.talento_desperto:
                st.success(f"Desperto: **{heroi.nome_talento_exibicao()}**")
                st.write(heroi.descricao_talento_exibicao())
                if heroi.origem_despertar:
                    st.caption(f"Origem: {heroi.origem_despertar}")
            else:
                req = REQUISITOS_DESPERTAR
                veterano_ok = (
                    heroi.expedicoes_sobrevividas >= req["expedicoes"]
                    or heroi.abates >= req["abates"]
                )
                checks = [
                    ("Nível mínimo", heroi.nivel >= req["nivel"], f"{heroi.nivel}/{req['nivel']}"),
                    (
                        f"Expedições ({req['expedicoes']}) OU Abates ({req['abates']})",
                        veterano_ok,
                        f"{heroi.expedicoes_sobrevividas} exp / {heroi.abates} abates",
                    ),
                    ("Ouro", jogo.ouro >= req["ouro"], f"{jogo.ouro}/{req['ouro']}"),
                ]
                for mat, qtd in req["materiais"].items():
                    atual = jogo.materiais.get(mat, 0)
                    checks.append((mat, atual >= qtd, f"{atual}/{qtd}"))

                pode = all(ok for _, ok, _ in checks)
                for rotulo, ok, status_txt in checks:
                    st.write(f"{'✅' if ok else '❌'} {rotulo}: {status_txt}")

                if st.button("Realizar Rito de Despertar", disabled=not pode, key=f"btn_desp_{heroi.id}"):
                    jogo.consumir_recursos(req["ouro"], req["materiais"])
                    logs = []
                    info = heroi.aplicar_despertar("no Santuário de Ascensão", em_combate=False)
                    anunciar_despertar(heroi, info, "Rito do Santuário", log_fn=logs.append)
                    jogo.salvar_jogo()
                    jogo.verificar_evento_lobby()
                    notificar("success", f"TALENTO DESPERTO! {heroi.nome} despertou [{info['nome']}]: {info['desc']}")
                    st.rerun()


def renderizar_aba_sintese():
    st.subheader("🩸 Altar de Síntese (Sacrifício Permanente)")
    if len(jogo.herois) < 2:
        st.info("Você precisa de pelo menos 2 heróis vivos para realizar uma Síntese.")
        return

    st.caption("Equipamentos e itens da mochila do herói sacrificado retornam automaticamente ao Armazém.")
    mapa = {h.id: h for h in jogo.herois}

    c1, c2 = st.columns(2)
    principal_id = c1.selectbox(
        "Herói PRINCIPAL (recebe os atributos):",
        options=[h.id for h in jogo.herois],
        format_func=lambda x: f"{mapa[x].nome} [{'★' * mapa[x].estrelas}] — {mapa[x].classe}",
        key="sel_sint_principal",
    )
    candidatos_ids = [h.id for h in jogo.herois if h.id != principal_id]
    sacrificado_id = c2.selectbox(
        "Herói SACRIFICADO (será consumido):",
        options=candidatos_ids,
        format_func=lambda x: f"{mapa[x].nome} [{'★' * mapa[x].estrelas}] — {mapa[x].classe}",
        key="sel_sint_sacrificado",
    )

    principal = mapa[principal_id]
    sacrificado = mapa[sacrificado_id]

    prev_hp = int(sacrificado.hp_max * 0.20 * principal.potencial)
    prev_atk = max(1, int(sacrificado.atk * 0.20 * principal.potencial))
    prev_def = max(1, int(sacrificado.defesa * 0.20 * principal.potencial))
    st.info(f"Ganho estimado para **{principal.nome}**: +{prev_hp} HP Máx | +{prev_atk} ATK | +{prev_def} DEF")

    afetados = []
    for h in jogo.herois:
        if h.id != sacrificado.id and not h.possui_talento("inquebravel"):
            nv, rot, _ = classificar_laco(h.obter_pontos_laco(sacrificado))
            if nv >= 2:
                afetados.append(f"{h.nome} ({rot})")
    if afetados:
        st.warning(f"Atenção: sacrificar {sacrificado.nome} causará trauma em: {', '.join(afetados)}.")

    conf = st.checkbox(
        f"Confirmo o sacrifício permanente de {sacrificado.nome}",
        key=f"chk_sint_{principal.id}_{sacrificado.id}",
    )
    if st.button("Confirmar Síntese", disabled=not conf, key="btn_confirmar_sintese"):
        recuperados = 0
        for slot in ("Arma", "Armadura"):
            if sacrificado.equipamentos[slot]:
                jogo.armazem.append(sacrificado.equipamentos[slot])
                sacrificado.equipamentos[slot] = None
                recuperados += 1
        if sacrificado.inventario:
            jogo.armazem.extend(sacrificado.inventario)
            recuperados += len(sacrificado.inventario)
            sacrificado.inventario.clear()

        for h in jogo.herois:
            if h.id != sacrificado.id:
                nv = h.obter_nivel_laco(sacrificado)
                h.lacos.pop(sacrificado.id, None)
                if nv >= 2 and not h.possui_talento("inquebravel"):
                    h.aplicar_trauma(sacrificado.nome, 1, 1)

        jogo.herois.remove(sacrificado)
        bhp, batk, bdef = principal.absorver_sintese(sacrificado)
        jogo.salvar_jogo()
        jogo.verificar_evento_lobby()

        extra = f" ({recuperados} item(ns) devolvido(s) ao Armazém.)" if recuperados else ""
        notificar(
            "success",
            f"Síntese concluída! {principal.nome} absorveu {sacrificado.nome} (+{bhp} HP, +{batk} ATK, +{bdef} DEF).{extra}",
        )
        st.rerun()


# ==========================================
# ROTEAMENTO PRINCIPAL (ARENA OU LOBBY)
# ==========================================

if sessao is not None:
    renderizar_combate(sessao)
else:
    aba_torre, aba_elenco, aba_gacha, aba_treino, aba_forja, aba_inv, aba_asc, aba_sint = st.tabs([
        "🗼 Torre",
        "👥 Elenco",
        "✨ Gacha",
        "🏋️ Treino",
        "⚒️ Forja",
        "🎒 Inventário",
        "🌟 Ascensão",
        "🩸 Síntese",
    ])
    with aba_torre:
        renderizar_aba_torre()
    with aba_elenco:
        renderizar_aba_elenco()
    with aba_gacha:
        renderizar_aba_gacha()
    with aba_treino:
        renderizar_aba_treino()
    with aba_forja:
        renderizar_aba_forja()
    with aba_inv:
        renderizar_aba_inventario()
    with aba_asc:
        renderizar_aba_ascensao()
    with aba_sint:
        renderizar_aba_sintese()