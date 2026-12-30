"""
POSTA A FILA DO TELEGRAM (o que ela aprovou no painel)

O painel grava cada oferta aprovada em fila_telegram/<quando>-<id>.json
({legenda em HTML, foto em base64}). A cada 30 minutos este script posta as
3 mais antigas no canal, uma seguida da outra, e tira da fila.

Chaves (Secrets do GitHub): TELEGRAM_TOKEN, TELEGRAM_CANAL
"""
import base64
from html import unescape as html_unescape
import json
import os
import random
import re
import sys
import time
from pathlib import Path

from telegram_auto import enviar_foto

PASTA = Path(__file__).parent / "fila_telegram"


def enviar_texto(token: str, canal: str, texto: str):
    import urllib.parse, urllib.request
    dados = urllib.parse.urlencode({"chat_id": canal, "text": texto, "parse_mode": "HTML"}).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=dados, timeout=60) as r:
        if not json.load(r).get("ok"):
            raise RuntimeError("Telegram recusou")


def foto_do_produto(item: dict) -> bytes | None:
    """Foto pra postar: a que veio no item, a guardada pelo robô ou a da Shopee (API de afiliados). Sem foto: vai o texto, e o Telegram mostra a prévia do link."""
    if item.get("foto"):
        return base64.b64decode(item["foto"])
    pid, url = str(item.get("id") or ""), None
    try:   # o robô ainda tem a foto guardada (ofertas das últimas buscas)
        for x in json.loads((Path(__file__).parent / "recentes.json").read_text()):
            if x.get("id") == pid and str(x.get("foto") or "").startswith("data:image"):
                return base64.b64decode(x["foto"].split(",", 1)[1])
    except Exception:
        pass
    from telegram_auto import baixar, SITE
    for u in ([f"{SITE}/img/{item['foto_id']}.jpg"] if item.get("foto_id") else []) + [f"{SITE}/img/{pid}.jpg"]:
        try:   # foto que já está na vitrine
            return baixar(u, tentativas=1)
        except Exception:
            pass
    if pid.startswith("mercadolivre-"):
        try:   # foto da página do produto no Mercado Livre
            import re, urllib.request
            req = urllib.request.Request("https://produto.mercadolivre.com.br/" + pid.split("-", 1)[1].replace("MLB", "MLB-", 1),
                                         headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "pt-BR"})
            with urllib.request.urlopen(req, timeout=30) as r:
                m = re.search(r'property="og:image" content="(https://[^"]+)"', r.read().decode(errors="replace"))
            if m:
                return baixar(m.group(1), tentativas=2)
        except Exception as e:
            print(f"  (ML sem foto pra {pid}: {str(e)[:60]})")
    try:
        if pid.startswith("shopee-") and pid[7:].isdigit():
            from lojas import shopee
            q = "{ productOfferV2(itemId: %s, limit: 1) { nodes { imageUrl } } }" % int(pid[7:])
            nos = shopee._chamar({"query": q}, tentativas=4)["productOfferV2"]["nodes"]
            url = nos[0]["imageUrl"] if nos else None
        if url:
            from telegram_auto import baixar
            return baixar(url)
    except Exception as e:
        print(f"  (sem foto pra {pid}: {str(e)[:60]})")
    if str(item.get("story") or "").startswith("https://"):
        try:   # só a FOTO do produto recortada da arte do story (a arte inteira pode ter preço e título antigos)
            return recortar_story(baixar(item["story"], tentativas=2))
        except Exception as e:
            print(f"  (story sem recorte pra {pid}: {str(e)[:60]})")
    print(f"  (nenhuma foto pra {pid}: vai só o texto)")
    return None


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def preco_shopee_agora(item: dict) -> bool:
    """Shopee: confere o preço na hora de postar. Mudou = troca o preço do texto (e tira o 'De'/'% OFF',
    que ficaria errado). Produto sumiu = não posta. Sem a chave da Shopee = só posta se conferido nas últimas 24h."""
    pid = str(item.get("id") or "")
    if pid.startswith("mercadolivre-MLB"):
        return preco_ml_agora(item)
    if not (pid.startswith("shopee-") and pid[7:].isdigit()):
        return True
    from datetime import datetime, timedelta, timezone
    agora = datetime.now(timezone.utc)
    try:
        from lojas import shopee
        q = "{ productOfferV2(itemId: %s, limit: 1) { nodes { priceMin priceMax priceDiscountRate offerLink } } }" % int(pid[7:])
        nos = shopee._chamar({"query": q}, tentativas=3)["productOfferV2"]["nodes"]
    except Exception as e:
        print(f"  (Shopee não respondeu o preço de {pid} agora, não postei: {str(e)[:60]})")
        return False
    if not nos or not nos[0].get("priceMin"):
        print(f"  (Shopee: {pid} não está mais à venda, não postei)")
        return False
    if shopee.varia_preco(nos[0]):
        print(f"  (Shopee: {pid} tem opções com preços diferentes (ex.: 1 unidade ou o kit), não postei)")
        return False
    novo = round(float(nos[0]["priceMin"]), 2)
    t = str(item.get("legenda") or "")
    antes = _preco_legenda(t)
    if antes is None:
        return False
    if not int(nos[0].get("priceDiscountRate") or 0) and novo > antes * 1.15:
        print(f"  (Shopee: promoção de {pid} acabou ({_brl(antes)} → {_brl(novo)}), não postei)")
        return False
    if abs(antes - novo) >= 0.01:
        t = re.sub(r"De\s*(?:<s>|~)\s*R\$\s*[\d.,]+\s*(?:</s>|~)\s*\n", "", t)
        t = re.sub(r"(Por\s*(?:<b>|\*)?\s*)R\$\s*[\d.]+,\d{2}((?:</b>|\*)?)(\s*\(\d+% OFF\))?", lambda m: m.group(1) + _brl(novo) + m.group(2), t, count=1)
        print(f"  (Shopee: preço de {pid} mudou de {_brl(antes)} para {_brl(novo)}, postei com o preço novo)")
        item["legenda"] = t
    link = str(nos[0].get("offerLink") or "")
    if link.startswith("https://s.shopee.com.br/") and link not in item["legenda"]:
        # o link do painel às vezes leva a outro produto: usa o link oficial deste produto (da conta dela)
        item["legenda"] = re.sub(r"https://(?:s\.shopee\.com\.br|shopee\.com\.br)/[^\s<]+", link, item["legenda"], count=1)
        print(f"  (Shopee: link de {pid} trocado pelo link certo do produto)")
    item["conferido"] = agora.isoformat()
    return True


def _ml_pagina(num: str, legenda: str = ""):
    """Preço do anúncio agora, lido na vitrine da loja oficial dele (a página do produto bloqueia robôs).
    None se não deu pra ler agora."""
    from lojas import ml_site
    t = html_unescape(str(legenda or ""))
    m = re.search(r"Loja oficial ([^<*\n]+)", t)
    nome = (m.group(1).strip().lower() if m else "")
    lojas = [(slug, marca) for slug, marca in ml_site.LOJAS.items() if marca.lower() == nome]
    if not lojas:
        lojas = list(ml_site.MULTIMARCAS and [(s_, ml_site.LOJAS[s_]) for s_ in ml_site.MULTIMARCAS if ml_site.LOJAS[s_].lower() in nome])
    for slug, marca in lojas:
        try:
            for p in ml_site.ler_loja(slug, marca):
                if p.id == f"MLB{num}" and p.preco:
                    return round(float(p.preco), 2)
        except Exception as e:
            print(f"  (Mercado Livre: loja {slug} não abriu: {str(e)[:60]})")
    return None


def preco_ml_agora(item: dict) -> bool:
    """Mercado Livre: confere o preço na vitrine da loja oficial na hora de postar. Mudou = posta com o preço
    novo (sem o 'De'/'% OFF'). Se não achar lá, só posta se o preço foi conferido nas últimas 8h."""
    from datetime import datetime, timedelta, timezone
    agora = datetime.now(timezone.utc)
    pid = str(item.get("id") or "")
    novo = _ml_pagina(pid.split("MLB")[-1], item.get("legenda"))
    if novo is None:
        try:
            pr = json.loads((Path(__file__).parent / "precos_ml.json").read_text())["precos"].get(pid) or {}
            c = datetime.fromisoformat(str(pr.get("conferido_em")).replace("Z", "+00:00"))
            if agora - (c if c.tzinfo else c.replace(tzinfo=timezone.utc)) <= timedelta(hours=3) and pr.get("preco"):
                novo = round(float(pr["preco"]), 2)
        except Exception:
            pass
    if novo is None:
        print(f"  (Mercado Livre: não deu pra conferir o preço de {pid} agora, não postei)")
        return False
    t = str(item.get("legenda") or "")
    antes = _preco_legenda(t)
    if antes is None:
        return False
    if abs(antes - novo) >= 0.01:
        t = re.sub(r"De\s*(?:<s>|~)\s*R\$\s*[\d.,]+\s*(?:</s>|~)\s*\n", "", t)
        t = re.sub(r"(Por\s*(?:<b>|\*)?\s*)R\$\s*[\d.]+,\d{2}((?:</b>|\*)?)(\s*\(\d+% OFF\))?", lambda m: m.group(1) + _brl(novo) + m.group(2), t, count=1)
        print(f"  (Mercado Livre: preço de {pid} mudou de {_brl(antes)} para {_brl(novo)}, postei com o preço novo)")
        item["legenda"] = t
    item["conferido"] = agora.isoformat()
    return True


def recortar_story(dados: bytes) -> bytes:
    """Da arte 1080 × 1920 (story.py) pega só a área da foto do produto, sem preço nem título."""
    import io
    from PIL import Image, ImageChops
    img = Image.open(io.BytesIO(dados)).convert("RGB")
    if img.size != (1080, 1920):
        raise ValueError(f"arte com tamanho {img.size}")
    f = img.crop((100, 420, 980, 1100))
    fundo = Image.new("RGB", f.size, f.getpixel((4, 4)))
    caixa = ImageChops.difference(f, fundo).convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
    if caixa:
        f = f.crop((max(0, caixa[0] - 40), max(0, caixa[1] - 40), min(f.width, caixa[2] + 40), min(f.height, caixa[3] + 40)))
    lado = max(f.size)
    q = Image.new("RGB", (lado, lado), f.getpixel((2, 2)))
    q.paste(f, ((lado - f.width) // 2, (lado - f.height) // 2))
    out = io.BytesIO(); q.save(out, "JPEG", quality=90)
    return out.getvalue()


TIPOS = Path(__file__).parent / ".telegram_tipos.json"
ESPELHO = Path(__file__).parent / ".whatsapp_espelho.json"


def espelhar_whatsapp():
    """Cada leva nova de aprovados que chega na fila do Telegram ganha uma cópia na fila do Grupo VIP."""
    try:
        vistos = set(json.loads(ESPELHO.read_text()))
    except Exception:
        vistos = set()
    destino = Path(__file__).parent / "fila_whatsapp"
    novos = [a for a in (sorted(a for a in PASTA.glob("*.json") if not a.name.startswith("_")) if PASTA.exists() else []) if a.name not in vistos and not a.name.startswith("entrada-")]
    for a in novos:
        destino.mkdir(exist_ok=True)
        (destino / a.name).write_text(a.read_text())
        vistos.add(a.name)
    if novos:
        print(f"Copiadas pra fila do WhatsApp: {len(novos)}")
    ESPELHO.write_text(json.dumps(sorted(vistos)[-2000:]))
from legenda import COZINHA as _CAT_COZINHA, CASA as _CAT_CASA   # cozinha e cama/mesa/banho primeiro
GRUPOS = {
    "cozinha": tuple(_CAT_COZINHA),
    "casa": tuple(_CAT_CASA),
    "joia": ("brinco", "colar", "anel ", "anéis", "pulseira", "tornozeleira", "piercing", "bijuteria", "argola", "pingente", "925", "folheado", "semijoia"),
    "cabelo": ("shampoo", "xampu", "condicionador", "capilar", "cabelo", "chapinha", "secador", "babyliss", "escova", "leave-in", "finalizador"),
    "maquiagem": ("batom", "base ", "corretivo", "rímel", "rimel", "máscara de cílios", "mascara de cilios", "sombra", "blush", "gloss", "delineador", "iluminador", "paleta", "pó ", "primer", "lip", "contorno", "maquiagem", "pincel", "esponja"),
    "pele": ("sérum", "serum", "hidratante", "protetor solar", "creme", "sabonete", "tônico", "tonico", "facial", "vitamina c", "ácido", "acido", "skincare", "skin care", "limpeza", "máscara facial", "olheira", "esfoliante", "corporal"),
    "perfume": ("perfume", "colônia", "colonia", "body splash", "eau de", "deo ", "desodorante", "fragrância"),
    "unha": ("esmalte", "unha", "gel ", "manicure"),
    "acessorio": ("bolsa", "necessaire", "óculos", "oculos", "relógio", "relogio", "presilha", "piranha", "tiara", "espelho", "organizador"),
}


def tipo(item: dict) -> str:
    t = re.sub(r"<[^>]+>", " ", str(item.get("legenda") or "")).lower()[:300] + " "
    for nome, chaves in GRUPOS.items():
        if any(c in t for c in chaves):
            return nome
    return "outro:" + str(item.get("loja") or "")


FRASES_CALMAS = {
    "perfume": ["🌸 Pra quem ama um perfume marcante", "Um cheirinho gostoso pro dia a dia 🌸", "Perfume bom com um preço bacana",
                "Pra deixar seu cheiro por onde passar ✨", "Uma fragrância que vale conhecer", "Achei esse perfume com um preço bom 💐"],
    "skin": ["Um carinho pra sua pele 💧", "Pra incluir na rotina de skincare", "Skincare bom com preço justo 🧴",
             "Pra uma rotina simples e gostosa", "Sua pele merece esse cuidado", "Cuidado com a pele sem complicação ✨"],
    "make": ["Pra uma make bonita e prática 💄", "Um achadinho pra sua necessaire", "Make boa com preço justo",
             "Pro dia a dia ou pra uma ocasião especial 💋", "Esse vale ter na necessaire", "Pra deixar a make mais leve ✨"],
    "cabelo": ["Um carinho pros seus fios ✨", "Pra cuidar do cabelo em casa", "Cabelo bem cuidado sem sair de casa 💆‍♀️",
               "Pra incluir no cronograma capilar", "Seus fios vão gostar desse", "Um cuidado gostoso pro cabelo"],
    "corpo": ["Um momento de autocuidado 🛁", "Pra pele macia e cheirosa", "Cuidado com o corpo no dia a dia ✨",
              "Pra deixar o banho mais gostoso", "Autocuidado com preço bom 💖"],
    "unhas": ["Pra unhas bonitas em casa 💅", "Um achadinho pras unhas", "Unhas caprichadas sem sair de casa"],
    "biju": ["Um detalhe que completa o look ✨", "Delicado e fácil de combinar", "Pra dar um toque especial no visual 💍"],
    "natal": ["🎄 Uma ideia de presente pra esse Natal", "Pra deixar o Natal mais bonito ✨", "Presente bonito e prático 🎁"],
    "cozinha": ["Um achadinho pra cozinha 🍳", "Pra deixar a cozinha mais prática", "Cozinha bonita com preço justo 🍽️"],
    "casa": ["Um achadinho pra casa 🛏️", "Pra deixar a casa mais aconchegante", "Cama, mesa e banho com preço bom ✨"],
    "geral": ["Achei esse e lembrei de vocês 💕", "Um achadinho que vale olhar", "Separei esse pra vocês ✨", "Uma dica de hoje 💖"],
}
FRASES_LIVRES = FRASES_CALMAS["geral"]
AVISO_CALMO = "ℹ️ Preço do momento do post, pode mudar."
_AVISO_VELHO = re.compile(r"⚠️\s*(?:<[^>]+>|[*_])*\s*Promo[cç][aã]o (?:pode acabar|sujeita a altera[cç][aã]o) a qualquer momento!*[ \t]*(?:<[^>]+>|[*_])*")


def _cat_do_texto(texto: str) -> str:
    """Categoria pelo nome do produto (linha da sacolinha)."""
    nome = ""
    for l in re.sub(r"<[^>]+>|[*~_]", "", texto).split("\n"):
        if l.strip().startswith("🛍"):
            nome = l; break
    try:
        from legenda import categoria, eh_kit_presente, epoca_natal
        if eh_kit_presente(nome) and epoca_natal():
            return "natal"
        return categoria(nome)
    except Exception:
        return "geral"



def nome_chave(item: dict) -> str:
    """Nome do produto (linha 🛍️) normalizado: o mesmo produto com outro link conta como repetido."""
    t = re.sub(r"<[^>]+>|[*~_]", "", html_unescape(str(item.get("legenda") or item.get("texto") or "")))   # &#x27; = ' (senão o mesmo nome vira 2)
    m = re.search(r"Por\s*R\$\s*([\d.,]+)", t)
    preco = m.group(1) if m else ""          # mesmo produto com preço diferente = pode postar de novo
    for l in t.split("\n"):
        if l.strip().startswith("🛍"):
            n = re.sub(r"[^a-z0-9à-ú ]", "", l.lower())
            return " ".join(n.split()[:6]) + " | " + preco
    return str(item.get("id")) + " | " + preco


def _limpa_chave(k: str) -> str:
    """Chaves antigas guardadas com o código do apóstrofo (lx27huile) = a mesma de agora (lhuile)."""
    nome, _, preco = k.partition(" | ")
    return re.sub(r"x27|x22|quot\b|\bamp\b", "", nome).strip() + " | " + preco


def historico(arq: Path) -> dict:
    try:
        h = json.loads(arq.read_text())
    except Exception:
        return {"nomes": {}, "frases": []}
    nomes = {}
    for k, v in (h.get("nomes") or {}).items():
        k2 = _limpa_chave(k)
        nomes[k2] = max(v, nomes.get(k2, ""))
    h["nomes"] = nomes
    return h


DIAS_MESMO_PRODUTO = 15   # o mesmo produto (qualquer preço) só volta no MESMO canal depois de 15 dias
DIAS_MESMO_PRECO = 15     # o mesmo produto com o MESMO preço: 15 dias


def _nome(k: str) -> str:
    return k.split(" | ")[0]


def _ja_postados(dias: int) -> set:
    """Nomes de produto postados em QUALQUER canal (WhatsApp ou Telegram) nos últimos dias."""
    from datetime import datetime, timedelta, timezone
    lim = (datetime.now(timezone.utc) - timedelta(days=dias)).isoformat()
    out = set()
    for arq in (".whatsapp_historico.json", ".telegram_historico.json"):
        h = historico(Path(__file__).parent / arq)
        out |= {_nome(k) for k, v in h.get("nomes", {}).items() if v >= lim}
    return out


def sem_repeticao(todos: list, hist: dict, canal: str = "") -> list:
    """Tira da escolha o que já foi postado (pelo robô OU por você pelo painel):
    o mesmo produto no mesmo canal nos últimos 15 dias (qualquer preço),
    e repetidos dentro da fila. Marca como "novo" o que nunca foi postado em canal nenhum (vai primeiro)."""
    from datetime import datetime, timedelta, timezone
    agora = datetime.now(timezone.utc)
    lim_preco = (agora - timedelta(days=DIAS_MESMO_PRECO)).isoformat()
    lim_prod = (agora - timedelta(days=DIAS_MESMO_PRODUTO)).isoformat()
    nomes = hist.get("nomes", {})
    ja_preco = {k for k, v in nomes.items() if v >= lim_preco}
    ja_prod = {_nome(k) for k, v in nomes.items() if v >= lim_prod}
    ja_pal = [palavras(n) for n in ja_prod]          # pra pegar o MESMO produto com outro nome/anúncio
    alguma_vez = _ja_postados(30)
    lim_dia = (agora - timedelta(hours=36)).isoformat()   # marca/linha que saiu há pouco vai pro fim da fila
    recentes = {" ".join(_nome(k).split()[:2]) for k, v in nomes.items() if v >= lim_dia}
    vistos, vistos_pal, out = set(), [], []
    for par in todos:
        it = par[1]; k = nome_chave(it); n = _nome(k)
        pos = it.get("postado") or {}
        marca_painel = str(pos.get(canal) or "") if canal else ""
        if k in ja_preco or n in ja_prod or n in vistos or (marca_painel and marca_painel >= lim_prod):
            continue
        p = palavras(n)
        if any(parecido(p, q) for q in ja_pal) or any(parecido(p, q) for q in vistos_pal):
            continue
        it["_novo"] = n not in alguma_vez and not any(pos.values() if isinstance(pos, dict) else [])
        it["_recente"] = " ".join(n.split()[:2]) in recentes
        vistos.add(n); vistos_pal.append(p); out.append(par)
    return out


_COMUNS = {"com", "para", "de", "do", "da", "dos", "das", "em", "kit", "combo", "feminino", "feminina", "masculino",
           "masculina", "unissex", "original", "promocao", "novo", "nova", "cor", "tamanho", "unidades", "the", "and"}


def palavras(nome: str) -> frozenset:
    """Palavras que identificam o produto (sem acento, sem números e sem palavras comuns)."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(nome).lower()).encode("ascii", "ignore").decode()
    return frozenset(w for w in re.findall(r"[a-z0-9]+", t) if len(w) >= 3 and not any(c.isdigit() for c in w) and w not in _COMUNS)


def parecido(a: frozenset, b: frozenset) -> bool:
    """O mesmo produto com nome um pouco diferente (ex.: outro anúncio do mesmo lip oil)."""
    if not a or not b:
        return False
    comum = len(a & b)
    return comum >= 4 or (comum >= 3 and comum >= 0.75 * min(len(a), len(b)))


def variar_frase(texto: str, hist: dict) -> str:
    """Abertura tranquila e de acordo com o produto (sem 'corre', 'imperdível'), sem repetir as últimas;
    o aviso de preço no fim também fica calmo."""
    texto = re.sub("\U0001F6CD\uFE0F?(?![\\s\uFE0F])", "\U0001F6CD\uFE0F ", str(texto))   # espaço depois da sacolinha
    texto = _AVISO_VELHO.sub(AVISO_CALMO, texto)
    linhas = texto.split("\n")
    if not linhas:
        return texto
    from legenda import epoca_natal
    if not epoca_natal():   # passou o Natal: some frase/aviso de Natal (o nome do produto fica)
        linhas = linhas[:1] + [l for l in linhas[1:] if l.strip().startswith(("🛍", "✅")) or not re.search(r"\bnatal|🎄|🎅", l, re.I)]
    if linhas[0].strip().startswith("🛍"):          # post sem frase de abertura: ganha uma
        linhas = ["", ""] + linhas
    elif len(linhas[0]) > 80:
        return "\n".join(linhas)
    recentes = hist.setdefault("frases", [])
    cat = _cat_do_texto(texto)
    ops = FRASES_CALMAS.get(cat, FRASES_CALMAS["geral"]) + (FRASES_CALMAS["geral"] if cat != "geral" else [])
    livres = [f for f in ops if f not in recentes] or ops
    linhas[0] = random.choice(livres)
    recentes.append(linhas[0])
    hist["frases"] = recentes[-12:]
    return "\n".join(linhas)


def lembrar(hist: dict, item: dict):
    from datetime import datetime, timezone
    hist.setdefault("nomes", {})[nome_chave(item)] = datetime.now(timezone.utc).isoformat()
    if len(hist["nomes"]) > 3000:
        hist["nomes"] = dict(sorted(hist["nomes"].items(), key=lambda x: x[1])[-3000:])


def aplicar_atual(todos: list) -> tuple[list, set]:
    """Troca texto/preço guardados na fila pelos de agora; tira o que não está mais aprovado."""
    from datetime import datetime, timedelta, timezone
    arq = PASTA / "_atual.json"
    try:
        dados = json.loads(arq.read_text())
        em = datetime.fromisoformat(dados["em"].replace("Z", "+00:00"))
        atual = dados["itens"]
    except Exception:
        return precos_ml_agora(todos), set()
    if datetime.now(timezone.utc) - em > timedelta(hours=12):
        return precos_ml_agora(todos), set()     # lista antiga: não confia pra tirar ninguém
    ficam, sair = [], set()
    for par in todos:
        a = atual.get(par[1].get("id"))
        if not a:
            sair.add(id(par[1])); continue
        par[1]["legenda"], par[1]["conferido"] = a["legenda"], a.get("conferido")
        par[1]["robo"] = a.get("robo")
        par[1]["postado"] = a.get("postado") or {}
        if a.get("story"):
            par[1]["story"] = a["story"]
        ficam.append(par)
    return precos_ml_agora(ficam), sair


def _preco_legenda(t: str):
    m = re.search(r"Por\s*(?:<b>|\*)?\s*R\$\s*([\d.]+,\d{2})", str(t or ""))
    return float(m.group(1).replace(".", "").replace(",", ".")) if m else None


def _brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def corrigir_de(t: str, preco: float, de: float) -> str:
    """Põe no texto o "De" da loja e o % OFF certo (texto do WhatsApp com ~ ~ ou do Telegram com <s>)."""
    t = str(t or "")
    off = int((1 - preco / de) * 100 + 1e-9)   # igual ao Mercado Livre: arredonda pra baixo
    html = "<b>" in t or "<s>" in t
    risc = f"<s>{_brl(de)}</s>" if html else f"~{_brl(de)}~"
    if re.search(r"De\s*(?:<s>|~)\s*R\$\s*[\d.,]+\s*(?:</s>|~)", t):
        t = re.sub(r"De\s*(?:<s>|~)\s*R\$\s*[\d.,]+\s*(?:</s>|~)", "De " + risc, t, count=1)
    else:
        t = re.sub(r"(💸\s*Por)", "De " + risc + "\n" + r"\1", t, count=1)
    if re.search(r"\(\d+% OFF\)", t):
        t = re.sub(r"\(\d+% OFF\)", f"({off}% OFF)", t, count=1)
    else:
        t = re.sub(r"(Por\s*(?:<b>|\*)\s*R\$\s*[\d.]+,\d{2}\s*(?:</b>|\*))", r"\1" + f"  ({off}% OFF)", t, count=1)
    return t


def com_cupom(legenda: str, off: str, preco_cupom, preco: float) -> str:
    """Põe (ou atualiza) a linha do cupom logo abaixo do preço. Sem cupom na loja agora = tira a linha antiga."""
    linhas = [l for l in str(legenda or "").split("\n") if not (l.startswith("🎟") and "upom" in l)]
    nova = ""
    if preco_cupom and preco_cupom < preco - 0.01:
        v = f"{preco_cupom:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        nova = f"🎟️ <b>Com cupom: R$ {v}</b> (é só ativar o cupom na página do produto)"
    elif off:
        nova = f"🎟️ Cupom: <b>{off}</b> (é só ativar na página do produto)"
    if nova:
        for i, l in enumerate(linhas):
            if "R$" in l and "Por" in l:
                linhas.insert(i + 1, nova); break
        else:
            return legenda
    return "\n".join(linhas)


def precos_ml_agora(todos: list) -> list:
    """Mercado Livre: usa a conferência das lojas oficiais (precos_ml.json, feita 3x por dia).
    Mesmo preço do post = conta como conferido agora. Preço diferente = o post fica de fora
    (sai com o preço certo depois que o painel atualizar)."""
    try:
        precos = json.loads((Path(__file__).parent / "precos_ml.json").read_text())["precos"]
    except Exception:
        return todos
    for par in todos:
        it = par[1]
        pr = precos.get(it.get("id")) if it.get("loja") == "mercadolivre" else None
        if not pr:
            continue
        atual = _preco_legenda(it.get("legenda"))
        if atual is not None and abs(atual - pr["preco"]) < 0.01:
            if str(pr["conferido_em"]) > str(it.get("conferido") or ""):
                it["conferido"] = pr["conferido_em"]
            de = pr.get("preco_original")
            if de and de >= pr["preco"] * 1.05:      # o "De" é o riscado que a loja mostra agora
                it["legenda"] = corrigir_de(it.get("legenda"), pr["preco"], de)
            if "cupom" in pr:                         # cupom que a loja mostra agora (tira o que acabou)
                it["legenda"] = com_cupom(it.get("legenda"), pr.get("cupom"), pr.get("cupom_preco"), pr["preco"])
        else:
            it["conferido"] = None      # preço mudou: não posta com o preço errado
    return todos


def escolhidos_agora(todos: list) -> list:
    """Os que ela marcou no painel (📌): 'proximo' vai no próximo post; uma hora (ex.: '12') vai no post
    dessa hora (ou no primeiro depois dela, se o GitHub atrasar). Os 'próximo' primeiro."""
    from datetime import datetime, timedelta, timezone
    h = datetime.now(timezone(timedelta(hours=-3))).hour
    fix = []
    for par in todos:
        r = str(par[1].get("robo") or "")
        if r == "proximo":
            fix.append((-1, par))
        elif r.isdigit() and int(r) <= h:
            fix.append((int(r), par))
    fix.sort(key=lambda x: x[0])
    if fix:
        print(f"Escolhidos por você no painel para agora: {len(fix)}")
    return [par for _, par in fix]


def frente(fix: list, escolhidos: list) -> list:
    ids = {id(p[1]) for p in fix}
    return fix + [p for p in escolhidos if id(p[1]) not in ids]



# Coisa fora do nicho (ferramenta, carro, pet, eletrônico...). Cozinha e cama, mesa e banho podem ir. nunca vai pro grupo, mesmo se estiver nos aprovados
FORA_DO_NICHO = ("parafusadeira", "furadeira", "ferramenta", "limpeza pesada", "chave de fenda", "martelo",
                 "alicate", "serra ", "broca", "automotiv", "carro", "moto ", "pneu", "vaso sanitario",
                 "vaso sanitário", "rodo", "vassoura", "mop", "pet ", "cachorro",
                 "gato ", "racao", "ração", "aquario", "aquário", "tomada", "lampada", "lâmpada", "cabo usb",
                 "carregador", "fone de ouvido", "capinha", "celular", "notebook", "teclado", "mouse")

def fora_do_nicho(item: dict) -> bool:
    m = re.search(r"🛍️?\s*(?:<b>|\*)?([^\n<*]+)", item.get("legenda", ""))
    nome = f" {(m.group(1) if m else item.get('legenda', '')).lower()} "
    from legenda import categoria, epoca_natal
    if not epoca_natal() and (categoria(nome.strip()) == "natal" or re.search(r"\bnatal(?!ia)|natalin", nome)):
        return True   # decoração e kit de Natal só na época do Natal
    return any(re.search(r"(?<!\w)" + re.escape(t.strip()) + (r"(?!\w)" if t.endswith(" ") else ""), nome) for t in FORA_DO_NICHO)

def marca_de(item: dict) -> str:
    """Marca do produto (ou a 1ª palavra do nome): no mesmo post, uma de cada marca."""
    m = str(item.get("marca") or "").strip().lower()
    if m:
        return m
    n = _nome(nome_chave(item)).split()
    return n[0] if n else ""


def escolher(todos: list, quantas: int, ultimos: list) -> list:
    """Sorteia da fila toda, um de cada tipo, evitando os tipos do último post."""
    fora = [p for p in todos if fora_do_nicho(p[1])]
    for p in fora:
        print(f"  (fora do nicho de beleza, não postei: {p[0]})")
    todos = [p for p in todos if p not in fora]
    novos = [p for p in todos if p[1].get("_novo")]; velhos = [p for p in todos if not p[1].get("_novo")]
    random.shuffle(novos); random.shuffle(velhos)
    sorteio = novos + velhos          # o que nunca foi postado vai primeiro
    sorteio = [p for p in sorteio if not p[1].get("_recente")] + [p for p in sorteio if p[1].get("_recente")]   # marca/linha postada nas últimas 36h só se faltar
    escolhidos, usados, marcas = [], set(), set()
    for evitar in (set(ultimos), set()):          # 1ª volta evita os tipos da última leva
        for par in sorteio:
            if len(escolhidos) >= quantas:
                return escolhidos
            t = tipo(par[1]); m = marca_de(par[1])
            if par in escolhidos or t in usados or t in evitar or (m and m in marcas):
                continue
            escolhidos.append(par); usados.add(t); marcas.add(m)
    for repetir_marca in (False, True):              # faltou tipo diferente: completa no sorteio (marca diferente primeiro)
        for par in sorteio:
            if len(escolhidos) >= quantas:
                break
            m = marca_de(par[1])
            if par not in escolhidos and (repetir_marca or not m or m not in marcas):
                escolhidos.append(par); marcas.add(m)
    return escolhidos


def main():
    quantas = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    token, canal = os.environ.get("TELEGRAM_TOKEN", ""), os.environ.get("TELEGRAM_CANAL", "").strip()
    if not canal:   # o @ do canal é público: fica no config
        try:
            canal = str(json.loads((Path(__file__).parent / "whatsapp" / "config.json").read_text()).get("telegram_canal") or "").strip()
        except Exception:
            pass
    if not token or not canal:
        print("Faltam TELEGRAM_TOKEN e TELEGRAM_CANAL nos Secrets."); return
    canal = canal.replace("https://", "").replace("t.me/", "")
    if not canal.startswith(("@", "-")) and not canal.isdigit():
        canal = "@" + canal
    from telegram_sync import entradas
    novas = entradas()
    if novas:
        print(f"Aprovados novos que chegaram do painel: {novas}")
    espelhar_whatsapp()
    arquivos = sorted(a for a in PASTA.glob("*.json") if not a.name.startswith("_")) if PASTA.exists() else []
    print(f"Arquivos na fila: {len(arquivos)}")
    # junta a fila toda e escolhe misturando tipos (nada de 3 brincos seguidos)
    conteudo, todos = {}, []
    for arq in arquivos:
        try:
            dados = json.loads(arq.read_text())
        except Exception:
            arq.unlink(); continue
        itens = dados.get("itens") if isinstance(dados, dict) and "itens" in dados else [dados]
        conteudo[arq] = itens
        todos += [(arq, it) for it in itens]
    ultimos = []
    try:
        ultimos = json.loads(TIPOS.read_text())
    except Exception:
        pass
    from datetime import datetime, timedelta, timezone
    def velho(it):
        if it.get("loja") != "mercadolivre":
            return False
        try:
            c = datetime.fromisoformat(str(it.get("conferido")).replace("Z", "+00:00"))
            c = c if c.tzinfo else c.replace(tzinfo=timezone.utc)
            return datetime.now(timezone.utc) - c > timedelta(hours=24)
        except Exception:
            return True
    todos, nao_aprovados = aplicar_atual(todos)
    if nao_aprovados:
        print(f"Não estão mais nos Aprovados (sai da fila): {len(nao_aprovados)}")
    tirar = {id(it) for _, it in todos if velho(it)} | nao_aprovados
    if tirar:
        print(f"Mercado Livre com preço não conferido nas últimas 24h (sai da fila): {len(tirar)}")
    todos = [(a, it) for a, it in todos if id(it) not in tirar]
    HIST = Path(__file__).parent / ".telegram_historico.json"
    hist = historico(HIST)
    repetidos = {id(it) for _, it in todos} - {id(it) for _, it in sem_repeticao(todos, hist, "telegram")}
    if repetidos:
        print(f"Já postados (mesmo produto nos últimos 15 dias, por você ou pelo robô) ou duplicados: {len(repetidos)} saem da fila")
        tirar |= repetidos
    todos = [(a, it) for a, it in todos if id(it) not in repetidos]
    escolhidos = frente(escolhidos_agora(todos), escolher(todos, quantas * 4, ultimos))   # sobra pra trocar os que não têm foto
    postou, tipos, sair = 0, [], set(tirar)
    for arq, item in escolhidos:
        if postou >= quantas:
            break
        try:
            item["legenda"] = str(item.get("legenda", "")).replace("https://tinyurl.com/lellabeauty", "https://lellabeauty.github.io")   # link antigo do site
            from telegram_sync import sem_black
            item["legenda"] = sem_black(item["legenda"])
            item["legenda"] = variar_frase(item["legenda"], hist)
            if not preco_shopee_agora(item):     # preço da Shopee conferido agora
                sair.add(id(item)); continue
            foto = foto_do_produto(item)
            if not foto:        # sem foto não posta: sai da fila e vai o próximo
                print(f"  (sem foto, não postei: {item.get('id')})")
                sair.add(id(item)); continue
            enviar_foto(token, canal, foto, item.get("legenda", "")[:1024])
        except Exception as e:
            msg = str(e)
            print(f"  ⚠️  {item.get('id')}: {msg[:120]}")
            if any(x in msg.lower() for x in ("chat not found", "unauthorized", "not enough rights")):
                print("::error::O bot não consegue postar no canal. Confira o @ do canal e se o bot é administrador.")
                sys.exit(1)
            item["tentativas"] = item.get("tentativas", 0) + 1
            if item["tentativas"] >= 3:
                sair.add(id(item))
            continue
        sair.add(id(item))
        lembrar(hist, item)
        postou += 1
        tipos.append(tipo(item))
        print(f"  ✈️  {item.get('id')} ({tipo(item)})")
        time.sleep(3)
    for arq, itens in conteudo.items():
        resto = [it for it in itens if id(it) not in sair]
        if resto:
            arq.write_text(json.dumps({"itens": resto}, ensure_ascii=False))
        else:
            arq.unlink()
    if tipos:
        TIPOS.write_text(json.dumps(tipos))
    HIST.write_text(json.dumps(hist, ensure_ascii=False))
    print(f"Postados agora: {postou}")


if __name__ == "__main__":
    main()
