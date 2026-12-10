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
    dados = {"em": agora.isoformat(), "precos": precos}
    ARQ.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")))
    (PASTA / "precos_ml.js").write_text("window.LELLA_PRECOS_ML=" + json.dumps(dados, ensure_ascii=False, separators=(",", ":"))
                                        .replace("<", "\\u003c") + ";\n")
    print(f"Mercado Livre: {len(lidos)} produtos lidos nas lojas oficiais; {len(precos)} preços guardados (últimos 3 dias)")
    try:   # mais vendidos por categoria (Shopee pela API, ML pelas lojas oficiais já lidas)
        import maisvendidos
        maisvendidos.gravar(maisvendidos.shopee(), maisvendidos.mercadolivre(lidos) if lidos else None)
    except Exception as e:
        print("mais vendidos:", e)
    if not lidos:
        raise SystemExit("Nenhuma loja oficial abriu agora")


if __name__ == "__main__":
    main()
