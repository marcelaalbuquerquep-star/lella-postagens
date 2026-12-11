"""Confere o preço dos produtos do Mercado Livre nas páginas das LOJAS OFICIAIS (públicas).

Grava precos_ml.json (usado pela fila do WhatsApp/Telegram) e precos_ml.js (o painel lê
e atualiza o preço das abas Aprovados e Revisar). Produto que não aparece na vitrine da loja
oficial fica com o último preço conferido (não dá pra saber o preço dele daqui).
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lojas import ml_site

PASTA = Path(__file__).parent
ARQ = PASTA / "precos_ml.json"


def conferir_shopee(precos: dict, agora) -> int:
    """Shopee: confere pela API o preço de cada produto da Shopee que está nos Aprovados ou foi compartilhado."""
    try:
        itens = json.loads((PASTA / "fila_telegram" / "_atual.json").read_text()).get("itens", {})
        from lojas import shopee
    except Exception as e:
        print("Shopee:", e); return 0
    try:   # e os que ela compartilhou pelo celular (mesmo antes de aprovar)
        itens = list(itens) + [x["id"] for x in json.loads((PASTA / "pedidos.json").read_text()) if x.get("id")]
    except Exception as e:
        print("pedidos.json:", e)
    ids = list(dict.fromkeys(k for k in itens if k.startswith("shopee-") and k[7:].isdigit()))
    n = 0
    for pid in ids:
        try:
            q = "{ productOfferV2(itemId: %s, limit: 1) { nodes { priceMin } } }" % int(pid[7:])
            nos = shopee._chamar({"query": q}, tentativas=2)["productOfferV2"]["nodes"]
        except Exception as e:
            print(f"  Shopee não respondeu {pid}: {str(e)[:60]}"); continue
        if nos and nos[0].get("priceMin"):
            precos[pid] = {"preco": round(float(nos[0]["priceMin"]), 2), "preco_original": None,
                           "conferido_em": agora.isoformat()}
            n += 1
    return n


def conferir_ml_compartilhados(precos: dict, agora) -> int:
    """Mercado Livre de vendedor comum (Mercado Líder etc.) que ela compartilhou: o link de afiliada (meli.la)
    abre a página de divulgação dela, que mostra o preço atual. Não precisa de chave nenhuma."""
    try:
        pedidos = json.loads((PASTA / "pedidos.json").read_text())
        import pedido
        pedido.foto = lambda *a, **k: None   # aqui só interessa o preço
    except Exception as e:
        print("compartilhados ML:", e); return 0
    n = 0
    for x in pedidos:
        pid, link = str(x.get("id") or ""), str(x.get("link") or "")
        if not pid.startswith("mercadolivre-") or "meli.la" not in link:
            continue
        if precos.get(pid, {}).get("conferido_em") == agora.isoformat():
            continue   # já conferido na loja oficial agora
        try:
            o = pedido.ml_social(link)
        except Exception as e:
            print(f"  ML {pid}: {str(e)[:60]}"); continue
        if o and o.get("id") == pid and o.get("preco"):
            precos[pid] = {"preco": round(float(o["preco"]), 2), "preco_original": o.get("preco_original"),
                           "conferido_em": agora.isoformat()}
            n += 1
    return n


def main():
    agora = datetime.now(timezone.utc)
    try:
        antes = json.loads(ARQ.read_text()).get("precos", {})
    except Exception:
        antes = {}
    limite = (agora - timedelta(days=3)).isoformat()
    precos = {k: v for k, v in antes.items() if v.get("conferido_em", "") >= limite}
    lidos = ml_site.buscar(None)
    for p in lidos:
        if p.preco:
            precos[f"mercadolivre-{p.id}"] = {"preco": p.preco, "preco_original": p.preco_original,
                                             "conferido_em": agora.isoformat()}
    shopee_n = conferir_shopee(precos, agora)
    ml_comp = conferir_ml_compartilhados(precos, agora)
    print(f"Mercado Livre compartilhados (link de afiliada): {ml_comp} preços conferidos")
    dados = {"em": agora.isoformat(), "precos": precos}
    ARQ.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")))
    (PASTA / "precos_ml.js").write_text("window.LELLA_PRECOS_ML=" + json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
                                        .replace("<", "\\u003c") + ";\n")
    print(f"Shopee: {shopee_n} preços conferidos (Aprovados + compartilhados)")
    print(f"Mercado Livre: {len(lidos)} produtos lidos nas lojas oficiais; {len(precos)} preços guardados (últimos 3 dias)")
    try:   # mais vendidos por categoria (Shopee pela API, ML pelas lojas oficiais já lidas)
        import maisvendidos
        maisvendidos.gravar(maisvendidos.shopee(), maisvendidos.mercadolivre(lidos) if lidos else None)
    except Exception as e:
        print("mais vendidos:", e)
    if not lidos and not shopee_n:
        raise SystemExit("Nenhuma loja oficial abriu agora")


if __name__ == "__main__":
    main()
