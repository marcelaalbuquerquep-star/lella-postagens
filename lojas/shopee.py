"""Busca ofertas na API oficial de afiliados da Shopee Brasil.

Credenciais (variáveis de ambiente):
  SHOPEE_APP_ID, SHOPEE_SECRET  -> painel de afiliados > Open API
"""
import hashlib
import json
import os
import time
import urllib.request

from . import Produto

URL = "https://open-api.affiliate.shopee.com.br/graphql"

# Tipos de loja da Shopee
SELOS = {1: "Shopee Mall", 2: "Indicado pela Shopee", 4: "Indicado pela Shopee Plus"}

QUERY = """
query ($keyword: String, $page: Int, $limit: Int, $sortType: Int) {
  productOfferV2(keyword: $keyword, page: $page, limit: $limit, sortType: $sortType) {
    nodes {
      itemId productName priceMin priceMax priceDiscountRate sales ratingStar
      imageUrl shopName shopType commissionRate offerLink
    }
    pageInfo { hasNextPage }
  }
}
"""

ORDENAR_POR_VENDAS = 2


def _chamar(payload: dict, tentativas: int = 5) -> dict:
    """Chama a API; repete quando a Shopee responde 'System Error' (10000) ou limite (10030)."""
    for i in range(tentativas):
        try:
            return _chamar_uma_vez(payload)
        except RuntimeError as e:
            if i == tentativas - 1 or not any(c in str(e) for c in ("10000", "10030")):
                raise
            time.sleep(2 + i * 2)


def _chamar_uma_vez(payload: dict) -> dict:
    app_id = os.environ["SHOPEE_APP_ID"]
    secret = os.environ["SHOPEE_SECRET"]
    corpo = json.dumps(payload, separators=(",", ":"))
    ts = str(int(time.time()))
    assinatura = hashlib.sha256((app_id + ts + corpo + secret).encode()).hexdigest()
    req = urllib.request.Request(
        URL,
        data=corpo.encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"SHA256 Credential={app_id}, Timestamp={ts}, Signature={assinatura}",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    if resp.get("errors"):
        raise RuntimeError(f"Shopee respondeu com erro: {resp['errors']}")
    return resp["data"]


def varia_preco(n: dict) -> bool:
    """Anúncio com opções de preços diferentes (ex.: 1 sérum ou o kit com 2): o priceMin é o da opção mais barata,
    mas o nome e a foto mostram o kit. Esse não dá pra postar sem enganar."""
    try:
        return float(n.get("priceMax") or 0) > float(n["priceMin"]) * 1.15
    except (KeyError, TypeError, ValueError):
        return False


def _promo(nome: str) -> str:
    try:
        from legenda import promo_extra
        return promo_extra(nome)
    except Exception:
        return ""


def _converter(n: dict) -> Produto:
    preco = float(n["priceMin"])
    desc = int(n.get("priceDiscountRate") or 0)
    original = round(preco / (1 - desc / 100), 2) if 0 < desc < 100 else None
    shop_type = n.get("shopType")
    tipos = shop_type if isinstance(shop_type, list) else [shop_type]
    selo = next((SELOS[t] for t in tipos if t in SELOS), None)
    return Produto(
        loja="shopee",
        id=str(n["itemId"]),
        nome=n["productName"],
        preco=preco,
        preco_original=original,
        nota=float(n.get("ratingStar") or 0),
        vendas=int(n.get("sales") or 0),
        imagem=n["imageUrl"],
        link_afiliado=n["offerLink"],
        loja_nome=n.get("shopName") or "",
        selo=selo,
        comissao_pct=float(n.get("commissionRate") or 0) * 100,
        extras={"promo_extra": _promo(n["productName"]), "varia_preco": varia_preco(n)},
    )


def buscar(palavras_chave: list[str], por_palavra: int = 50) -> list[Produto]:
    produtos = []
    for palavra in palavras_chave:
        try:
            dados = _chamar({
                "query": QUERY,
                "variables": {"keyword": palavra, "page": 1, "limit": por_palavra,
                              "sortType": ORDENAR_POR_VENDAS},
            }, tentativas=7)
        except RuntimeError as e:
            print(f"  ⚠️  Shopee instável em '{palavra}', pulei esta busca ({str(e)[:60]})")
            continue
        for n in dados["productOfferV2"]["nodes"]:
            try:
                produtos.append(_converter(n))
            except (KeyError, ValueError, TypeError):
                continue
        time.sleep(1)  # respeita o limite de requisições
    return produtos


def credenciais_ok() -> bool:
    return bool(os.environ.get("SHOPEE_APP_ID") and os.environ.get("SHOPEE_SECRET"))
