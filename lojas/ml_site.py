"""Mercado Livre: lê as vitrines das LOJAS OFICIAIS (mercadolivre.com.br/loja/<marca>).

A API de busca do Mercado Livre é fechada para aplicações novas, mas a página pública
de cada loja oficial lista os produtos com preço, preço "Antes" (o riscado que o próprio
Mercado Livre mostra), % OFF, nota e número de avaliações.
"""
import html
import re
import time
import urllib.parse
import urllib.request

from . import Produto

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

# endereço da loja -> marca (lojas que não existirem são puladas sozinhas)
LOJAS = {
    # perfumaria
    "carolina-herrera": "Carolina Herrera", "lancome": "Lancôme", "rabanne": "Rabanne", "jean-paul-gaultier": "Jean Paul Gaultier",
    "armani-beauty": "Giorgio Armani", "azzaro": "Azzaro", "mugler": "Mugler", "calvin-klein": "Calvin Klein",
    "hugo-boss": "Hugo Boss", "lattafa": "Lattafa", "afnan": "Afnan", "armaf": "Armaf", "mahogany": "Mahogany",
    "playboy": "Playboy",
    # varejistas oficiais de beleza (várias marcas)
    "beleza-na-web": "Beleza na Web", "epoca-cosmeticos": "Época Cosméticos",
    # nacionais
    "natura": "Natura", "o-boticario": "O Boticário", "eudora": "Eudora", "granado": "Granado", "jequiti": "Jequiti",
    "avon": "Avon", "quem-disse-berenice": "Quem Disse, Berenice?",
    # make
    "bruna-tavares": "Bruna Tavares", "mari-maria-makeup": "Mari Maria", "ruby-rose": "Ruby Rose", "maybelline": "Maybelline",
    "too-faced": "Too Faced", "mac-cosmetics": "MAC", "oceane": "Océane", "loreal-paris": "L'Oréal Paris",
    # skincare
    "la-roche-posay": "La Roche-Posay", "cerave": "CeraVe", "vichy": "Vichy", "eucerin": "Eucerin", "neutrogena": "Neutrogena",
    "bioderma": "Bioderma", "isdin": "ISDIN", "principia": "Principia", "sallve": "Sallve", "skin1004": "Skin1004",
    "simple-organic": "Simple Organic", "adcos": "Adcos", "garnier": "Garnier", "nivea": "Nivea", "dove": "Dove",
    # cabelo
    "kerastase": "Kérastase", "wella": "Wella", "truss": "Truss", "lola-from-rio": "Lola Cosmetics", "joico": "Joico",
    "redken": "Redken", "forever-liss": "Forever Liss", "haskell": "Haskell", "inoar": "Inoar", "salon-line": "Salon Line",
    "kerasys": "Kerasys", "pantene": "Pantene", "amend": "Amend", "tresemme": "TRESemmé",
}
MULTIMARCAS = {"beleza-na-web", "epoca-cosmeticos"}

# make chique e mais nacionais
LOJAS.update({"clinique": "Clinique", "estee-lauder": "Estée Lauder"})
# aparelhos de cabelo: nessas lojas só entram secador, escova secadora, chapinha, babyliss etc.
APARELHOS = {"taiff": "Taiff", "gama-italy": "Gama Italy", "philco": "Philco", "britania": "Britânia", "lizze": "Lizze",
             "wahl": "Wahl", "babyliss-pro": "Babyliss Pro", "cadence": "Cadence", "arno": "Arno", "parlux": "Parlux",
             "mq-professional": "MQ Professional", "polishop": "Polishop", "dyson": "Dyson"}
APARELHOS.update({"philips-walita": "Philips Walita"})
LOJAS.update(APARELHOS)
# mais marcas (lojas oficiais que existem no ML)
LOJAS.update({"dermage": "Dermage", "keune": "Keune", "cadiveu": "Cadiveu", "sebastian": "Sebastian Professional", "lowell": "Lowell",
              "catharine-hill": "Catharine Hill", "fran-by-franciny-ehlke": "Fran by Franciny Ehlke", "dailus": "Dailus", "hinode": "Hinode"})
# mais skincare
LOJAS.update({"eau-thermale-avene": "Avène", "cetaphil": "Cetaphil", "mantecorp": "Mantecorp", "nupill": "Nupill", "hidrabene": "Hidrabene",
              "biore": "Bioré", "raavi": "Raavi", "ada-tina": "Ada Tina", "creamy-skincare": "Creamy"})
# casa: cozinha e cama, mesa e banho
LOJAS.update({"tramontina": "Tramontina", "oster": "Oster", "brinox": "Brinox", "electrolux": "Electrolux", "mondial": "Mondial",
              "buddemeyer": "Buddemeyer", "santista": "Santista", "altenburg": "Altenburg", "karsten": "Karsten"})
# lojas de moda: só entram perfumes
SO_PERFUME = {"tommy-hilfiger": "Tommy Hilfiger", "lacoste": "Lacoste", "shakira": "Shakira"}
LOJAS.update(SO_PERFUME)
E_PERFUME = re.compile(r"(?i)perfume|eau de|parfum|col[oô]nia|body splash|desodorante|\bedt\b|\bedp\b")
E_APARELHO = re.compile(r"(?i)secador|escova (secadora|rotativa|alisadora|modeladora)|chapinha|prancha|alisador|babyliss|modelador|cachos|difusor|air ?wrap|supersonic|airstrait")



def ler_cupom(bloco: str) -> tuple[str, float | None]:
    """Cupom que a loja mostra no produto: '15% OFF', 'R$ 15 OFF' ou 'R$ 204,90 com cupom'."""
    i = bloco.find("poly-coupons")
    if i < 0:
        return "", None
    t = html.unescape(re.sub(r"<[^>]+>", "", bloco[i:i + 1500]))
    t = re.sub(r"\s+", " ", t)
    off = re.search(r"((?:R\$ ?[\d.,]+)|(?:\d+ ?%)) ?OFF", t, re.I)
    com = re.search(r"R\$ ?([\d.]+)(?: ?, ?(\d{2}))? ?com cupom", t, re.I)
    preco = None
    if com:
        try:
            preco = float(com.group(1).replace(".", "") + "." + (com.group(2) or "00"))
        except ValueError:
            preco = None
    return ((off.group(1).replace(" %", "%") + " OFF") if off else ""), preco

def _abrir(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9",
                                               "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=30) as r:
        if "account-verification" in r.url:
            raise RuntimeError("Mercado Livre pediu verificação (bloqueio temporário)")
        if "/loja/" not in r.url:   # loja inexistente redireciona pra lista geral
            return ""
        return r.read().decode(errors="replace")


def _valor(rotulo: str) -> float | None:
    """'Antes: 72 reais com 90 centavos' -> 72.9"""
    m = re.search(r"([\d.]+) reais?(?: com (\d+) centavos?)?", rotulo)
    if not m:
        return None
    return int(m.group(1).replace(".", "")) + int(m.group(2) or 0) / 100


def link_curto(url: str, item_id: str | None = None) -> str:
    """Link curto do anúncio: https://produto.mercadolivre.com.br/MLB-123 (sem o nome enorme do produto)."""
    import re as _re
    m = None if item_id else (_re.search(r"item_id(?:%3A|:)MLB-?(\d+)", url) or _re.search(r"wid=MLB-?(\d+)", url))
    num = item_id.replace("MLB", "").replace("-", "") if item_id else (m.group(1) if m else None)
    if not num and "/p/" not in url:
        m = _re.search(r"MLB-?(\d+)", url); num = m.group(1) if m else None
    return f"https://produto.mercadolivre.com.br/MLB-{num}" if num else url.split("#")[0].split("?")[0]


def com_afiliado(url: str, parametros: dict | None, item_id: str | None = None) -> str:
    """Link curto do anúncio + marcação de afiliada (matt_word/matt_tool)."""
    base = link_curto(url, item_id)
    return base + ("?" + urllib.parse.urlencode(parametros) if parametros else "")


def frete_gratis(bloco: str) -> bool:
    """Frete grátis de verdade: não conta o 'frete grátis na primeira compra' nem 'acima de R$ X'."""
    i = bloco.find("Frete grátis")
    if i < 0:
        return False
    perto = re.sub(r"<[^>]+>", " ", bloco[i:i + 600]).lower()
    return not any(x in perto for x in ("primeira compra", "acima de", "a partir de"))


def _cat(nome: str) -> str:
    try:
        from legenda import categoria
        return categoria(html.unescape(nome))
    except Exception:
        return "geral"


def _promo_card(bloco: str) -> str:
    """Promoção que o card mostra ("Leve 2 e aproveite 20% de desconto", "2ª unidade com 50% OFF")."""
    try:
        from legenda import promo_extra
        return promo_extra(html.unescape(re.sub(r"<[^>]+>", " ", bloco[:6000])))
    except Exception:
        return ""


# produtos do Supermercado do Mercado Livre ("Enviado por FULL Super"): a vitrine da loja mostra o preço do
# supermercado, que só vale comprando pelo mercado; na página do produto o preço é outro (bem maior)
SUPER = set()


def ler_loja(slug: str, marca: str, afiliado: dict | None = None) -> list[Produto]:
    pagina = _abrir(f"https://www.mercadolivre.com.br/loja/{slug}")
    produtos, vistos = [], set()
    so_aparelho = slug in APARELHOS
    for bloco in pagina.split('poly-card__portada')[1:]:   # um pedaço por produto (começa na foto)
        t = re.search(r'<a href="([^"]+)"[^>]*class="poly-component__title"[^>]*>([^<]+)<', bloco)
        agora = re.search(r'aria-label="Agora: ([^"]+)"', bloco)
        if not t or not agora:
            continue
        if so_aparelho and not E_APARELHO.search(t.group(2)) and _cat(t.group(2)) not in ("cozinha", "casa"):
            continue
        if slug in SO_PERFUME and not E_PERFUME.search(t.group(2)):
            continue
        link = html.unescape(t.group(1))
        mid = (re.search(r"wid=(MLB\d+)", link) or re.search(r"item_id%3A(MLB\d+)", link)
               or re.search(r"(MLB-?\d+)", link))
        if not mid:
            continue
        pid = mid.group(1).replace("-", "")
        if pid in vistos:
            continue
        vistos.add(pid)
        if "full_super" in bloco or "FULL Super" in bloco:
            SUPER.add(pid)
            continue
        antes = re.search(r'aria-label="Antes: ([^"]+)"', bloco)
        nota = re.search(r'poly-reviews__rating"[^>]*>([\d.]+)<', bloco)
        aval = re.search(r'poly-reviews__total"[^>]*>\(([\d.]+)\)<', bloco)
        img = re.search(r'class="poly-component__picture"[^>]*?(?:data-src|src)="(https://[^"]+)"', bloco)
        cupom_produto, cupom_preco = ler_cupom(bloco)
        destaque = re.search(r'poly-component__highlight"[^>]*>(?:<svg.*?</svg>)?\s*([^<]+)<', bloco)
        preco = _valor(agora.group(1))
        produtos.append(Produto(
            loja="mercadolivre", id=pid, nome=html.unescape(t.group(2)).strip(), preco=preco,
            preco_original=_valor(antes.group(1)) if antes else None,
            nota=float(nota.group(1)) if nota else 0.0,
            vendas=int(aval.group(1).replace(".", "")) if aval else 0,   # aqui = nº de avaliações
            imagem=img.group(1) if img else "",
            link_afiliado=com_afiliado(link, afiliado, pid), loja_nome=f"Loja oficial {marca}", selo="Loja Oficial",
            extras={"marca": marca, "multimarcas": slug in MULTIMARCAS, "avaliacoes": int(aval.group(1).replace(".", "")) if aval else 0,
                    "destaque": destaque.group(1).strip() if destaque else "", "frete_gratis": frete_gratis(bloco), "cupom_produto": cupom_produto, "cupom_preco": cupom_preco, "promo_extra": _promo_card(bloco),
                    "link_limpo": link.split("#")[0]},
        ))
    return produtos


def buscar(afiliado: dict | None = None, lojas: dict | None = None) -> list[Produto]:
    todos = []
    for slug, marca in (lojas or LOJAS).items():
        try:
            achados = ler_loja(slug, marca, afiliado)
        except Exception as e:
            print(f"  ⚠️  ML loja {slug}: {str(e)[:60]}")
            achados = []
        if achados:
            print(f"  ML loja oficial {marca}: {len(achados)} produtos")
        todos += achados
        time.sleep(1.2)
    return todos
