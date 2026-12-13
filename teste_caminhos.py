"""Teste: a vitrine da loja oficial tem mais páginas que o robô consegue ler?"""
import re, urllib.request, html
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
def abrir(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}), timeout=30)
        return r.url, r.read().decode(errors="replace")
    except Exception as e:
        return u, ""
for slug in ["maybelline", "kerastase"]:
    fim, h = abrir(f"https://www.mercadolivre.com.br/loja/{slug}")
    n = h.count("poly-card__portada")
    ids = set(re.findall(r"MLB-?(\d{8,})", h))
    print(slug, "vitrine:", n, "cards", len(ids), "ids", "bloq" if "account-verification" in fim else "")
    links = set(html.unescape(x) for x in re.findall(r'href="([^"]*(?:Desde|page=|pagina|_Loja_|/lista|ver-todos|ver todos)[^"]*)"', h, re.I))
    for l in list(links)[:12]: print("   link:", l[:160])
    for extra in [f"https://www.mercadolivre.com.br/loja/{slug}?page=2", f"https://www.mercadolivre.com.br/loja/{slug}/_Desde_49",
                  f"https://www.mercadolivre.com.br/loja/{slug}/lista", f"https://www.mercadolivre.com.br/loja/{slug}/ofertas"]:
        f2, h2 = abrir(extra)
        ids2 = set(re.findall(r"MLB-?(\d{8,})", h2))
        print("  ", extra[38:], "->", f2[:70], "cards", h2.count("poly-card__portada"), "novos ids", len(ids2 - ids), "bloq" if "account-verification" in f2 else "")
