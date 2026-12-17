"""Fila do Grupo VIP no WhatsApp: os mesmos aprovados do Telegram, em menor quantidade.

  python whatsapp_fila.py preparar 2   -> escolhe (misturando tipos) e baixa as fotos em lote/
  python whatsapp_fila.py confirmar    -> tira da fila o que o robô postou (lote/ok.json)
"""
import html
import json
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telegram_fila import escolhidos_agora, frente, preco_shopee_agora, aplicar_atual, nome_chave, escolher, foto_do_produto, historico, lembrar, sem_repeticao, tipo, variar_frase
from telegram_sync import sem_black

RAIZ = Path(__file__).parent
PASTA = RAIZ / "fila_whatsapp"
LOTE = RAIZ / "lote"
TIPOS = RAIZ / ".whatsapp_tipos.json"
HIST = RAIZ / ".whatsapp_historico.json"
HORAS = (7, 12, 17, 20)        # horários dos posts (Brasília)
QUANTOS = {7: 10}               # quantos produtos por post (o que não está aqui = 20)
PAINEL = RAIZ / ".whatsapp_painel.json"     # {id: quando} do que o robô postou, pra rodada marcar no painel


def com_pix(texto: str, pid: str) -> str:
    """Shopee: avisa que no Pix pode sair mais barato (a Shopee dá desconto extra no Pix na hora de pagar)."""
    if not str(pid).startswith("shopee-") or "pix" in texto.lower():
        return texto
    linhas = texto.split("\n")
    for i, l in enumerate(linhas):
        if "R$" in l and "Por" in l:
            linhas.insert(i + 1, "💠 No Pix pode sair ainda mais barato")
            return "\n".join(linhas)
    return texto


CUPONS = RAIZ / "fila_telegram" / "_cupons.json"   # cupons confirmados na aba Cupons do painel


def _sem_acento(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "")) if unicodedata.category(c) != "Mn").upper()


def com_cupons_painel(texto: str, item: dict) -> str:
    """Igual aos grandes grupos: "🎟️ Cupom: *CODIGO*" (cupom da loja toda ou da marca do produto)
    e "🏷️ *RESGATE OS CUPONS:* link" quando ela cadastrou o link de resgatar cupons da loja."""
    try:
        lista = json.loads(CUPONS.read_text()) if CUPONS.exists() else []
    except Exception:
        return texto
    hoje = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    loja = item.get("loja") or str(item.get("id", "")).split("-")[0]
    ativos = [c for c in lista if c.get("loja") == loja and c.get("codigo") and (not c.get("validade") or str(c["validade"])[:10] >= hoje)]
    if not ativos:
        return texto
    m = re.search(r"Por \*?R\$ ?([\d.]+,\d{2})", texto)
    preco = float(m.group(1).replace(".", "").replace(",", ".")) if m else None
    nome = _sem_acento(re.sub(r"[*_~]", "", next((l for l in texto.split("\n") if l.startswith("🛍")), "") + " " + next((l for l in texto.split("\n") if l.startswith("✅")), "")) + " " + str(item.get("marca") or ""))
    antes, depois = [], []
    if not any(("Cupom: *" in l and "página" not in l) or "Use o cupom" in l for l in texto.split("\n")):
        def vale(c):
            cod = str(c["codigo"]).upper()
            if cod in ("AUTO", "RESGATAR") or (c.get("minimo") and preco and preco < float(c["minimo"])):
                return False
            if c.get("todos"):
                return True
            # cupom de marca: o nome da marca está no código (ex.: 20AVENE, MELIMAYBELLINE)
            letras = re.sub(r"[^A-Z]", "", _sem_acento(cod))
            return any(len(p) >= 4 and p in letras for p in re.findall(r"[A-Z]{4,}", nome))
        cabe = sorted([c for c in ativos if vale(c)], key=lambda c: -(float(re.sub(r"\D+", "", str(c.get("desconto") or "")) or 0)))
        if cabe:
            # igual aos grandes grupos: "🎟️ Cupom: *VERAO20*" (ou "*NATAL* ou *DEZEMBRO*" quando valem dois)
            cods = list(dict.fromkeys(str(c["codigo"]).upper() for c in cabe))[:2]
            antes.append("🎟️ Cupom: " + " ou ".join(f"*{x}*" for x in cods))
    resg = next((c for c in ativos if str(c["codigo"]).upper() == "RESGATAR" and str(c.get("link", "")).startswith("https://")), None)
    if resg and resg["link"] not in texto:
        depois.append(f"🏷️ *RESGATE OS CUPONS:* {resg['link']}")
    if not antes and not depois:
        return texto
    linhas = texto.split("\n")
    if antes:
        # logo abaixo do preço (e das linhas coladas nele: menor preço, brinde, promo, cupom da página)
        p = next((k for k, l in enumerate(linhas) if "Por" in l and "R$" in l), None)
        if p is None:
            p = next((k for k, l in enumerate(linhas) if l.startswith("🛒")), len(linhas)) - 1
        while p + 1 < len(linhas) and linhas[p + 1].strip() and not linhas[p + 1].startswith("🛒"):
            p += 1
        linhas[p + 1:p + 1] = antes
    if depois:
        i = next((k for k, l in enumerate(linhas) if l.startswith("🛒")), None)
        if i is None:
            linhas += [""] + depois
        else:
            linhas[i + 1:i + 1] = depois
    return "\n".join(linhas)


def para_whatsapp(legenda: str) -> str:
    """Legenda do Telegram (HTML) -> texto do WhatsApp (*negrito* e ~riscado~)."""
    t = str(legenda or "").replace("https://tinyurl.com/lellabeauty", "https://lellabeauty.github.io")
    t = re.sub(r"</?b>", "*", t)
    t = re.sub(r"</?s>", "~", t)
    t = re.sub(r"<[^>]+>", "", t)
    return sem_black(html.unescape(t))


def velho(it) -> bool:
    from datetime import datetime, timedelta, timezone
    if it.get("loja") != "mercadolivre":
        return False
    try:
        c = datetime.fromisoformat(str(it.get("conferido")).replace("Z", "+00:00"))
        c = c if c.tzinfo else c.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - c > timedelta(hours=24)
    except Exception:
        return True


def ler():
    conteudo, todos = {}, []
    for arq in sorted(PASTA.glob("*.json")) if PASTA.exists() else []:
        try:
            itens = json.loads(arq.read_text()).get("itens", [])
        except Exception:
            arq.unlink(); continue
        conteudo[arq] = itens
        todos += [(arq, it) for it in itens]
    return conteudo, todos


def gravar(conteudo, sair_ids):
    for arq, itens in conteudo.items():
        resto = [it for it in itens if it.get("id") not in sair_ids]
        if not resto:
            arq.unlink()
        elif len(resto) != len(itens):
            arq.write_text(json.dumps({"itens": resto}, ensure_ascii=False))


PLANO = RAIZ / "fila_telegram" / "_plano_whatsapp.json"


def sem_acento(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").lower()) if unicodedata.category(c) != "Mn")


def filtro_agora():
    """O que ela escolheu no painel pra este horário (ou o padrão). None = aleatório."""
    from datetime import datetime, timedelta, timezone
    try:
        plano = json.loads(PLANO.read_text())
    except Exception:
        return None, True
    h = datetime.now(timezone(timedelta(hours=-3))).hour
    horarios = plano.get("horarios") or {}
    slot = max([int(k) for k in horarios if k.isdigit() and int(k) <= h + 1] or [-1])   # horário mais próximo (o GitHub atrasa)
    f = horarios.get(str(slot)) if slot >= 0 else None
    if not f or f.get("tipo") in (None, "igual"):
        f = plano.get("padrao")
    if not f or f.get("tipo") in (None, "aleatorio", "igual"):
        return None, True
    return f, plano.get("completar", True)


def combina(item: dict, f: dict) -> bool:
    v = sem_acento(f.get("valor"))
    texto = sem_acento(re.sub(r"<[^>]+>", " ", str(item.get("legenda") or "")))
    if f["tipo"] == "categoria":
        return tipo(item) == f.get("valor")
    if f["tipo"] == "loja":
        return item.get("loja") == f.get("valor")
    if f["tipo"] == "marca":
        return sem_acento(item.get("marca")) == v or v in texto
    if f["tipo"] == "palavra":
        return v in texto
    if f["tipo"] == "kit":
        return eh_kit(item)
    return True


def eh_kit(item: dict) -> bool:
    """Kit/combo/estojo pelo nome do produto (não pela frase da legenda)."""
    m = re.search(r"🛍️?\s*(?:<b>|\*)?([^\n<*]+)", str(item.get("legenda") or ""))
    nome = sem_acento(m.group(1) if m else item.get("nome") or "")
    return bool(re.search(r"\bkit\b|\bcombo\b|\bestojo\b|\bconjunto\b|\bcaixa presente\b|\bpresente\b", nome))


def reciclar(hist: dict, ja: set) -> list:
    """Aprovados que já foram postados no WhatsApp há mais de 5 dias (mesmo preço: 7 dias) e continuam aprovados."""
    try:
        dados = json.loads((RAIZ / "fila_telegram" / "_atual.json").read_text())
    except Exception:
        return []
    pares = [(None, {"id": k, **a, "loja": a.get("loja") or k.split("-")[0]})
             for k, a in (dados.get("itens") or {}).items() if k not in ja]
    pares, _ = aplicar_atual(pares)
    pares = [p for p in pares if not velho(p[1])]
    pares = sem_repeticao(pares, hist, "whatsapp")
    print(f"Fila curta: {len(pares)} aprovados antigos podem voltar (mais de 5 dias sem postar no WhatsApp)")
    return pares


def fixados(hist, ja):
    """📌 os que ela marcou no painel (próximo post ou um horário) entram mesmo se não estiverem na fila."""
    try:
        dados = json.loads((RAIZ / "fila_telegram" / "_atual.json").read_text())
    except Exception:
        return []
    pares = [(None, {"id": k, **a, "loja": a.get("loja") or k.split("-")[0]})
             for k, a in (dados.get("itens") or {}).items() if a.get("robo") and k not in ja]
    if not pares:
        return []
    pares, _ = aplicar_atual(pares)
    pares = [p for p in pares if not velho(p[1])]
    pares = sem_repeticao(pares, hist, "whatsapp")
    print(f"📌 Marcados no painel fora da fila que podem sair: {len(pares)}")
    return pares


def so_categorias():
    """Categorias marcadas no painel (aba Próximos posts); senão whatsapp/config.json "so_categorias":
    {"ate": "AAAA-MM-DD", "lista": [...]} -> só essas categorias até esse dia (Brasília). [] = todas."""
    try:
        plano = json.loads(PLANO.read_text())
        h = datetime.now(timezone(timedelta(hours=-3))).hour
        por_h = plano.get("categorias_horario") or {}
        slot = max([x for x in HORAS if x <= h + 1] or [20])   # post deste horário (o GitHub atrasa)
        cats = por_h.get(str(slot)) if str(slot) in por_h else plano.get("categorias")
        if isinstance(cats, list):
            return [c for c in cats if isinstance(c, str)]
    except Exception:
        pass
    try:
        c = json.loads((RAIZ / "whatsapp" / "config.json").read_text()).get("so_categorias") or {}
    except Exception:
        return []
    hoje = datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
    return list(c.get("lista") or []) if c.get("ate") and hoje <= c["ate"] else []


def slot_agora() -> int:
    """Qual post é este: 7, 12, 17 ou 20 (o GitHub às vezes atrasa ou adianta um pouco)."""
    h = datetime.now(timezone(timedelta(hours=-3))).hour
    return max([x for x in HORAS if x <= h + 1] or [20])


def do_painel(hist) -> tuple[list, set]:
    """A lista que ela montou na aba Próximos posts para ESTE post, na ordem do painel.
    'proximo' = vai no próximo post; '12'/'17'/'20' = vai nesse horário (marcado depois do horário de hoje = é pra amanhã).
    Escolha do painel não passa pelos filtros de categoria/marca/parecido (o painel já cuidou disso):
    só fica de fora o que já saiu no WhatsApp nos últimos 5 dias, preço velho ou sem promoção.
    Devolve (pares deste post, ids reservados para outros posts)."""
    try:
        dados = json.loads((RAIZ / "fila_telegram" / "_atual.json").read_text())
    except Exception:
        return [], set()
    br = timezone(timedelta(hours=-3))
    agora = datetime.now(br)
    slot = slot_agora()
    hora_slot = agora.replace(hour=slot, minute=0, second=0, microsecond=0)
    deste, reservados = [], set()
    for k, a in (dados.get("itens") or {}).items():
        r = str(a.get("robo") or "")
        if not r:
            continue
        if r == "proximo":
            deste.append((-1, a.get("robo_pos") or 0, k, a)); continue
        if not r.isdigit():
            continue
        try:
            marcado = datetime.fromisoformat(str(a.get("robo_em")).replace("Z", "+00:00")).astimezone(br)
        except Exception:
            marcado = None
        if int(r) == slot and (marcado is None or marcado < hora_slot + timedelta(minutes=50)):
            deste.append((0, a.get("robo_pos") or 0, k, a))
        else:
            reservados.add(k)      # é de outro post (ex.: 12h/17h de amanhã): não sai agora
    deste.sort(key=lambda x: (x[0], float(x[1] or 0)))
    pares = [(None, {"id": k, **a, "loja": a.get("loja") or k.split("-")[0]}) for _, _, k, a in deste]
    pares, _ = aplicar_atual(pares)
    pares = [p for p in pares if not velho(p[1])]
    lim = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    nomes = hist.get("nomes", {})
    ja = {nome_chave_base(k) for k, v in nomes.items() if v >= lim}
    ok, vistos = [], set()
    for par in pares:
        it = par[1]
        pos = str((it.get("postado") or {}).get("whatsapp") or "")
        n = nome_chave_base(nome_chave(it))
        if it["id"] in vistos or n in ja or (pos and pos >= lim):
            continue
        vistos.add(it["id"]); ok.append(par)
    print(f"📌 Lista do painel para o post das {slot}h: {len(ok)} (marcados: {len(deste)}; reservados pra outro post: {len(reservados)})")
    return ok, reservados


def nome_chave_base(k: str) -> str:
    return str(k).split(" | ")[0]


def preparar(quantas: int):
    shutil.rmtree(LOTE, ignore_errors=True); LOTE.mkdir()
    conteudo, todos = ler()
    hist = historico(HIST)
    validos, nao_aprovados = aplicar_atual(todos)
    unicos = {id(it) for _, it in sem_repeticao(validos, hist, "whatsapp")}
    vencidos = {it.get("id") for _, it in todos if id(it) in nao_aprovados or velho(it) or id(it) not in unicos}
    if vencidos:
        print(f"Saiu da fila (não está mais nos Aprovados, preço velho do Mercado Livre ou já postado nos últimos 5 dias): {len(vencidos)}")
        gravar(conteudo, vencidos)
        conteudo, todos = ler()
        todos, _ = aplicar_atual(todos)     # texto e preço de agora
        todos = sem_repeticao(todos, hist, "whatsapp")   # marca o que nunca foi postado (vai primeiro)
    else:
        todos = sem_repeticao(validos, hist, "whatsapp")   # marca o que nunca foi postado (vai primeiro)
    if len(todos) < quantas:   # fila curta: aprovados antigos voltam (5 dias sem postar no WhatsApp, preço conferido na hora)
        todos = list(todos) + reciclar(hist, {it.get("id") for _, it in todos})
    painel, reservados = do_painel(hist)
    ids_painel = {it["id"] for _, it in painel}
    todos = [par for par in todos if par[1].get("id") not in reservados and par[1].get("id") not in ids_painel]
    so = so_categorias()
    if so:
        todos = [par for par in todos if tipo(par[1]) in so or ("kit" in so and eh_kit(par[1]))
                 or ("brinde" in so and "brinde" in str(par[1].get("nome") or par[1].get("legenda") or "").lower())]
        print(f"Só estas categorias até o fim do dia: {', '.join(so)} · disponíveis: {len(todos)}")
    try:
        ultimos = json.loads(TIPOS.read_text())
    except Exception:
        ultimos = []
    f, completar = filtro_agora()
    if f:
        certos = [par for par in todos if combina(par[1], f)]
        print(f"Escolha do painel: {f.get('tipo')} = {f.get('valor')} · na fila: {len(certos)}")
        escolhidos = escolher(certos, quantas, [])
        if len(escolhidos) < quantas and completar:
            resto = [par for par in todos if par not in certos]
            escolhidos += escolher(resto, quantas - len(escolhidos), ultimos)
    else:
        escolhidos = escolher(todos, quantas, ultimos)
    escolhidos = painel + escolhidos     # 📌 a lista do painel vai primeiro, na ordem dela; o robô só completa
    # sobra de candidatos pra trocar os que não têm foto (sem foto não posta)
    ja = {id(it) for _, it in escolhidos}
    reserva = certos if (f and not completar) else todos
    escolhidos += [par for par in escolher(reserva, quantas * 4, ultimos) if id(par[1]) not in ja]
    lote, sem_foto = [], set()
    for i, (_, item) in enumerate(escolhidos):
        if len(lote) >= quantas:
            break
        if not preco_shopee_agora(item):     # preço da Shopee conferido agora
            sem_foto.add(item.get("id")); continue
        foto = foto_do_produto(item)
        if not foto:
            print(f"  (sem foto, não vai: {item.get('id')})")
            sem_foto.add(item.get("id")); continue
        nome = f"{i}.jpg"; (LOTE / nome).write_bytes(foto)
        lote.append({"id": item["id"], "tipo": tipo(item), "texto": com_cupons_painel(com_pix(variar_frase(para_whatsapp(item.get("legenda")), hist), item["id"]), item),
                     "foto": nome, "chave": nome_chave(item)})
    (LOTE / "lote.json").write_text(json.dumps(lote, ensure_ascii=False))
    if sem_foto:
        gravar(conteudo, sem_foto)
    print(f"Na fila: {len(todos)} · neste post: {len(lote)}")


def confirmar():
    try:
        ok = set(json.loads((LOTE / "ok.json").read_text()))
        lote = json.loads((LOTE / "lote.json").read_text())
    except Exception:
        print("Nada postado."); return
    conteudo, _ = ler()
    gravar(conteudo, ok)
    TIPOS.write_text(json.dumps([x["tipo"] for x in lote if x["id"] in ok]))
    hist = historico(HIST)
    for x in lote:
        if x["id"] in ok:
            lembrar(hist, {"id": x["id"], "texto": x["texto"]})
            hist.setdefault("frases", []).append(x["texto"].split("\n")[0].replace("*", "").strip())
    hist["frases"] = hist.get("frases", [])[-12:]
    HIST.write_text(json.dumps(hist, ensure_ascii=False))
    # pro painel saber o que o robô já postou (a rodada leva pro painel): últimas 40 horas
    agora = datetime.now(timezone.utc)
    try:
        ids = json.loads(PAINEL.read_text())
    except Exception:
        ids = {}
    ids.update({i: agora.isoformat(timespec="seconds") for i in ok})
    lim = (agora - timedelta(hours=40)).isoformat()
    PAINEL.write_text(json.dumps({k: v for k, v in ids.items() if v >= lim}, ensure_ascii=False, indent=0, sort_keys=True))
    gravar_postados(hist)
    print(f"Postados no WhatsApp: {len(ok)}")


def gravar_postados(hist=None):
    """whatsapp_postados.js: o que saiu no WhatsApp nos últimos 7 dias (nome do produto -> quando), pro painel
    não oferecer na aba Próximos posts o que já saiu (regra dos 5 dias). Sem dado pessoal: só nome de produto e data."""
    hist = hist or historico(HIST)
    lim = (datetime.now(timezone.utc) - timedelta(days=7)).isoformat()
    nomes = {}
    for k, v in (hist.get("nomes") or {}).items():
        if v >= lim:
            n = nome_chave_base(k)
            nomes[n] = max(v, nomes.get(n, ""))
    try:
        ids = json.loads(PAINEL.read_text())
    except Exception:
        ids = {}
    dados = {"em": datetime.now(timezone.utc).isoformat(timespec="seconds"), "nomes": nomes, "ids": ids}
    (RAIZ / "whatsapp_postados.js").write_text("window.LELLA_WA_POSTADOS=" + json.dumps(dados, ensure_ascii=False, sort_keys=True)
                                               .replace("<", "\\u003c") + ";\n")


if __name__ == "__main__":
    if sys.argv[1] == "preparar":
        preparar(int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].strip() else
                 QUANTOS.get(slot_agora(), 20))   # 70 por dia: 10 às 7h e 20 às 12h, 17h e 20h
    else:
        confirmar()
