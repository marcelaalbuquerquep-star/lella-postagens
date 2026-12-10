"""Sonda: lê a página de mais vendidos do Mercado Livre (Beleza) e lista subcategorias."""
import re, html, urllib.request
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def abrir(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR"}), timeout=30)
    return r.url, r.read().decode(errors="replace")
for u in ["https://www.mercadolivre.com.br/mais-vendidos/MLB1246"]:
    f, h = abrir(u)
    print(f, len(h), h.count("poly-card"), h.count("poly-card__portada"))
    links = dict.fromkeys(re.findall(r'href="(https://www\.mercadolivre\.com\.br/mais-vendidos/MLB\d+)"[^>]*>\s*(?:<[^>]+>\s*)*([^<]{2,60})<', h))
    for l in list(links)[:80]: print(l)
    i = h.find("poly-card"); print(re.sub(r"\s+", " ", h[i:i+1500]))
