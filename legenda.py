"""Monta o texto dos posts (WhatsApp e Telegram)."""
import html
import random


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _vendas(n: int) -> str:
    if n >= 1000:
        return f"+{n // 1000} mil vendidos"
    return f"+{n} vendidos"


CHAMADAS = {
    "perfume": ["✨ Perfume com preço de outlet!", "🌸 Cheirosa gastando pouco!",
                "💐 Esse perfume tá com desconto absurdo!"],
    "skin": ["🧴 Skincare em promoção!", "💧 Sua pele agradece esse preço!",
             "✨ Cuidado com a pele gastando menos!"],
    "make": ["💄 Make com desconto!", "💋 Achadinho de maquiagem!",
             "🎨 Preço baixo pra arrasar na make!"],
    "cabelo": ["💇‍♀️ Cabelo de salão gastando pouco!", "✨ Achadinho pro cabelo!",
               "🧖‍♀️ Tratamento capilar em promoção!"],
    "unhas": ["💅 Unhas lindas gastando pouco!", "💅 Esmalte com desconto!", "✨ Achadinho pras unhas!"],
    "biju": ["✨ Acessório lindo gastando pouco!", "✨ Achadinho de acessórios!", "💎 Brilho com preço de achadinho!"],
    "cozinha": ["🍳 Achadinho pra cozinha!", "🍽️ Cozinha linda gastando pouco!"],
    "casa": ["🛏️ Achadinho pra casa!", "🛁 Cama, mesa e banho com preço bom!"],
    "geral": ["🔥 Achadinho de beleza!", "🛍️ Oferta boa demais pra deixar passar!",
              "💖 Achadinho do dia!"],
}

# casa: vêm ANTES das de beleza, com termos bem específicos ("toalha de banho" não é "corpo", "garrafa térmica" não é cabelo)
COZINHA = ["panela", "frigideira", "air fryer", "airfryer", "fritadeira", "cafeteira", "liquidificador", "batedeira", "processador de alimentos",
           "sanduicheira", "chaleira", "jogo de facas", "faqueiro", "tábua de corte", "tabua de corte", "assadeira", "forma de bolo",
           "fôrma", "utensílios de cozinha", "utensilios de cozinha", "utensílio de cozinha", "kit cozinha", "escorredor",
           "pote hermético", "potes herméticos", "pote hermetico", "potes hermeticos", "garrafa térmica", "garrafa termica",
           "copo térmico", "copo termico", "jarra", "pano de prato", "porta tempero", "talheres", "jogo de pratos", "aparelho de jantar",
           "jogo de copos", "jogo de xícaras", "jogo de xicaras", "xícara", "organizador de geladeira", "tramontina", "brinox", "rochedo"]
CASA = ["jogo de cama", "lençol", "lencol", "lençóis", "lencois", "edredom", "edredon", "cobre leito", "cobre-leito", "colcha", "fronha",
        "travesseiro", "protetor de colchão", "protetor de colchao", "cobertor", "manta de sofá", "manta para sofá", "manta casal",
        "manta queen", "jogo de toalha", "toalha de banho", "toalhas de banho", "toalha de rosto", "toalha banhão", "toalha banhao",
        "kit toalha", "roupão", "roupao", "tapete de banheiro", "tapete para banheiro", "jogo de banheiro", "toalha de mesa",
        "jogo americano", "trilho de mesa", "guardanapo", "cortina blackout", "buddemeyer", "santista", "altenburg", "karsten"]

CATEGORIAS = {   # a ordem importa: casa primeiro; unhas antes ("base para unhas"); cabelo e make antes de skincare ("sérum capilar", "óleo labial")
    "cozinha": COZINHA, "casa": CASA,
    "unhas": ["esmalte", "unha", "cutícula", "cuticula", "acetona", "removedor de esmalte", "top coat", "alicate de cut",
              "lixa de unha", "cabine led", "cabine uv", "risqué", "risque ", "colorama", "impala "],
    "biju": [" colar ", " colares", " colar,", "choker", "gargantilha", "pulseira", "bracelete", " anel ", " anéis", " aneis", "brinco",
             "argola", "ear cuff", "piercing", "tornozeleira", "bijuteria", "bijou", "semijoia", "semi joia", "semi-joia",
             "folheado a ouro", "banhado a ouro", "prata 925", "pingente",
             "relógio feminino", "relogio feminino", "óculos de sol", "oculos de sol", "bolsa feminina", "bolsa transversal", "carteira feminina", "presilha", "piranha de cabelo", "tiara", "scrunchie", "xuxinha", "laço de cabelo"],
    "perfume": ["perfume", "parfum", "eau de", "body splash", "colonia", "colônia", "fragr"],
    "cabelo": ["shampoo", "condicionador", "capilar", "cabelo", "secador", "chapinha", "prancha", "leave-in",
               "finalizador", "elseve", "antifrizz", "antiporosidade", "térmico", "termico",
               "escova secadora", "escova rotativa", "modelador", "babyliss", "alisador", "cachos", "difusor"],
    "make": ["base ", "corretivo", "batom", "labial", "lip ", "mascara de cilios", "máscara de cílios", "rimel", "rímel",
             "paleta", "sombra", "blush", "gloss", "delineador", "maquiagem"],
    "corpo": ["corporal", "corpo", "esfoliante", "desodorante", "loção", "locao", "manteiga"],
    "skin": ["serum", "sérum", "hidratante", "protetor solar", "facial", "vitamina c", "acido", "ácido",
             "limpeza", "tonico", "tônico", "skincare"],
    "natal": ['pisca pisca', 'pisca-pisca', 'papai noel', 'árvore de natal', 'arvore de natal', 'guirlanda', 'bola de natal', 'bolas de natal', 'presépio', 'presepio', 'enfeite de natal', 'enfeites de natal', 'decoração de natal', 'decoracao de natal', 'boneco de natal', 'bonequinho', 'rena', 'boneco de neve', 'festão', 'festao', 'cordão de luz', 'fio de fada', 'cortina de luz', 'estrela de natal', 'meia de natal', 'mesa de natal', 'natalino', 'natalina'],   # decoração de Natal (por último, depois das de beleza)
}


def categoria(nome: str) -> str:
    n = " " + nome.lower() + " "
    for cat, termos in CATEGORIAS.items():
        if any(t in n for t in termos):
            return cat
    return "geral"


LOJAS = {"shopee": "Shopee", "mercadolivre": "Mercado Livre", "amazon": "Amazon", "tiktok": "TikTok Shop"}


GRUPO = "https://chat.whatsapp.com/DwKB59rVjCLC4VCVBtgmst"
FRASES = [
    "Mais ACHADINHOS para vocês 🤩", "OFERTA DE BLACK 🔥🔥🔥 CORREEE 🏃‍♀️", "O preço ta MARAVILHOSO 🤩",
    "IMPERDÍVEL 😱💥", "É POR POUCO TEMPO ⏰", "⏰ *OFERTA DO DIA*", "✅ *Loja oficial*", "🏆 *MAIS VENDIDO*",
    "📲 *MAIS COMPARTILHADO*", "🔎 *MAIS BUSCADO*", "🎄✨ ACHADINHO DE NATAL ✨🎄",
]


NEUTRAS = {
    "perfume": ["🌸 Achadinho pra ficar cheirosa", "💐 Perfume que vale a pena"],
    "skin": ["💧 Sua pele agradece!", "🧴 Achadinho de skincare"],
    "make": ["💋 Achadinho de maquiagem!", "💄 Pra arrasar na make"],
    "cabelo": ["✨ Achadinho pro cabelo!", "💇‍♀️ Cabelo de salão em casa"],
    "corpo": ["💖 Achadinho pro corpo!", "🛁 Momento autocuidado"],
    "unhas": ["💅 Achadinho pras unhas!", "💅 Unhas de salão em casa"],
    "biju": ["💍 Achadinho de acessórios!", "✨ Pra completar o look"],
    "cozinha": ["🍳 Achadinho pra cozinha", "🍽️ Pra deixar a cozinha mais prática"],
    "casa": ["🛏️ Achadinho pra casa", "🛁 Cama, mesa e banho com preço bom"],
    "geral": ["💖 Achadinho que vale a pena", "🔥 Achadinho de beleza!"],
    "natal": ["🎄 Deixe sua casa no clima do Natal ✨", "🎅 Decoração de Natal com preço de achadinho", "🎄✨ ACHADINHO DE NATAL ✨🎄"],
}
COM_DESCONTO = {
    "perfume": "💐 Esse perfume tá com desconto!", "skin": "🧴 Skincare em promoção!", "make": "💄 Make com desconto!",
    "cabelo": "🧖‍♀️ Tratamento capilar em promoção!", "corpo": "🛁 Autocuidado com desconto!", "unhas": "💅 Esmalte com desconto!", "biju": "💍 Acessório com desconto!", "cozinha": "🍳 Cozinha com desconto!", "casa": "🛏️ Cama, mesa e banho com desconto!", "geral": "🛍️ Achadinho com desconto!",
}


NATAL = ["🎄 Kit de Natal pra presentear 🎁", "🎁 Presente de Natal resolvido!", "🎄✨ ACHADINHO DE NATAL ✨🎄",
         "🎁 Ideia de presente pra quem você ama", "🎄 Presenteie com carinho neste Natal 💖"]


NAO_BELEZA = ("sacola", "saco ", "sacos", "fio", "led", "foto", "cesta", "joia", "jóia", "brinco", "colar", "caneca",
              "infantil", "brinquedo", "embalagem", "papel", "laço", "fita", "vela", "decoração", "enfeite",
              "sex", "erótic", "erotic", "íntim", "intim", "réplica", "contratipo", "inspirad")


def eh_kit_presente(nome: str) -> bool:
    """Kit de beleza pra presente (não sacola, enfeite, joia etc.)."""
    n = (nome or "").lower()
    if not any(t in n for t in ("kit", "presente", "natal", "estojo")):
        return False
    if any(t in n for t in NAO_BELEZA):
        return False
    return categoria(nome) not in ("geral", "natal", "cozinha", "casa") or any(m in n for m in ("boticário", "boticario", "natura", "eudora", "jequiti",
                                                              "avon", "nivea", "granado", "l'occitane", "o.u.i"))


import re as _re
_PROMO = [_re.compile(p, _re.I) for p in (
    r"\b(?:leve|compre)\s*\d+\s*(?:e\s+)?(?:aproveite|ganhe)\s+(?:at[eé]\s+)?\d+\s*%\s*(?:de\s+)?(?:desconto|off)",
    r"\b(?:leve|compre)\s*\d+\s*(?:e\s+)?(?:pague|ganhe|leve)\s*\d+\b",
    r"\b\d+\s*(?:ª|a)\s*unidade\s+(?:com\s+|por\s+)?\d+\s*%\s*(?:de\s+)?(?:desconto|off)",
    r"\bganhe\s+(?:um\s+|uma\s+)?(?:brinde|n[eé]cessaire|necessaire|mini\s+\w+|miniatura|amostra|sacola|bolsa|pincel|esponja|toalha|travesseiro|frete)\w*",
)]


def promo_extra(texto: str) -> str:
    """Promoção escrita pela loja: "Leve 2 e aproveite 20% de desconto", "Compre 2 ganhe 1", "2ª unidade 50% off",
    "Ganhe um nécessaire". Vazio quando não tem."""
    t = _re.sub(r"\s+", " ", texto or "")
    for p in _PROMO:
        m = p.search(t)
        if m:
            r = m.group(0).strip(" -–+.!")
            return r[:1].upper() + r[1:]
    return ""


def tem_brinde(nome: str) -> bool:
    """Produto de beleza que vem com brinde (a loja escreve "+ brinde", "ganhe brinde" no nome)."""
    n = (nome or "").lower()
    if "brinde" not in n:
        return False
    if any(t in n for t in NAO_BELEZA):
        return False
    return categoria(nome) not in ("geral", "natal")


def epoca_natal() -> bool:
    from datetime import date
    h = date.today()
    return (h.month == 11 and h.day >= 15) or (h.month == 12 and h.day <= 25)


def frases_contexto(p, desconto: int = 0, cupom: bool = False) -> list[str]:
    """Só frases que são VERDADE pra este produto, a partir dos dados dele."""
    from datetime import date
    hoje = date.today()
    if eh_kit_presente(p.nome) and epoca_natal():
        return NATAL
    if categoria(p.nome) == "natal":
        n = (p.nome or "").lower()
        extra = ["✨ Sua casa mais iluminada neste Natal"] if any(x in n for x in ("pisca", "led", "luz", "fio de fada")) else []
        return extra + NEUTRAS["natal"]
    n = (p.nome or "").lower()
    cat = categoria(p.nome)
    marca = None
    try:
        import tomllib, filtros
        from pathlib import Path as _P
        cfg = tomllib.loads((_P(__file__).parent / "config.toml").read_text())
        marca = filtros.marca_do_produto(p, cfg["busca"]["marcas_favoritas"])
    except Exception:
        pass
    oficial = p.selo in ("Shopee Mall", "Loja Oficial") and "oficial" in (p.loja_nome or "").lower()
    fatos = []
    if desconto >= 40: fatos += ["Desconto absurdo 🤯", "Baixou demais 📉😱"]
    elif desconto >= 20: fatos += ["Baixou demais 📉😱", "Olha esse preço 👀🔥"]
    elif desconto > 0: fatos += ["Olha esse preço 👀🔥"]
    if hoje.month == 12 and hoje.day <= 24:
        fatos += ["🎁 Presente de Natal com desconto 🎄"]
    if (hoje.month == 12 and hoje.day >= 26) or (hoje.month == 1 and hoje.day <= 1):
        fatos += ["🥂 Pra brilhar no Réveillon ✨"]
    if cupom: fatos += ["🎟️ *Tem cupom*"]
    # loja oficial / Shopee Mall já aparecem no corpo do post: não repetir na abertura
    if p.loja == "shopee" and p.vendas >= 10000: fatos += ["🏆 *Um dos mais vendidos da Shopee*"]
    if p.preco <= 30: fatos += ["Corre que tá baratinho 🏃‍♀️💨"]
    if desconto > 0: fatos.append(COM_DESCONTO.get(cat, COM_DESCONTO["geral"]))
    return fatos + NEUTRAS.get(cat, NEUTRAS["geral"]) + ["Mais ACHADINHOS para vocês 🤩"]


def frase(p, desconto: int = 0, cupom: bool = False) -> str:
    """Escolhe uma frase verdadeira; produtos diferentes ganham frases diferentes."""
    import zlib
    ops = frases_contexto(p, desconto, cupom)
    return ops[zlib.crc32(str(p.id).encode()) % len(ops)]


def _norm(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def nome_loja_limpo(loja_nome: str) -> str:
    """'L'Oréal Paris - Loja Oficial' -> "L'Oréal Paris"; 'Loja oficial Natura' -> 'Natura'."""
    import re
    n = re.sub(r"(?i)\s*[-–|·]?\s*(loja oficial|official store|oficial)\s*[-–|·]?\s*", " ", loja_nome or "")
    return " ".join(n.split())


def eh_loja_oficial(p, marca: str | None = None) -> bool:
    """Loja oficial da marca: Mercado Livre 'Loja Oficial', ou Shopee Mall cujo nome é a marca / tem 'oficial'."""
    if p.selo == "Loja Oficial":
        return True
    if p.selo != "Shopee Mall":
        return False
    loja = _norm(p.loja_nome)
    if "oficial" in loja or "official" in loja:
        return True
    return bool(marca) and _norm(marca) in loja


def linha_loja(p, marca: str | None = None) -> str | None:
    """Uma linha só, sempre com o nome da loja (sem repetir)."""
    nome = nome_loja_limpo(p.loja_nome)
    if eh_loja_oficial(p, marca):
        return f"Loja oficial {nome}" if nome else "Loja oficial"
    return None   # loja que não é a oficial da marca: não escreve selo nenhum (nada de "Shopee Mall")


def limpar_nome(nome: str) -> str:
    nome = html.unescape(nome or "")
    if " | " in nome:
        nome = nome.split(" | ")[0]
    return " ".join(nome.split())


VITRINE = "https://lellabeauty.github.io"


def nome_curto(nome: str, maximo: int = 60) -> str:
    """Tira a "cauda" de busca que as lojas põem no nome (ex.: "Todo Tipo De Pele Dia/noite"),
    parando no tamanho (30g, 100ml...) quando tem; senão corta numa palavra inteira."""
    import re
    n = limpar_nome(nome)
    m = re.search(r"^(.*?\b\d+(?:[.,]\d+)?\s?(?:ml|g|kg|mg|l|un|unidades|cápsulas)\b)", n, re.I)
    if m and len(m.group(1)) >= 15:
        n = m.group(1)
    if len(n) > maximo:
        n = n[:maximo].rsplit(" ", 1)[0].rstrip(" -,/|") + "…"
    return n


import re as _re_k
COREANAS = ["cosrx", "skin1004", "skin 1004", "anua", "laneige", "some by mi", "beauty of joseon", "isntree", "torriden", "innisfree",
            "etude", "missha", "klairs", "round lab", "medicube", "numbuzin", "mixsoon", "dr.jart", "dr. jart", "sulwhasoo", "banila co",
            "purito", "neogen", "tirtir", "rom&nd", "romand", "peripera", "clio", "holika", "nature republic", "the face shop", "biodance",
            "axis-y", "haruharu", "heimish", "goodal", "abib", "vt cosmetics", "ma:nyo", "manyo", "cos de baha", "benton", "illiyoon",
            "aestura", "celimax", "d'alba", "dalba", "skinfood", "jumiso", "by wishtrend", "isoi", "ample:n", "coreano", "coreana", "korean", "k-beauty"]
LINHA_COREANA = "🇰🇷 Produto coreano, o queridinho do momento"


def eh_coreano(nome, marca=None):
    t = " " + (nome or "").lower() + " " + (marca or "").lower() + " "
    return any(_re_k.search(r"(?<![a-z])" + _re_k.escape(k) + r"(?![a-z])", t) for k in COREANAS)


def montar(p, cfg, menor_preco_30d: float | None = None, preco_ref: float | None = None) -> dict:
    """Retorna {'whatsapp': texto, 'telegram': html} no formato enxuto da Lella Beauty."""
    import re as _re
    menor = menor_preco_30d is not None and p.preco <= menor_preco_30d
    nome = nome_curto(p.nome)
    nota = str(round(p.nota, 1)).replace(".", ",")
    from filtros import marca_do_produto
    marca = marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) or (p.extras or {}).get("marca")
    loja_txt = linha_loja(p, marca)
    off_ver = round((1 - p.preco / preco_ref) * 100) if preco_ref else 0
    abertura = frase(p, off_ver)
    ex = p.extras or {}
    selo = loja_txt or ""   # sem a nota (estrela): deixa o post mais leve

    # ---- WhatsApp
    l = [abertura, "", f"🛍️ *{nome}*"]
    coreano = eh_coreano(p.nome, marca)
    if selo:
        l.append(f"✅ {selo}")
    if coreano:
        l.append(LINHA_COREANA)
    # "De" só com preço verificado (histórico ou riscado da própria loja)
    if preco_ref:
        l.append(f"De ~{_brl(preco_ref)}~")
    l.append(f"💸 Por *{_brl(p.preco)}*" + (f"  ({off_ver}% OFF)" if off_ver else "") + ("  🚚 Frete grátis" if ex.get("frete_gratis") else ""))
    if menor:
        l.append("📉 Menor preço dos últimos 30 dias")
    if tem_brinde(p.nome):
        l.append("🎁 *Vem com brinde!*")
    promo = (getattr(p, "extras", None) or {}).get("promo_extra") or ""
    if promo and not ("brinde" in promo.lower() and tem_brinde(p.nome)):
        l.append(f"🎉 *{promo}*")
    if ex.get("cupom_produto"):
        l.append(f"🎟️ Cupom: *{ex['cupom_produto']}* (é só ativar na página do produto)")
    l += ["", f"🛒 {p.link_afiliado}", "",
          "⚠️ Promoção pode acabar a qualquer momento",
          f"🛍️ Todas as ofertas do dia: {VITRINE}",
          f"💖 Convide suas amigas para o Grupo VIP: {GRUPO}"]
    whatsapp = _re.sub(r"\n{3,}", "\n\n", "\n".join(l))

    # ---- Telegram (HTML)
    e = html.escape
    t = [f"<b>{e(abertura.replace('*', ''))}</b>", "", f"🛍️ <b>{e(nome)}</b>"]
    if selo:
        t.append(f"✅ {e(selo)}")
    if coreano:
        t.append(LINHA_COREANA)
    if preco_ref:
        t.append(f"De <s>{_brl(preco_ref)}</s>")
    t.append(f"💸 Por <b>{_brl(p.preco)}</b>" + (f"  ({off_ver}% OFF)" if off_ver else "") + ("  🚚 Frete grátis" if ex.get("frete_gratis") else ""))
    if menor:
        t.append("📉 Menor preço dos últimos 30 dias")
    if tem_brinde(p.nome):
        t.append("🎁 <b>Vem com brinde!</b>")
    promo = (getattr(p, "extras", None) or {}).get("promo_extra") or ""
    if promo and not ("brinde" in promo.lower() and tem_brinde(p.nome)):
        t.append(f"🎉 <b>{html.escape(promo)}</b>")
    if ex.get("cupom_produto"):
        t.append(f"🎟️ Cupom: <b>{e(ex['cupom_produto'])}</b> (é só ativar na página do produto)")
    t += ["", f'🛒 <a href="{e(p.link_afiliado)}">COMPRAR</a>', "",
          "⚠️ <i>Promoção pode acabar a qualquer momento</i>",
          f'🛍️ <a href="{VITRINE}">Todas as ofertas do dia</a>',
          f'💖 <a href="{GRUPO}">Convide suas amigas para o Grupo VIP</a>']
    telegram = _re.sub(r"\n{3,}", "\n\n", "\n".join(t))

    return {"whatsapp": whatsapp, "telegram": telegram}
