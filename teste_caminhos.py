"""Teste: quais endereços do Mercado Livre deixam conferir o preço de UM produto (sem bloqueio)."""
import re, urllib.request, urllib.parse, json
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CASOS = [("4325928398", "corretivo maybelline instant age rewind", "maybelline"),
         ("5650624654", "kit 3 lip oil mantecorp", "mantecorp"),
         ("4706603480", "kerastase resistance ciment thermique", "kerastase"),
         ("1933254928", "perfume rabanne olympea", "rabanne")]
def abrir(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9", "Accept": "text/html,application/json"}), timeout=30)
        return r.status, r.url, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, u, ""
    except Exception as e:
        return 0, u, str(e)[:80]
for mid, nome, loja in CASOS:
    q = urllib.parse.quote(nome.replace(" ", "-"))
    urls = {
        "produto": f"https://produto.mercadolivre.com.br/MLB-{mid}",
        "lista_nome": f"https://lista.mercadolivre.com.br/{q}",
        "lista_loja_nome": f"https://lista.mercadolivre.com.br/{q}_Loja_{loja}",
        "loja_pag2": f"https://lista.mercadolivre.com.br/_Loja_{loja}_Desde_49_NoIndex_True",
        "api_items": f"https://api.mercadolibre.com/items?ids=MLB{mid}",
    }
    for k, u in urls.items():
        st, fim, h = abrir(u)
        achou = f"MLB{mid}" in h or f"MLB-{mid}" in h
        bloq = "account-verification" in fim or "suspicious" in h[:5000].lower()
        i = max(h.find(f"MLB{mid}"), h.find(f"MLB-{mid}"))
        preco = re.search(r'aria-label="Agora: ([^"]+)"', h[i:i+8000]) if i >= 0 else None
        print(f"{mid} {k:16} status={st} bloqueio={bloq} achou_produto={achou} preco={preco.group(1) if preco else '-'} tam={len(h)} fim={fim[:70]}")
