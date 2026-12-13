import re, urllib.request, time
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
alvo = set(open("ids82.txt").read().split())
def abrir(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html"}), timeout=30)
        return r.url, r.read().decode(errors="replace")
    except Exception as e:
        return "erro " + str(e)[:60], ""
achados, todos = set(), set()
for base in ["https://www.mercadolivre.com.br/ofertas?category=MLB1246", "https://www.mercadolivre.com.br/ofertas?container_id=MLB779362-1&category=MLB1246", "https://www.mercadolivre.com.br/ofertas"]:
    for pg in range(1, 21):
        u = base + ("&" if "?" in base else "?") + f"page={pg}"
        fim, h = abrir(u)
        ids = set(x.replace("-", "") for x in re.findall(r"MLB-?(\d{9,11})", h))
        cards = h.count("poly-card__portada") or h.count("poly-card")
        novos = ids & alvo
        achados |= novos; todos |= ids
        print(u[30:110], "->", fim[:60], "| tam", len(h), "| cards", cards, "| ids", len(ids), "| dos 82:", len(novos), "| bloq" if "account-verification" in fim else "")
        if not cards or "account-verification" in fim: break
        time.sleep(1)
print("TOTAL ids distintos:", len(todos), "| dos 82 achados:", len(achados))
