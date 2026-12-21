"""
PÕE NA FILA DO TELEGRAM O QUE ESTÁ NA ABA APROVADOS

Uso: python3 telegram_sync.py PASTA_COM_AS_OFERTAS
(a pasta tem um JSON por oferta, exportado do banco do painel)

Entra na fila o que está aprovado (status "enviado"), ainda vale (promoção não
acabou, tem link e preço, aprovado/atualizado nos últimos 10 dias) e ainda não
foi pro Telegram (telegram_enviados.json guarda o que já entrou na fila).
A foto o robô busca na hora de postar (telegram_fila.py).
"""
import html
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

PASTA = Path(__file__).parent
FILA = PASTA / "fila_telegram"
ENVIADOS = PASTA / "telegram_enviados.json"
VITRINE = "https://lellabeauty.github.io"


def quando(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def sem_black(t: str) -> str:
    """Fora de novembro, tira as linhas de Black Friday de textos antigos."""
    if datetime.now(timezone.utc).astimezone(timezone(timedelta(hours=-3))).month == 11:
        return t
    t = "\n".join(l for l in str(t).split("\n") if l.startswith("🛍") or not re.search(r"black\s*friday|\b(de|da|na)\s+black\b", l, re.I))
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def legenda(o: dict) -> str:
    """Texto do post (o mesmo do WhatsApp) em HTML do Telegram: *negrito* e ~riscado~."""
    t = (o.get("texto") or "").strip()
    if not t:
        t = f"🛍️ *{o.get('nome', '')}*\n💸 Por *R$ {float(o['preco']):.2f}*".replace(".", ",") + f"\n\n🛒 {o['link']}"
    t = sem_black(re.sub(r"(?m)^⭐.*\n?", "", t))            # sem a nota e sem Black fora de novembro
    t = t.replace("https://tinyurl.com/lellabeauty", VITRINE)   # link antigo do site
    if VITRINE not in t and "Todas as ofertas do dia" not in t:
        t += f"\n🛍️ Todas as ofertas do dia: {VITRINE}"
    t = html.escape(re.sub(r"\n{3,}", "\n\n", t))
    t = re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", t)
    t = re.sub(r"~([^~\n]+)~", r"<s>\1</s>", t)
    return t if len(t) <= 1000 else t[:990] + "…"


def marca_do_texto(t) -> str:
    m = re.search(r"Loja oficial\s+([^*\n]+)", str(t or ""))
    return m.group(1).strip() if m else ""


PLANO = FILA / "_plano_whatsapp.json"


def guardar_plano(ofertas: list) -> bool:
    """O que ela escolheu no painel (categoria/marca por horário) vira um arquivo que o robô do WhatsApp lê."""
    for o in ofertas:
        if o.get("tipo_doc") == "plano" and isinstance(o.get("plano"), dict):
            novo = json.dumps(o["plano"], ensure_ascii=False, sort_keys=True)
            FILA.mkdir(exist_ok=True)
            if not PLANO.exists() or PLANO.read_text() != novo:
                PLANO.write_text(novo)
                return True
    return False


CUPONS = FILA / "_cupons.json"


def guardar_cupons(ofertas: list) -> bool:
    """Cupons que ela conferiu no painel (código, loja, link de resgatar): o robô do WhatsApp põe no post."""
    for o in ofertas:
        if o.get("tipo_doc") == "cupons" and isinstance(o.get("cupons"), list):
            novo = json.dumps(o["cupons"], ensure_ascii=False, sort_keys=True)
            FILA.mkdir(exist_ok=True)
            if not CUPONS.exists() or CUPONS.read_text() != novo:
                CUPONS.write_text(novo)
                return True
    return False


ATUAL = FILA / "_atual.json"


def guardar_atual(ofertas: list) -> bool:
    """Texto e preço de AGORA de cada aprovado: a fila usa isso na hora de postar (nunca vai preço guardado antigo)."""
    atual = {}
    for o in ofertas:
        if not isinstance(o, dict) or o.get("tipo_doc") or not o.get("id"):
            continue
        if o.get("status") != "enviado" or o.get("exemplo") or o.get("promo_acabou") or not o.get("link") or not o.get("preco"):
            continue
        atual[o["id"]] = {"legenda": str(o.get("legenda") or legenda(o))[:1024], "conferido": o.get("preco_conferido_em"),
                          "loja": o.get("loja"), "foto_id": o.get("foto_id"), "marca": o.get("marca"),
                          "story": o.get("story"), "robo": o.get("robo_quando") or None, "robo_em": o.get("robo_em") or None, "robo_pos": o.get("robo_pos"), "robo_auto": bool(o.get("robo_auto")),
                          "postado": o.get("postado") or None}
    if not atual:
        return False
    FILA.mkdir(exist_ok=True)
    novo = json.dumps({"em": datetime.now(timezone.utc).isoformat(), "itens": atual}, ensure_ascii=False, sort_keys=True)
    velho = ATUAL.read_text() if ATUAL.exists() else ""
    if velho and json.loads(velho).get("itens") == atual:
        return False
    ATUAL.write_text(novo)
    return True


def enfileirar(ofertas: list, prefixo: str = "") -> int:
    """Põe na fila o que está aprovado, ainda vale e ainda não foi. Devolve quantas entraram."""
    enviados = json.loads(ENVIADOS.read_text()) if ENVIADOS.exists() else {}
    agora = datetime.now(timezone.utc)
    lista, vistos = [], set()
    na_fila = set()
    for arq in FILA.glob("*.json") if FILA.exists() else []:
        if arq.name.startswith("_"):
            continue
        try:
            na_fila |= {it.get("id") for it in json.loads(arq.read_text()).get("itens", [])}
        except Exception:
            pass
    from telegram_fila import historico, nome_chave
    limite_post = (agora - timedelta(days=7)).isoformat()
    postados = {k for k, v in historico(PASTA / ".telegram_historico.json").get("nomes", {}).items() if v >= limite_post}

    def ja_postado(o):
        return nome_chave({"legenda": str(o.get("legenda") or legenda(o))}) in postados
    for o in ofertas:
        if not isinstance(o, dict) or not o.get("id") or o["id"] in vistos:
            continue
        if o.get("status") != "enviado" or o.get("exemplo") or o.get("promo_acabou") or not o.get("link") or not o.get("preco"):
            continue
        if o["id"] in na_fila or ja_postado(o):
            continue   # já está esperando na fila, ou já saiu com este mesmo preço nos últimos 7 dias
        conf = quando(o.get("preco_conferido_em"))
        if o.get("loja") == "mercadolivre" and (not conf or agora - conf > timedelta(hours=24)):
            continue   # o Mercado Livre não deixa o robô conferir o preço: só vai se foi conferido há pouco
        d = quando(o.get("atualizado_em") or o.get("criado_em"))
        if not d or agora - d > timedelta(days=10):
            continue
        vistos.add(o["id"])
        lista.append((d, o))
    lista.sort(key=lambda x: x[0], reverse=True)          # aprovados mais recentes primeiro
    FILA.mkdir(exist_ok=True)
    base = int(time.time() * 1000)
    for i in range(0, len(lista), 10):
        pacote = [o for _, o in lista[i:i + 10]]
        itens = [{"id": o["id"], "loja": o.get("loja"), "legenda": str(o.get("legenda") or legenda(o))[:1024],
                  "foto_id": o.get("foto_id"), "story": o.get("story"), "conferido": o.get("preco_conferido_em"),
                  "marca": o.get("marca") or marca_do_texto(o.get("texto"))} for o in pacote]
        (FILA / f"{prefixo}{base + i}-aprovados.json").write_text(json.dumps({"itens": itens}, ensure_ascii=False))
        for o in pacote:
            enviados[o["id"]] = agora.isoformat()
    limite = (agora - timedelta(days=60)).isoformat()
    enviados = {k: v for k, v in enviados.items() if v >= limite}
    ENVIADOS.write_text(json.dumps(enviados, indent=0))
    return len(lista)


def entradas() -> int:
    """Arquivos que o Atalho do iPhone manda (fila_telegram/entrada-*.json): vira fila na frente das antigas."""
    total = 0
    for arq in sorted(FILA.glob("entrada-*.json")) if FILA.exists() else []:
        try:
            dados = json.loads(arq.read_text())
            ofertas = dados.get("ofertas", []) if isinstance(dados, dict) else dados
            total += enfileirar([o for o in ofertas if isinstance(o, dict)], prefixo="0-")
        except Exception as e:
            print(f"  (entrada inválida {arq.name}: {str(e)[:60]})")
        arq.unlink()
    return total


def ml_conferidos(ofertas: list) -> None:
    """Mercado Livre: se a conferência das lojas oficiais (precos_ml.json) achou o mesmo preço, conta como conferido."""
    try:
        precos = json.loads((PASTA / "precos_ml.json").read_text())["precos"]
    except Exception:
        return
    n = 0
    for o in ofertas:
        pr = precos.get(o.get("id"))
        if isinstance(pr, dict) and pr.get("preco") and o.get("preco") and abs(pr["preco"] - o["preco"]) < 0.01 and str(pr.get("conferido_em") or "") > str(o.get("preco_conferido_em") or ""):
            o["preco_conferido_em"] = pr.get("conferido_em"); n += 1
    print(f"Mercado Livre com preço confirmado nas lojas oficiais: {n}")


def main():
    pasta = Path(sys.argv[1])
    ofertas = []
    if pasta.is_file():     # o painel manda um arquivo só (entrada/painel-*.json) com os Aprovados
        dados = json.loads(pasta.read_text())
        ofertas = [o for o in (dados.get("ofertas", []) if isinstance(dados, dict) else dados) if isinstance(o, dict) and o.get("id")]
        print(f"Recebidos do painel: {len(ofertas)}")
    for arq in pasta.glob("*.json") if pasta.is_dir() else []:
        doc = json.loads(arq.read_text())
        o = doc.get("data", doc)
        o["id"] = o.get("id") or arq.stem
        ofertas.append(o)
    ml_conferidos(ofertas)
    if guardar_atual(ofertas):
        print("Preços e textos atuais dos aprovados atualizados.")
    if guardar_plano(ofertas):
        print("Plano do WhatsApp atualizado.")
    if guardar_cupons(ofertas):
        print("Cupons do painel atualizados.")
    print(f"Entraram na fila: {enfileirar([o for o in ofertas if not o.get('tipo_doc')])}")
    try:   # a fila do WhatsApp sai da mesma fila (antes só o botão do painel copiava)
        import telegram_fila; telegram_fila.espelhar_whatsapp()
    except Exception as e:
        print(f"  (não copiou pra fila do WhatsApp: {str(e)[:80]})")


if __name__ == "__main__":
    main()
