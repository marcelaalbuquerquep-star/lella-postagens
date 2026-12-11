"""Teste: o robô consegue ler páginas do ML com vendedores comuns (Mercado Líder)?"""
import re, urllib.request, sys
sys.path.insert(0, ".")
from lojas.ml_site import UA
URLS = ["https://www.mercadolivre.com.br/ofertas",
        "https://www.mercadolivre.com.br/ofertas?category=MLB1246",
        "https://lista.mercadolivre.com.br/beleza-cuidado-pessoal/_Deal_ofertas",
        "https://lista.mercadolivre.com.br/hidratante-labial",
        "https://www.mercadolivre.com.br/mais-vendidos/MLB1246"]
for u in URLS:
    try:
        req = urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=30) as r:
            final, h = r.url, r.read().decode(errors="replace")
        cards = h.count("poly-card__portada") + h.count("poly-card")
        precos = len(re.findall(r'aria-label="Agora: ', h))
        lider = len(re.findall(r"(?i)mercadol[ií]der", h))
        print(f"{u}\n  -> {final[:90]} | {len(h)} bytes | cards {cards} | preços {precos} | 'MercadoLíder' {lider} | verificação: {'account-verification' in final}")
    except Exception as e:
        print(f"{u}\n  -> ERRO {str(e)[:100]}")
