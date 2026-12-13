import json
from lojas import shopee
for q in ["{ productOfferV2(itemId: 23892413591, limit: 1) { nodes { itemId shopId shopName productName priceMin priceMax price priceDiscountRate sales periodStartTime periodEndTime } } }",
          '{ productOfferV2(keyword: "Chapinha Taiff PTC Action 180", limit: 8) { nodes { itemId shopName productName priceMin priceMax price priceDiscountRate sales } } }']:
    try: print(json.dumps(shopee._chamar({"query": q}, tentativas=3), ensure_ascii=False, indent=1))
    except Exception as e: print("ERRO", e)
