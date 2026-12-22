import json
import os
import random

from data import (
    CLASSES,
    CUSTO_GACHA_DEZ,
    CUSTO_GACHA_UNITARIO,
    PERSONALIDADES,
    RECEITAS_FORJA,
    SAVE_FILE,
    ajustar_laco,
    gerar_nome_hibrido,
)
from entities import Equipamento, Heroi, criar_equipamento_da_receita

VERSAO_SAVE_ATUAL = 1
PITY_LIMITE_3_ESTRELAS = 10
FOCO_COOLDOWN_TURNOS = 3
FOCO_BONUS_SCORE = 35.0
CHANCE_SALA_EVENTO = 0.35

# ==========================================================
# 1. SINAL DE FOCO (COMANDO TÁTICO COM COOLDOWN)
# ==========================================================
MODOS_FOCO_VALIDOS = ("chefe", "mais_fraco")


def inicializar_estado_foco(sessao):
    if not hasattr(sessao, "foco_modo"):
        sessao.foco_modo = None
    if not hasattr(sessao, "foco_turnos_restantes"):
        sessao.foco_turnos_restantes = 0
    if not hasattr(sessao, "foco_cooldown"):
        sessao.foco_cooldown = 0


def ativar_sinal_foco(sessao, modo, duracao=2, cooldown=FOCO_COOLDOWN_TURNOS):
    """Ativa foco de alvo por alguns turnos. Retorna (ok, mensagem)."""
    inicializar_estado_foco(sessao)
    if modo not in MODOS_FOCO_VALIDOS:
        return False, "Modo de foco inválido."
    if sessao.foco_cooldown > 0:
        return False, f"Sinal de Foco em recarga ({sessao.foco_cooldown} turno(s))."

    sessao.foco_modo = modo
    sessao.foco_turnos_restantes = max(1, int(duracao))
    sessao.foco_cooldown = max(1, int(cooldown))
    rotulo = "o Chefe" if modo == "chefe" else "o inimigo mais fraco"
    return True, f"Sinal de Foco ativado: priorizando {rotulo} por {sessao.foco_turnos_restantes} turno(s)!"


def avancar_turno_foco(sessao):
    """Atualiza duração e recarga do Sinal de Foco ao fim de cada turno."""
    inicializar_estado_foco(sessao)
    if sessao.foco_turnos_restantes > 0:
        sessao.foco_turnos_restantes -= 1
        if sessao.foco_turnos_restantes == 0:
            sessao.foco_modo = None
    if sessao.foco_cooldown > 0:
        sessao.foco_cooldown -= 1


def obter_alvo_foco(inimigos, modo_foco):
    vivos = [ini for ini in inimigos if getattr(ini, "vivo", True) and ini.hp > 0]
    if not vivos or not modo_foco:
        return None
    if modo_foco == "chefe":
        chefes = [ini for ini in vivos if getattr(ini, "chefe", False)]
        if chefes:
            return max(chefes, key=lambda i: i.hp)
        return max(vivos, key=lambda i: i.hp)
    if modo_foco == "mais_fraco":
        return min(vivos, key=lambda i: i.hp)
    return None


def bonus_score_foco(alvo, inimigos, modo_foco, bonus=FOCO_BONUS_SCORE):
    """Soma bônus de score na UtilityAI para o alvo focado."""
    if not modo_foco or alvo is None:
        return 0.0
    escolhido = obter_alvo_foco(inimigos, modo_foco)
    return float(bonus) if escolhido is alvo else 0.0


# ==========================================================
# 2. SALAS DE EVENTO FORA DE COMBATE
# ==========================================================
EVENTOS_SALA = {
    "mercador": {
        "id": "mercador",
        "nome": "Mercador Errante",
        "desc": "Uma figura encapuzada oferece trocas raras no patamar silencioso da Torre.",
        "opcoes": [
            {"id": "comprar_runa", "rotulo": "Comprar 1 Pedra Rúnica (-60 Ouro)"},
            {"id": "trocar_materiais", "rotulo": "Trocar 2 Sucatas + 1 Couro por 1 Essência Abissal"},
            {"id": "ignorar", "rotulo": "Recusar e seguir subindo"},
        ],
    },
    "santuario": {
        "id": "santuario",
        "nome": "Santuário Amaldiçoado",
        "desc": "Um altar antigo pulsa com energia vermelha e promete força a um custo.",
        "opcoes": [
            {"id": "pacto_sangue", "rotulo": "Pacto de Sangue (+20% ATK no próximo andar, -15% HP inicial)"},
            {"id": "purificar", "rotulo": "Purificar com 1 Essência Abissal (+20 Escudo inicial e +120 Ouro)"},
            {"id": "ignorar", "rotulo": "Respeitar o silêncio e sair"},
        ],
    },
    "bau": {
        "id": "bau",
        "nome": "Baú com Armadilha",
        "desc": "Um baú metálico repousa sozinho. O cheiro de óleo indica fios ocultos na fechadura.",
        "opcoes": [
            {"id": "forcar", "rotulo": "Forçar a tranca (alto risco: muito Ouro ou armadilha)"},
            {"id": "desarmar", "rotulo": "Desarmar com cautela (Arqueiro aumenta a chance de sucesso)"},
            {"id": "ignorar", "rotulo": "Deixar o baú para trás"},
        ],
    },
}


def sortear_sala_evento(andar, chance=CHANCE_SALA_EVENTO, rng=None):
    """Sorteia evento fora de combate (nunca substitui chefe de andar múltiplo de 5)."""
    if andar <= 1 or andar % 5 == 0:
        return None
    r = rng or random
    if r.random() >= chance:
        return None
    return EVENTOS_SALA[r.choice(list(EVENTOS_SALA.keys()))]


def aplicar_buff_proximo_andar(esquadrao, buff):
    if not buff:
        return []
    msgs = []
    atk_mult = float(buff.get("atk_mult", 1.0))
    hp_mult_inicial = float(buff.get("hp_mult_inicial", 1.0))
    escudo_inicial = int(buff.get("escudo_inicial", 0))

    for h in esquadrao:
        if atk_mult != 1.0:
            if hasattr(h, "atk_combate"):
                h.atk_combate = max(1, int(round(h.atk_combate * atk_mult)))
            elif hasattr(h, "atk"):
                h.atk = max(1, int(round(h.atk * atk_mult)))
        if hp_mult_inicial < 1.0:
            h.hp = max(1, int(round(h.hp * hp_mult_inicial)))
        if escudo_inicial > 0:
            h.escudo = getattr(h, "escudo", 0) + escudo_inicial

    if atk_mult > 1.0:
        msgs.append(f"+{int(round((atk_mult - 1) * 100))}% ATK (Santuário)")
    if hp_mult_inicial < 1.0:
        msgs.append(f"-{int(round((1 - hp_mult_inicial) * 100))}% HP inicial (Pacto/Armadilha)")
    if escudo_inicial > 0:
        msgs.append(f"+{escudo_inicial} Escudo inicial (Purificação)")
    return msgs


def resolver_evento_sala(estado, evento_id, opcao_idx, rng=None):
    r = rng or random
    evento = EVENTOS_SALA.get(evento_id)
    if not evento or not (0 <= opcao_idx < len(evento["opcoes"])):
        return False, "Opção de evento inválida."

    opcao_id = evento["opcoes"][opcao_idx]["id"]
    mats = estado.materiais

    if opcao_id == "ignorar":
        estado.sala_evento_ativa = None
        return True, "Você deixou a sala para trás e seguiu em direção ao próximo andar."

    if evento_id == "mercador":
        if opcao_id == "comprar_runa":
            if estado.ouro < 60:
                return False, "Ouro insuficiente (precisa de 60 Ouro)."
            estado.ouro -= 60
            mats["Pedra Rúnica"] = mats.get("Pedra Rúnica", 0) + 1
            estado.sala_evento_ativa = None
            return True, "Negócio fechado! Você comprou 1 Pedra Rúnica."
        if opcao_id == "trocar_materiais":
            if mats.get("Sucata de Ferro", 0) < 2 or mats.get("Couro Sombrio", 0) < 1:
                return False, "Materiais insuficientes (precisa de 2 Sucatas + 1 Couro)."
            mats["Sucata de Ferro"] -= 2
            mats["Couro Sombrio"] -= 1
            mats["Essência Abissal"] = mats.get("Essência Abissal", 0) + 1
            estado.sala_evento_ativa = None
            return True, "Troca concluída! Você recebeu 1 Essência Abissal."

    elif evento_id == "santuario":
        if opcao_id == "pacto_sangue":
            estado.buff_proximo_andar = {"atk_mult": 1.20, "hp_mult_inicial": 0.85}
            estado.sala_evento_ativa = None
            return True, "Pacto aceito! No próximo andar: +20% ATK e -15% HP inicial."
        if opcao_id == "purificar":
            if mats.get("Essência Abissal", 0) < 1:
                return False, "Você precisa de 1 Essência Abissal para purificar o santuário."
            mats["Essência Abissal"] -= 1
            estado.ouro += 120
            estado.buff_proximo_andar = {"escudo_inicial": 20}
            estado.sala_evento_ativa = None
            return True, "Santuário purificado! +120 Ouro e +20 Escudo inicial no próximo andar."

    elif evento_id == "bau":
        if opcao_id == "forcar":
            estado.sala_evento_ativa = None
            if r.random() < 0.55:
                ouro_ganho = r.randint(90, 160)
                estado.ouro += ouro_ganho
                mats["Pedra Rúnica"] = mats.get("Pedra Rúnica", 0) + 1
                return True, f"Sorte! Você abriu o baú: +{ouro_ganho} Ouro e +1 Pedra Rúnica."
            estado.buff_proximo_andar = {"hp_mult_inicial": 0.85}
            return True, "Armadilha acionada! Gás corrosivo (-15% HP inicial no próximo andar)."
        if opcao_id == "desarmar":
            tem_arqueiro = any(getattr(h, "classe", "") == "Arqueiro" for h in estado.herois)
            chance = 0.90 if tem_arqueiro else 0.55
            estado.sala_evento_ativa = None
            if r.random() < chance:
                ouro_ganho = r.randint(50, 95)
                estado.ouro += ouro_ganho
                mats["Sucata de Ferro"] = mats.get("Sucata de Ferro", 0) + 2
                extra = " (bônus de Arqueiro!)" if tem_arqueiro else ""
                return True, f"Armadilha desarmada{extra}: +{ouro_ganho} Ouro e +2 Sucatas."
            estado.buff_proximo_andar = {"hp_mult_inicial": 0.90}
            return True, "A tranca disparou de raspão! -10% HP inicial no próximo andar."

    return False, "Ação não reconhecida."


# ==========================================================
# 3. BÔNUS POR COMPOSIÇÃO DE CLASSES
# ==========================================================
def avaliar_composicao_esquadrao(esquadrao):
    classes = {getattr(h, "classe", "") for h in esquadrao if getattr(h, "vivo", True)}
    sinergias = []
    atk_mult = 1.0
    def_mult = 1.0
    escudo_inicial = 0
    bonus_ouro_mult = 1.0

    if "Guerreiro" in classes and ("Arqueiro" in classes or "Mago" in classes):
        sinergias.append(("Vanguarda & Artilharia", "+8% ATK e +8% DEF"))
        atk_mult *= 1.08
        def_mult *= 1.08

    if "Guerreiro" in classes and "Clérigo" in classes:
        sinergias.append(("Muralha Sagrada", "+12 de Escudo inicial para todos"))
        escudo_inicial += 12

    if "Arqueiro" in classes and "Mago" in classes:
        sinergias.append(("Fogo Cruzado", "+10% ATK adicional"))
        atk_mult *= 1.10

    if len(classes) >= 3:
        sinergias.append(("Trindade Tática", "+10% Ouro e +6% DEF"))
        bonus_ouro_mult *= 1.10
        def_mult *= 1.06

    if len({"Guerreiro", "Arqueiro", "Mago", "Clérigo"}.intersection(classes)) == 4:
        sinergias.append(("Formação Completa", "+10% ATK e +10% Ouro extra"))
        atk_mult *= 1.10
        bonus_ouro_mult *= 1.10

    return {
        "sinergias": sinergias,
        "atk_mult": round(atk_mult, 4),
        "def_mult": round(def_mult, 4),
        "escudo_inicial": escudo_inicial,
        "bonus_ouro_mult": round(bonus_ouro_mult, 4),
    }


def aplicar_composicao_em_combate(esquadrao):
    comp = avaliar_composicao_esquadrao(esquadrao)
    for h in esquadrao:
        if not getattr(h, "vivo", True):
            continue
        if comp["atk_mult"] != 1.0 and hasattr(h, "atk_combate"):
            h.atk_combate = max(1, int(round(h.atk_combate * comp["atk_mult"])))
        if comp["def_mult"] != 1.0 and hasattr(h, "defesa_combate"):
            h.defesa_combate = max(0, int(round(h.defesa_combate * comp["def_mult"])))
        if comp["escudo_inicial"] > 0:
            h.escudo = getattr(h, "escudo", 0) + comp["escudo_inicial"]
    return comp


# ==========================================================
# 4. SISTEMA DE PITY NO GACHA
# ==========================================================
def sortear_estrelas_com_pity(invocacoes_sem_3_estrelas=0, pity_limite=PITY_LIMITE_3_ESTRELAS, rng=None):
    """Mantém 55%/30%/12%/3% (15% de 3★+ por tiro; garante 3★/4★ no 10º)."""
    r = rng or random
    atual = max(0, int(invocacoes_sem_3_estrelas))

    if atual >= pity_limite - 1:
        return (4 if r.random() < 0.20 else 3), 0

    rolagem = r.random()
    if rolagem < 0.55:
        estrelas = 1
    elif rolagem < 0.85:
        estrelas = 2
    elif rolagem < 0.97:
        estrelas = 3
    else:
        estrelas = 4

    return estrelas, (0 if estrelas >= 3 else atual + 1)


# ==========================================================
# 5. RELATÓRIO DE MVP DO ANDAR
# ==========================================================
class RastreadorMVP:
    def __init__(self, esquadrao):
        self.stats = {}
        for h in esquadrao:
            self._entry(h)

    def _entry(self, heroi):
        chave = getattr(heroi, "id", heroi.nome)
        if chave not in self.stats:
            self.stats[chave] = {
                "nome": heroi.nome,
                "classe": getattr(heroi, "classe", "?"),
                "dano": 0,
                "mitigado": 0,
                "cura": 0,
                "abates": 0,
                "vivo": getattr(heroi, "vivo", True),
            }
        self.stats[chave]["vivo"] = getattr(heroi, "vivo", True)
        return self.stats[chave]

    def registrar_dano(self, heroi, valor):
        if valor > 0:
            self._entry(heroi)["dano"] += int(valor)

    def registrar_mitigacao(self, heroi, valor):
        if valor > 0:
            self._entry(heroi)["mitigado"] += int(valor)

    def registrar_cura(self, heroi, valor):
        if valor > 0:
            self._entry(heroi)["cura"] += int(valor)

    def registrar_abate(self, heroi):
        self._entry(heroi)["abates"] += 1

    def atualizar_vivos(self, esquadrao):
        for h in esquadrao:
            self._entry(h)

    @staticmethod
    def pontuacao(item):
        return round(item["dano"] * 1.0 + item["mitigado"] * 0.8 + item["cura"] * 1.1 + item["abates"] * 15, 1)

    def resumo_ordenado(self):
        linhas = []
        for item in self.stats.values():
            copia = dict(item)
            copia["score"] = self.pontuacao(item)
            linhas.append(copia)
        linhas.sort(key=lambda x: x["score"], reverse=True)
        return linhas

    def obter_mvp(self):
        ordenado = self.resumo_ordenado()
        return ordenado[0] if ordenado else None


# ==========================================================
# 6. CHEFES NOMEADOS COM FASES PRÓPRIAS
# ==========================================================
CHEFES_MARCO = {
    5: {
        "nome": "Varkas, o Carcereiro de Ferro",
        "mecanica": "furia",
        "hp_mult": 1.25,
        "atk_mult": 1.15,
        "def_mult": 1.20,
        "limiar_furia": 0.40,
        "bonus_furia_atk": 1.35,
        "aoe_intervalo": None,
        "aoe_mult": 0.0,
    },
    10: {
        "nome": "Lyra, a Tecelã de Cinzas",
        "mecanica": "aoe",
        "hp_mult": 1.30,
        "atk_mult": 1.20,
        "def_mult": 1.10,
        "limiar_furia": None,
        "bonus_furia_atk": 1.0,
        "aoe_intervalo": 3,
        "aoe_mult": 0.55,
    },
    15: {
        "nome": "Malakor, o Soberano da Fenda",
        "mecanica": "furia_aoe",
        "hp_mult": 1.45,
        "atk_mult": 1.25,
        "def_mult": 1.25,
        "limiar_furia": 0.50,
        "bonus_furia_atk": 1.30,
        "aoe_intervalo": 3,
        "aoe_mult": 0.60,
    },
}


def obter_chefe_marco(andar):
    if andar <= 0 or andar % 5 != 0:
        return None
    if andar in CHEFES_MARCO:
        return dict(CHEFES_MARCO[andar])
    chaves = sorted(CHEFES_MARCO.keys())
    base = dict(CHEFES_MARCO[chaves[((andar // 5) - 1) % len(chaves)]])
    ciclo = (andar - 1) // 15
    base["nome"] = f"{base['nome']} (Sombra {ciclo + 1})"
    base["hp_mult"] = round(base["hp_mult"] + 0.10 * ciclo, 2)
    base["atk_mult"] = round(base["atk_mult"] + 0.08 * ciclo, 2)
    return base


def configurar_chefe_marco(inimigo, andar):
    spec = obter_chefe_marco(andar)
    if not spec:
        return None
    inimigo.nome = spec["nome"]
    inimigo.chefe = True
    inimigo.hp_max = int(round(inimigo.hp_max * spec["hp_mult"]))
    inimigo.hp = inimigo.hp_max
    inimigo.atk = int(round(inimigo.atk * spec["atk_mult"]))
    inimigo.defesa = int(round(inimigo.defesa * spec["def_mult"]))
    inimigo.marco_spec = spec
    inimigo.furia_ativada = False
    return spec


def processar_mecanica_chefe(chefe, esquadrao, turno, log_fn=print, mvp_tracker=None):
    res = {"furia_ativou": False, "aoe_disparado": False, "dano_total_aoe": 0}
    spec = getattr(chefe, "marco_spec", None)
    if not spec or not getattr(chefe, "vivo", True) or chefe.hp <= 0:
        return res

    limiar = spec.get("limiar_furia")
    if limiar is not None and not getattr(chefe, "furia_ativada", False):
        if chefe.hp / max(1, chefe.hp_max) <= limiar:
            chefe.furia_ativada = True
            chefe.atk = int(round(chefe.atk * spec["bonus_furia_atk"]))
            pct = int(round((spec["bonus_furia_atk"] - 1.0) * 100))
            log_fn(f"🔥 {chefe.nome} entrou em FÚRIA! ATK +{pct}% (agora {chefe.atk})!")
            res["furia_ativou"] = True

    intervalo = spec.get("aoe_intervalo")
    if intervalo and turno > 0 and turno % intervalo == 0:
        vivos = [h for h in esquadrao if getattr(h, "vivo", True) and h.hp > 0]
        if vivos:
            res["aoe_disparado"] = True
            dano_bruto = max(1, int(round(chefe.atk * spec["aoe_mult"])))
            log_fn(f"🌋 {chefe.nome} liberou um ATAQUE EM ÁREA ({dano_bruto} bruto)!")
            for h in vivos:
                def_ef = getattr(h, "defesa_combate", getattr(h, "defesa", 0))
                dano = max(1, dano_bruto - int(def_ef * 0.4))
                escudo = getattr(h, "escudo", 0)
                if escudo >= dano:
                    h.escudo = escudo - dano
                    absorvido, restante = dano, 0
                else:
                    absorvido = escudo
                    h.escudo = 0
                    restante = dano - absorvido
                    h.hp = max(0, h.hp - restante)
                    if h.hp == 0:
                        h.vivo = False
                if mvp_tracker is not None and absorvido > 0:
                    mvp_tracker.registrar_mitigacao(h, absorvido)
                res["dano_total_aoe"] += restante
                log_fn(f"   → {h.nome}: -{restante} HP ({absorvido} bloqueado)")
    return res


# ==========================================================
# 7. BASE UNIFICADA DE LOBBY & SAVE VERSIONADO
# ==========================================================
def migrar_save(dados):
    migrado = dict(dados) if isinstance(dados, dict) else {}
    versao = int(migrado.get("versao_save", 0))
    if versao < 1:
        migrado.setdefault("andar", 1)
        migrado.setdefault("ouro", 100)
        migrado.setdefault("gemas", 300)
        migrado.setdefault("herois", [])
        migrado.setdefault("memorial", [])
        migrado.setdefault("armazem", [])
        migrado.setdefault(
            "materiais",
            {
                "Sucata de Ferro": 0,
                "Couro Sombrio": 0,
                "Pedra Rúnica": 0,
                "Essência Abissal": 0,
            },
        )
        migrado.setdefault("nomes_usados", [])
        migrado.setdefault("ultimo_modificador", None)
        migrado.setdefault("invocacoes_sem_3_estrelas", 0)
        migrado.setdefault("buff_proximo_andar", None)
        migrado.setdefault("sala_evento_ativa", None)
        migrado["versao_save"] = VERSAO_SAVE_ATUAL
    return migrado


def calcular_desmonte(item):
    mapa = {
        "Comum": (15, {"Sucata de Ferro": 1}),
        "Raro": (35, {"Sucata de Ferro": 2, "Couro Sombrio": 1}),
        "Épico": (75, {"Sucata de Ferro": 2, "Pedra Rúnica": 1}),
        "Lendário": (150, {"Pedra Rúnica": 2, "Essência Abissal": 1}),
    }
    ouro, mats = mapa.get(getattr(item, "raridade", "Comum"), mapa["Comum"])
    return ouro, dict(mats)


class JogoBase:
    """Base unificada de Lobby, economia e persistência compartilhada entre app.py e main.py."""

    def __init__(self, save_file=SAVE_FILE, inicializar_elenco=True):
        self.save_file = save_file
        self.novo_jogo(inicializar_elenco=inicializar_elenco)

    def novo_jogo(self, inicializar_elenco=True):
        self.andar = 1
        self.ouro = 100
        self.gemas = 300
        self.herois = []
        self.memorial = []
        self.armazem = []
        self.materiais = {
            "Sucata de Ferro": 0,
            "Couro Sombrio": 0,
            "Pedra Rúnica": 0,
            "Essência Abissal": 0,
        }
        self.nomes_usados = set()
        self.ultimo_modificador = None
        self.invocacoes_sem_3_estrelas = 0
        self.buff_proximo_andar = None
        self.sala_evento_ativa = None
        if inicializar_elenco:
            self.preparar_jogo_inicial()

    def preparar_jogo_inicial(self):
        if self.herois:
            return
        # Esquadrão inicial equilibrado (1 de cada classe) com nomes variados
        for cls_nome in ("Guerreiro", "Arqueiro", "Mago", "Clérigo"):
            est = 2 if cls_nome == "Guerreiro" else 1
            self.gerar_heroi(estrelas=est, classe=cls_nome, adicionar=True)
        # Item inicial no armazém para testar equipamento imediatamente
        self.armazem.append(criar_equipamento_da_receita("espada_ferro"))

    def gerar_heroi(self, estrelas=None, classe=None, usar_pity=False, adicionar=True, rng=None):
        r = rng or random
        if estrelas is None:
            if usar_pity:
                estrelas, self.invocacoes_sem_3_estrelas = sortear_estrelas_com_pity(
                    self.invocacoes_sem_3_estrelas, rng=r
                )
            else:
                estrelas, _ = sortear_estrelas_com_pity(0, rng=r)

        if classe is None:
            classe = r.choice(list(CLASSES.keys()))
        personalidade = r.choice(list(PERSONALIDADES.keys()))
        potencial = round(r.uniform(0.85, 1.35), 2)
        nome = gerar_nome_hibrido(self.nomes_usados, estrelas=estrelas, rng=r)
        self.nomes_usados.add(nome)

        heroi = Heroi(
            nome=nome,
            classe=classe,
            personalidade=personalidade,
            estrelas=estrelas,
            potencial=potencial,
        )
        if adicionar:
            self.herois.append(heroi)
        return heroi

    def invocar_gacha(self, qtd=1, rng=None):
        if qtd == 1:
            custo = CUSTO_GACHA_UNITARIO
        elif qtd == 10:
            custo = CUSTO_GACHA_DEZ
        else:
            custo = CUSTO_GACHA_UNITARIO * qtd

        if self.gemas < custo:
            return False, f"Gemas insuficientes (precisa de {custo}, você tem {self.gemas}).", []

        self.gemas -= custo
        invocados = [self.gerar_heroi(usar_pity=True, adicionar=True, rng=rng) for _ in range(qtd)]
        self.salvar_jogo()
        return True, f"{len(invocados)} herói(s) invocado(s)!", invocados

    def forjar_item(self, receita_id, rng=None):
        spec = RECEITAS_FORJA.get(receita_id)
        if not spec:
            return False, "Receita inválida.", None
        if self.ouro < spec["ouro"]:
            return False, f"Ouro insuficiente (precisa de {spec['ouro']}).", None
        for mat, qtd in spec["materiais"].items():
            if self.materiais.get(mat, 0) < qtd:
                return False, f"Falta {mat} ({self.materiais.get(mat, 0)}/{qtd}).", None

        self.ouro -= spec["ouro"]
        for mat, qtd in spec["materiais"].items():
            self.materiais[mat] -= qtd
        item = criar_equipamento_da_receita(receita_id, rng=rng)
        self.armazem.append(item)
        self.salvar_jogo()
        return True, f"Forjado: {item.nome} [{item.raridade}] ({item.resumo_bonus()})!", item

    def desmontar_item(self, item_id):
        alvo = next((i for i in self.armazem if i.id == item_id), None)
        if alvo is None:
            return False, "Item não encontrado no armazém."
        ouro_ganho, mats_ganhos = calcular_desmonte(alvo)
        self.armazem.remove(alvo)
        self.ouro += ouro_ganho
        for m, q in mats_ganhos.items():
            self.materiais[m] = self.materiais.get(m, 0) + q
        self.salvar_jogo()
        resumo_mats = ", ".join(f"+{q} {m}" for m, q in mats_ganhos.items())
        return True, f"Desmontado {alvo.nome}: +{ouro_ganho} Ouro, {resumo_mats}."

    def verificar_evento_lobby(self, rng=None):
        """Gera um evento rápido de convivência/treino no Lobby após ações."""
        r = rng or random
        if not self.herois or r.random() > 0.55:
            return None

        herois = self.herois
        tipo = r.choice([
            "apoio_trauma", "memorial", "sparring", "mentoria",
            "atrito", "descoberta", "sucata", "treino_solo",
        ])

        if tipo == "apoio_trauma" and len(herois) >= 2:
            traumatizados = [h for h in herois if h.trauma > 10]
            if traumatizados:
                alvo = max(traumatizados, key=lambda h: h.trauma)
                apoio = r.choice([h for h in herois if h.id != alvo.id])
                alvo.trauma = max(0, alvo.trauma - 12)
                ajustar_laco(alvo, apoio, 6)
                return f"💬 {apoio.nome} conversou com {alvo.nome} no pátio (-12 trauma, laço +6)."

        if tipo == "memorial" and self.memorial:
            caido = r.choice(self.memorial)
            h = r.choice(herois)
            h.trauma = max(0, h.trauma - 6)
            h.ganhar_xp(15)
            return f"🕯️ {h.nome} deixou uma lâmina no memorial de {caido['nome']} (+15 XP, -6 trauma)."

        if tipo == "sparring" and len(herois) >= 2:
            a, b = r.sample(herois, 2)
            a.ganhar_xp(18)
            b.ganhar_xp(18)
            ajustar_laco(a, b, 5)
            return f"⚔️ Sparring entre {a.nome} e {b.nome}: ambos ganharam +18 XP e laço +5!"

        if tipo == "mentoria" and len(herois) >= 2:
            ordenados = sorted(herois, key=lambda h: (h.estrelas, h.nivel), reverse=True)
            mentor, aprendiz = ordenados[0], ordenados[-1]
            if mentor.id != aprendiz.id:
                aprendiz.ganhar_xp(28)
                ajustar_laco(mentor, aprendiz, 7)
                return f"📖 {mentor.nome} orientou {aprendiz.nome} (+28 XP, laço +7)."

        if tipo == "atrito" and len(herois) >= 2:
            a, b = r.sample(herois, 2)
            ajustar_laco(a, b, -6)
            return f"⚡ Discussão tensa entre {a.nome} e {b.nome} no refeitório (laço -6)."

        if tipo == "descoberta":
            ouro_achado = r.randint(15, 40)
            self.ouro += ouro_achado
            h = r.choice(herois)
            return f"💰 {h.nome} encontrou uma bolsa esquecida nos corredores (+{ouro_achado} Ouro)."

        if tipo == "sucata":
            mat = r.choice(["Sucata de Ferro", "Couro Sombrio"])
            self.materiais[mat] = self.materiais.get(mat, 0) + 1
            return f"🧰 Patrulha interna recolheu +1 {mat} perto do portão."

        h = r.choice(herois)
        h.atk_base += 1
        return f"🏋️ {h.nome} treinou sozinho até tarde (+1 ATK base)!"

    def exportar_estado_dict(self):
        return {
            "versao_save": VERSAO_SAVE_ATUAL,
            "andar": self.andar,
            "ouro": self.ouro,
            "gemas": self.gemas,
            "herois": [h.to_dict() if hasattr(h, "to_dict") else dict(h) for h in self.herois],
            "memorial": list(self.memorial),
            "armazem": [i.to_dict() if hasattr(i, "to_dict") else dict(i) for i in self.armazem],
            "materiais": dict(self.materiais),
            "nomes_usados": sorted(self.nomes_usados),
            "ultimo_modificador": self.ultimo_modificador,
            "invocacoes_sem_3_estrelas": self.invocacoes_sem_3_estrelas,
            "buff_proximo_andar": self.buff_proximo_andar,
            "sala_evento_ativa": self.sala_evento_ativa,
        }

    def gerar_json_save(self):
        return json.dumps(self.exportar_estado_dict(), ensure_ascii=False, indent=2)

    def carregar_estado_dict(self, dados_brutos, heroi_from_dict=None, equip_from_dict=None):
        dados = migrar_save(dados_brutos)
        self.andar = int(dados["andar"])
        self.ouro = int(dados["ouro"])
        self.gemas = int(dados["gemas"])
        self.memorial = list(dados["memorial"])
        self.materiais = dict(dados["materiais"])
        self.nomes_usados = set(dados["nomes_usados"])
        self.ultimo_modificador = dados["ultimo_modificador"]
        self.invocacoes_sem_3_estrelas = int(dados["invocacoes_sem_3_estrelas"])
        self.buff_proximo_andar = dados["buff_proximo_andar"]
        self.sala_evento_ativa = dados["sala_evento_ativa"]

        h_fn = heroi_from_dict if heroi_from_dict is not None else Heroi.from_dict
        e_fn = equip_from_dict if equip_from_dict is not None else Equipamento.from_dict
        self.herois = [h_fn(d) if isinstance(d, dict) else d for d in dados["herois"]]
        self.armazem = [e_fn(d) if isinstance(d, dict) else d for d in dados["armazem"]]
        return dados

    def importar_save_json(self, conteudo_texto, heroi_from_dict=None, equip_from_dict=None):
        try:
            bruto = json.loads(conteudo_texto)
            if not isinstance(bruto, dict):
                return False, "Formato de save inválido."
            dados = self.carregar_estado_dict(bruto, heroi_from_dict, equip_from_dict)
            return True, f"Save v{dados['versao_save']} carregado (Andar {self.andar})."
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            return False, f"Erro ao ler JSON: {e}"

    def salvar_jogo(self):
        return self.salvar_arquivo()

    def salvar_arquivo(self, caminho=None):
        alvo = caminho or self.save_file
        with open(alvo, "w", encoding="utf-8") as f:
            f.write(self.gerar_json_save())
        return alvo

    def carregar_arquivo(self, caminho=None, heroi_from_dict=None, equip_from_dict=None):
        alvo = caminho or self.save_file
        if not os.path.exists(alvo):
            return False, "Arquivo de save não encontrado."
        with open(alvo, "r", encoding="utf-8") as f:
            return self.importar_save_json(f.read(), heroi_from_dict, equip_from_dict)
