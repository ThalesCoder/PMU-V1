"""Versão de terminal (opcional para deploy web).

O Streamlit Community Cloud executa apenas app.py. Mantenha este arquivo se quiser
testar/jogar offline pelo CMD (`py main.py`) reutilizando exatamente game.py e combat.py.
"""

from combat import MotorCombate
from data import CUSTO_GACHA_UNITARIO, RECEITAS_FORJA, SAVE_FILE
from game import JogoBase, ativar_sinal_foco, obter_chefe_marco, resolver_evento_sala


def mostrar_status(jogo):
    print(f"\n=== PICK ME UP | Andar {jogo.andar} | Ouro: {jogo.ouro} | Gemas: {jogo.gemas} | Heróis: {len(jogo.herois)} ===")
    chefe = obter_chefe_marco(jogo.andar)
    if chefe:
        print(f"👑 Chefe Nomeado no próximo andar: {chefe['nome']} ({chefe['mecanica']})")
    if jogo.sala_evento_ativa:
        print(f"🧭 Sala de Evento pendente: {jogo.sala_evento_ativa['nome']}")


def main():
    jogo = JogoBase(save_file=SAVE_FILE, inicializar_elenco=False)
    ok, msg = jogo.carregar_arquivo()
    if ok:
        print(msg)
    else:
        jogo.novo_jogo(inicializar_elenco=True)
        jogo.salvar_arquivo()
        print("Nova campanha iniciada e salva em", SAVE_FILE)

    motor = MotorCombate(jogo, log_fn=print, delay=0.25)

    while True:
        mostrar_status(jogo)
        print(
            "1) Entrar na Torre  2) Elenco  3) Gacha (100g)  4) Treino (30o)  "
            "5) Forja  6) Sala de Evento  7) Salvar  0) Sair"
        )
        op = input("Escolha: ").strip()

        if op == "0":
            jogo.salvar_arquivo()
            print("Progresso salvo. Até logo!")
            break
        elif op == "1":
            if not jogo.herois:
                print("Sem heróis! Use o Gacha ou reinicie.")
                continue
            esq = motor.selecionar_esquadrao()
            sessao = motor.iniciar_sessao(esq, diretriz="equilibrado")
            while not sessao.encerrada:
                cmd = input("[Enter] Próximo turno | [f] Focar Chefe | [m] Focar Mais Fraco | [r] Recuar: ").strip().lower()
                if cmd == "r":
                    motor.recuar_sessao(sessao)
                elif cmd == "f":
                    _, m = ativar_sinal_foco(sessao, "chefe")
                    print(m)
                    motor.executar_turno(sessao)
                elif cmd == "m":
                    _, m = ativar_sinal_foco(sessao, "mais_fraco")
                    print(m)
                    motor.executar_turno(sessao)
                else:
                    motor.executar_turno(sessao)
            mvp = sessao.mvp.obter_mvp()
            if mvp:
                print(f"🏅 MVP: {mvp['nome']} ({mvp['classe']}) — Score {mvp['score']}")
        elif op == "2":
            for i, h in enumerate(jogo.herois, 1):
                print(f"{i}. {h.nome} ({h.classe} {h.estrelas}★ Nv.{h.nivel}) HP {h.hp_max} | ATK {h.atk} | DEF {h.defesa} | Trauma {h.trauma}")
        elif op == "3":
            ok, msg, novatos = jogo.invocar_gacha(1)
            print(msg, f"({CUSTO_GACHA_UNITARIO} gemas)")
            for n in novatos:
                print(f"   → {n.nome} ({n.classe} {n.estrelas}★)")
        elif op == "4":
            if jogo.ouro < 30 or not jogo.herois:
                print("Ouro insuficiente ou sem heróis.")
                continue
            for i, h in enumerate(jogo.herois, 1):
                print(f"{i}. {h.nome}")
            idx = input("Qual herói treinar? ").strip()
            if idx.isdigit() and 1 <= int(idx) <= len(jogo.herois):
                jogo.ouro -= 30
                res = jogo.herois[int(idx) - 1].treinar("equilibrado")
                jogo.salvar_arquivo()
                print(f"Treino concluído: +{res['hp']} HP, +{res['atk']} ATK, +{res['def']} DEF")
        elif op == "5":
            chaves = list(RECEITAS_FORJA.keys())
            for i, rid in enumerate(chaves, 1):
                r = RECEITAS_FORJA[rid]
                print(f"{i}. {r['nome']} [{r['raridade']}] ({r['ouro']}o) {r['materiais']}")
            idx = input("Qual receita forjar? ").strip()
            if idx.isdigit() and 1 <= int(idx) <= len(chaves):
                _, msg, _ = jogo.forjar_item(chaves[int(idx) - 1])
                print(msg)
        elif op == "6":
            if not jogo.sala_evento_ativa:
                print("Nenhuma sala de evento pendente.")
                continue
            ev = jogo.sala_evento_ativa
            print(f"\n🧭 {ev['nome']}: {ev['desc']}")
            for i, o in enumerate(ev["opcoes"]):
                print(f"{i}) {o['rotulo']}")
            idx = input("Escolha: ").strip()
            if idx.isdigit():
                _, msg = resolver_evento_sala(jogo, ev["id"], int(idx))
                jogo.salvar_arquivo()
                print(msg)
        elif op == "7":
            caminho = jogo.salvar_arquivo()
            print("Salvo em", caminho)


if __name__ == "__main__":
    main()
