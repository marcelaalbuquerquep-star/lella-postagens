from lojas import shopee
for i in [23897552514, 13969435739]:
    q = "{ productOfferV2(itemId: %s, limit: 1) { nodes { itemId productName price priceMin priceMax priceDiscountRate shopName } } }" % i
    try:
        print(shopee._chamar({"query": q}, tentativas=3)["productOfferV2"]["nodes"])
    except Exception as e:
        print(i, "erro", str(e)[:200])
