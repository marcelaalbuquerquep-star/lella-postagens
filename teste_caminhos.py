import re, urllib.request
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
def abrir(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}), timeout=30)
        return r.url, r.read().decode(errors="replace")
    except Exception as e:
        return "erro " + str(e)[:60], ""
for mid in ["5650624654", "4325928398"]:
    for u in [f"https://www.mercadolivre.com.br/social/poma2915290?item_id=MLB{mid}",
              f"https://www.mercadolivre.com.br/social/poma2915290?matt_word=lellabeauty&matt_tool=16443474&forceInApp=true&id=MLB{mid}",
              f"https://www.mercadolivre.com.br/social/poma2915290",
              f"https://www.mercadolivre.com.br/MLB-{mid}",
              f"https://www.mercadolivre.com.br/p/MLB{mid}",
              f"https://www.mercadolivre.com.br/up/MLBU{mid}",
              f"https://www.mercadolivre.com.br/afiliados/linkbuilder"]:
        fim, h = abrir(u)
        i = h.find(f"MLB{mid}")
        cards = re.findall(r'"polycards":\[\{"unique_id":"[^"]*","metadata":\{"id":"(MLB\d+)"', h)
        p = re.search(r'aria-label="Agora: ([^"]+)"', h[i:i+20000]) if i >= 0 else None
        print(mid, u[26:100], "->", fim[:90], "| tam", len(h), "| achou", i >= 0, "| 1º card", cards[:1], "| preço", p.group(1) if p else "-", "| bloq" if "account-verification" in fim else "")
