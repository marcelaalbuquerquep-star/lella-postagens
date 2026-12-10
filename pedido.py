"""Produto compartilhado pelo celular (Atalho "Lella Beauty" no Compartilhar das lojas).

Recebe o texto/link compartilhado, descobre o produto, gera o link de afiliada e
publica no pacote "lella-pedidos" (o painel lê e coloca no topo de Revisar).
  python pedido.py "texto ou link compartilhado"
"""
import base64, io, json, os, re, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

PASTA = Path(__file__).parent
ARQ = PASTA / "pedidos.json"
SAIDA = PASTA / "pacote_pedidos"
UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
AFI = "matt_word=lellabeauty&matt_tool=16443474"


def abrir(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.url, r.read()


def foto(url):
    try:
        from PIL import Image
        _, b = abrir(url)
        im = Image.open(io.BytesIO(b)).convert("RGB"); im.thumbnail((600, 600), Image.LANCZOS)
        q = Image.new("RGB", (660, 660), "white"); q.paste(im, ((660 - im.width) // 2, (660 - im.height) // 2))
        buf = io.BytesIO(); q.save(buf, "JPEG", quality=82, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        print("foto:", e); return None


def preco_do_texto(t):
    m = re.findall(r"R\$\s?([\d.]+(?:,\d{1,2})?)", t)
    return float(m[0].replace(".", "").replace(",", ".")) if m else None


def nome_do_texto(t):
    n = re.sub(r"https?://\S+", "", t)
    n = re.sub(r"(?i)(confira|olha|veja|achei|dá uma olhada)( (o que|só|isso|este|esse)( produto)?)?( que)?( (eu )?encontrei)?( n[oa] (shopee|mercado livre|amazon))?[:!]?", "", n)
    n = re.sub(r"(?i)compre (na|no) (shopee|mercado livre)( agora)?!?", "", n)
    n = re.sub(r"(?i)\s+(por|a partir de|de)\s+R\$.*$", "", n)
    return re.sub(r"\s+", " ", re.sub(r"R\$\s?[\d.,]+", "", n)).strip(" -–:!.,") or None


def shopee(link, texto):
    from lojas import shopee as sp
    final, corpo = abrir(link)                   # link curto -> endereço com o número do produto
    alvo = final + " " + corpo.decode(errors="replace")[:200000]
    try:   # sem seguir o redirecionamento: a Shopee às vezes manda o endereço no cabeçalho "Location"
        class SemSeguir(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *a, **k): return None
        op = urllib.request.build_opener(SemSeguir)
        try: op.open(urllib.request.Request(link, headers={"User-Agent": UA}), timeout=20)
        except urllib.error.HTTPError as e: alvo = (e.headers.get("Location") or "") + " " + alvo
    except Exception: pass
    alvo = urllib.parse.unquote(urllib.parse.unquote(alvo))
    print("shopee link:", alvo[:160].replace("\n", " "))
    m = re.search(r"(?:i\.\d+\.(\d+))|(?:shopee\.com\.br/(?:[\w-]+/)?\d{5,}/(\d{6,}))|(?:item_?[iI]d[\"'=:\s]+(\d{6,}))", alvo)
    if not m:
        raise RuntimeError("não achei o número do produto da Shopee: " + final[:120])
    item = next(g for g in m.groups() if g)
    q = ("{ productOfferV2(itemId: %s, limit: 1) { nodes { itemId productName priceMin priceDiscountRate sales ratingStar "
         "imageUrl shopName shopType commissionRate offerLink } } }" % int(item))
    nos = sp._chamar({"query": q}, tentativas=5)["productOfferV2"]["nodes"]
    if not nos:
        raise RuntimeError("produto fora do programa de afiliados da Shopee")
    p = sp._converter(nos[0])
    return {"id": f"shopee-{p.id}", "loja": "shopee", "nome": p.nome, "preco": p.preco, "preco_original": None,
            "desconto": 0, "desconto_api": int(nos[0].get("priceDiscountRate") or 0), "link": p.link_afiliado,
            "loja_nome": p.loja_nome, "selo": p.selo, "vendas": p.vendas, "foto": foto(p.imagem)}


def _valor_aria(t):
    m = re.search(r"([\d.]+) reais?(?: com (\d+) centavos?)?", t or "")
    return int(m.group(1).replace(".", "")) + int(m.group(2) or 0) / 100 if m else None


def ml_social(link):
    """Link de afiliada meli.la: abre a sua página de divulgação, que mostra o produto com nome, preço e foto."""
    final, corpo = abrir(link)
    h = corpo.decode(errors="replace")
    card = re.search(r'"polycards":\[\{"unique_id":"[^"]*","metadata":\{"id":"(MLB\d+)"', h)
    tit = re.search(r'og:title" content="([^"]+)"', h)
    img = re.search(r'og:image" content="([^"]+)"', h)
    if not (card and tit):
        t = re.search(r"<title>([^<]{0,80})", h)
        print("meli.la sem produto:", final[:80], len(h), t.group(1) if t else "-", "polycards" in h)
        return None
    import html as _h
    nome = re.sub(r"\s+-\s+R\$\s?[\d.,]+\s*$", "", _h.unescape(tit.group(1))).strip()
    agora = re.search(r'aria-label="Agora: ([^"]+)"', h); antes = re.search(r'aria-label="Antes: ([^"]+)"', h)
    preco = _valor_aria(agora.group(1)) if agora else None
    de = _valor_aria(antes.group(1)) if antes else None
    if preco is None:   # a página mudou: tenta o preço pelos dados do produto
        for rx in (r'"price":\{"value":([\d.]+)', r'"current_price":\{"value":([\d.]+)', r'"price":([\d.]+)', r'itemprop="price" content="([\d.]+)"'):
            m = re.search(rx, h)
            if m: preco = float(m.group(1)); break
        for x in ("current_price", "andes-money-amount__fraction", 'aria-label="'):
            i = h.find(x); print("  ", x, re.sub(r"\s+", " ", h[max(0, i - 60):i + 160]) if i >= 0 else "-")
        print("preço por dados:", preco, [x for x in ("aria-label", "andes-money-amount", '"price"', "current_price") if x in h])
    o = {"id": f"mercadolivre-{card.group(1)}", "loja": "mercadolivre", "nome": nome, "preco": preco,
         "preco_original": de if de and preco and de > preco else None, "desconto": round((1 - preco / de) * 100) if de and preco and de > preco else 0,
         "link": link, "foto": None}
    if img:
        u = img.group(1); cod = re.search(r"(\d+-ML[A-Z]?\d+_\d+)", u)
        o["foto"] = foto(f"https://http2.mlstatic.com/D_NQ_NP_{cod.group(1)}-F.jpg" if cod else u) or foto(u)
    print("meli.la:", o["id"], nome[:50], preco, de)
    return o


def mercadolivre(link, texto):
    if re.search(r"meli\.la", link, re.I):
        try:
            o = ml_social(link)
            if o: return o
        except Exception as e:
            print("meli.la falhou:", e)
    final = link
    try: final, _ = abrir(link)
    except Exception: pass
    m = re.search(r"MLB-?(\d{6,})", final) or re.search(r"MLB-?(\d{6,})", link)
    if not m:
        raise RuntimeError("não achei o número do produto do Mercado Livre")
    mid = m.group(1)
    o = {"id": f"mercadolivre-MLB{mid}", "loja": "mercadolivre", "nome": nome_do_texto(texto), "preco": preco_do_texto(texto),
         "preco_original": None, "desconto": 0, "link": f"https://produto.mercadolivre.com.br/MLB-{mid}?{AFI}", "foto": None}
    try:   # o robô já conhece o produto? (lojas oficiais lidas nas buscas)
        for x in json.loads((PASTA / "recentes.json").read_text()):
            if x.get("id") == o["id"]:
                for k in ("nome", "preco", "preco_original", "desconto", "marca", "loja_nome", "selo", "oficial", "frete_gratis", "cupom_produto", "foto"):
                    if x.get(k) not in (None, ""): o[k] = x[k]
                print("achei nos produtos do robô"); return o
    except Exception as e:
        print("recentes:", e)
    try:   # dados completos pela API (com o acesso da conta), quando o Mercado Livre deixa
        from lojas import mercadolivre as ml
        st, d = ml.get(f"/items/MLB{mid}")
        if st == 200 and isinstance(d, dict):
            o["nome"] = d.get("title") or o["nome"]; o["preco"] = d.get("price") or o["preco"]
            if d.get("original_price") and d["original_price"] > (o["preco"] or 0):
                o["preco_original"] = d["original_price"]; o["desconto"] = round((1 - o["preco"] / d["original_price"]) * 100)
            pics = d.get("pictures") or []
            if pics: o["foto"] = foto(pics[0].get("secure_url") or pics[0].get("url"))
        else:
            print("API do ML:", st, str(d)[:120])
    except Exception as e:
        print("API do ML falhou:", e)
    return o


def onde_leva(url):
    class Parar(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k): return None
    op = urllib.request.build_opener(Parar)
    for _ in range(4):
        try:
            op.open(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20); return url
        except urllib.error.HTTPError as e:
            nova = e.headers.get("Location")
            if not nova or e.code not in (301, 302, 303, 307, 308): return url
            url = urllib.parse.urljoin(url, nova)
            if re.search(r"/(?:dp|gp/product|gp/aw/d)/[A-Z0-9]{10}", url): return url
        except Exception:
            return url
    return url


def do_atalho(texto):
    """Lê o texto pronto do atalho "Achadinhos Amazon" (o iPhone já abriu a página da Amazon)."""
    r = {}
    n = re.search(r"🛍\ufe0f?\s*(.+)", texto)
    if n: r["nome"] = re.sub(r"\s+", " ", n.group(1).replace("*", "")).strip() or None
    v = lambda x: float(x.replace(".", "").replace(",", "."))
    de = re.search(r"De\s*~\s*R\$\s*([\d.]+,\d{2})", texto)
    por = re.search(r"Por\s*\*?\s*R\$\s*([\d.]+,\d{2})", texto)
    if por: r["preco"] = v(por.group(1))
    if de: r["preco_original"] = v(de.group(1))
    f = re.search(r"https://[\w.-]*media-amazon\.com/images/\S+?\.(?:jpg|jpeg|png|webp)", texto, re.I)
    if f: r["foto_url"] = re.sub(r"\._[^/]*_\.(jpg|jpeg|png|webp)$", r".\1", f.group(0), flags=re.I)  # tamanho original
    c = re.search(r"Cupom:\s*\*?\s*([^*\n]+)", texto)
    if c and c.group(1).strip(): r["cupom"] = c.group(1).strip()
    return r


def amazon(link, texto):
    import tomllib
    tag = (tomllib.loads((PASTA / "config.toml").read_text()).get("amazon") or {}).get("tag", "").strip()
    final, corpo = link, b""
    try: final, corpo = abrir(link)          # amzn.to -> endereço completo com o código do produto
    except Exception as e: print("amazon:", e)
    if not re.search(r"/(?:dp|gp/product|gp/aw/d)/[A-Z0-9]{10}", final):
        final = onde_leva(link) or final   # link curto (amzn.to / a.co): só lê pra onde ele aponta
    m = re.search(r"/(?:dp|gp/product|gp/aw/d)/([A-Z0-9]{10})", final) or re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", link)
    if not m:
        raise RuntimeError("não achei o código do produto da Amazon")
    asin = m.group(1)
    o = {"id": f"amazon-{asin}", "loja": "amazon", "nome": nome_do_texto(texto), "preco": preco_do_texto(texto), "preco_original": None, "desconto": 0,
         "link": f"https://www.amazon.com.br/dp/{asin}" + (f"?tag={tag}" if tag else ""), "foto": None}
    if not tag: o["aviso_preco"] = "Falta sua etiqueta de afiliada da Amazon: esse link ainda não te paga comissão."
    at = do_atalho(texto)
    for k in ("nome", "preco", "cupom"):
        if at.get(k): o[k] = at[k]
    h = corpo.decode(errors="replace")
    t = re.search(r'id="productTitle"[^>]*>\s*([^<]+)', h)
    if t: o["nome"] = re.sub(r"\s+", " ", t.group(1)).strip()
    pr = re.search(r'class="a-offscreen">R\$\s?([\d.]+,\d{2})<', h)
    if pr: o["preco"] = float(pr.group(1).replace(".", "").replace(",", "."))
    de = re.search(r'a-text-price[^>]*>\s*<span class="a-offscreen">R\$\s?([\d.]+,\d{2})<', h)
    if de and o["preco"]:
        v = float(de.group(1).replace(".", "").replace(",", "."))
        if v > o["preco"]: o["preco_original"] = v; o["desconto"] = round((1 - o["preco"] / v) * 100)
    if at.get("preco_original") and o["preco"] and at["preco_original"] > o["preco"] and not o["preco_original"]:
        o["preco_original"] = at["preco_original"]; o["desconto"] = round((1 - o["preco"] / at["preco_original"]) * 100)
    im = re.search(r'"hiRes":"(https://[^"]+)"', h) or re.search(r'id="landingImage"[^>]+src="(https://[^"]+)"', h)
    if im: o["foto"] = foto(im.group(1))
    if not o["foto"] and at.get("foto_url"): o["foto"] = foto(at["foto_url"])
    print("amazon:", asin, "nome" if t else "sem nome", "preço" if pr else "sem preço", "foto" if im else "sem foto")
    return o


def tiktok(link, texto):
    """TikTok Shop: o link que ela compartilha já leva a etiqueta de afiliada dela, então fica igual."""
    o = {"id": "tiktok-" + __import__("hashlib").md5(link.encode()).hexdigest()[:12], "loja": "tiktok", "nome": nome_do_texto(texto), "preco": preco_do_texto(texto),
         "preco_original": None, "desconto": 0, "link": link, "foto": None}
    final, h = link, ""
    try:
        final, corpo = abrir(link); h = corpo.decode(errors="replace")
    except Exception as e: print("tiktok:", e)
    pid = re.search(r"/(?:product|pdp|view/product)/(?:[^/?]*/)?(\d{8,})", final) or re.search(r"product_id=(\d{8,})", final)
    if pid: o["id"] = "tiktok-" + pid.group(1)
    meta = lambda k: (re.search(r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]+)"' % k, h) or re.search(r'<meta[^>]+content="([^"]+)"[^>]+(?:property|name)="%s"' % k, h))
    t = meta("og:title")
    if t and not re.fullmatch(r"(?i)tiktok.*", t.group(1).strip()): o["nome"] = html_txt(t.group(1))
    pr = re.findall(r'"(?:sale_price|real_price|min_price|price)"\s*:\s*"?R?\$?\s*([\d.]+(?:,\d{2})?)"?', h)
    if pr and not o["preco"]:
        v = pr[0]; o["preco"] = float(v.replace(".", "").replace(",", ".")) if "," in v else float(v)
    de = re.findall(r'"(?:original_price|origin_price|market_price)"\s*:\s*"?R?\$?\s*([\d.]+(?:,\d{2})?)"?', h)
    if de and o["preco"]:
        v = de[0]; v = float(v.replace(".", "").replace(",", ".")) if "," in v else float(v)
        if v > o["preco"]: o["preco_original"] = v; o["desconto"] = round((1 - o["preco"] / v) * 100)
    im = meta("og:image")
    if im: o["foto"] = foto(html_txt(im.group(1)))
    print("tiktok: final", final[:120], "| nome" if t else "| sem nome", "| preço" if o["preco"] else "| sem preço", "| foto" if o["foto"] else "| sem foto")
    print("tiktok: texto recebido:", texto[:300].replace("\n", " / "))
    return o


def html_txt(t):
    import html
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def main():
    texto = " ".join(sys.argv[1:]).strip()
    links = [u for u in re.findall(r"https?://\S+", texto) if not re.search(r"media-amazon\.com|chat\.whatsapp\.com", u, re.I)]
    link = (links or [""])[0].rstrip(").,!*")
    if not link:
        sys.exit("nenhum link no que foi compartilhado")
    if re.search(r"shopee|shope\.ee", link, re.I):
        o = shopee(link, texto)
    elif re.search(r"mercadoli[vb]re|meli\.la|mlb", link, re.I):
        o = mercadolivre(link, texto)
    elif re.search(r"amazon\.|amzn\.", link, re.I):
        o = amazon(link, texto)
    elif re.search(r"tiktok\.com", link, re.I):
        o = tiktok(link, texto)
    else:
        o = {"id": "link-" + str(abs(hash(link)))[:12], "loja": "outra", "nome": nome_do_texto(texto), "preco": preco_do_texto(texto), "link": link, "foto": None}
    agora = datetime.now(timezone.utc).isoformat()
    o.update({"origem": "compartilhado", "criado_em": agora, "atualizado_em": agora, "pontos": 9999})
    print(json.dumps({k: (v[:60] if isinstance(v, str) else v) for k, v in o.items()}, ensure_ascii=False))
    lista = json.loads(ARQ.read_text()) if ARQ.exists() else []
    lista = [x for x in lista if x["id"] != o["id"]] + [o]
    lista = lista[-30:]
    ARQ.write_text(json.dumps(lista, ensure_ascii=False))
    rodada = int(os.environ.get("RODADA") or 0)
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / "pedidos.js").write_text("window.LELLA_PEDIDOS = " + json.dumps({"rodada": rodada, "pedidos": lista}, ensure_ascii=False).replace("</", "<\\/") + ";\n")
    (SAIDA / "package.json").write_text(json.dumps({"name": "lella-pedidos", "version": f"1.0.{rodada}",
        "description": "Produtos compartilhados pela Lella Beauty (gerado automaticamente)", "files": ["pedidos.js"], "license": "UNLICENSED"}, indent=2))


if __name__ == "__main__":
    main()
