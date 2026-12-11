"""Filtros de credibilidade e ranking dos produtos."""
import math
import unicodedata


def _normalizar(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt.lower())
    return "".join(c for c in txt if not unicodedata.combining(c))


def marca_do_produto(p, marcas: list[str]) -> str | None:
    nome = _normalizar(p.nome)
    for m in marcas:
        if _normalizar(m) in nome:
            return m
    return None


def eh_perfume(p) -> bool:
    n = _normalizar(p.nome)
    return any(t in n for t in ("perfume", "eau de parfum", "eau de toilette", "deo parfum", "colonia", "body splash", "parfum"))


def motivo_reprovacao(p, cfg, historico) -> str | None:
    """Retorna o motivo se o produto for reprovado, ou None se aprovado."""
    c = cfg["credibilidade"]
    b = cfg["busca"]
    nome = _normalizar(p.nome)

    if c["somente_lojas_com_selo"] and not p.selo:
        return "loja sem selo oficial"
    if p.loja == "mercadolivre" and p.selo and p.selo.startswith("MercadoLíder"):
        nivel = p.extras.get("nivel_mercadolider", "")
        if nivel not in c["mercado_livre"]["mercadolider_aceitos"]:
            return f"MercadoLíder {nivel} abaixo do exigido"
    if p.nota < c["nota_minima"]:
        return f"nota {p.nota} baixa"
    minimo = c["vendas_minimas"]
    if eh_perfume(p) and "perfume" in c:
        cp = c["perfume"]
        if p.selo in ("Shopee Mall", "Loja Oficial"):
            minimo = cp["vendas_minimas_loja_oficial"]
        else:
            minimo = cp["vendas_minimas_indicado"]
            if p.nota < cp["nota_minima_indicado"]:
                return f"perfume com nota {p.nota} (precisa {cp['nota_minima_indicado']})"
    if p.vendas < minimo:
        return f"só {p.vendas} vendas"
    barato = "esmalte" in nome or any(t in f" {nome} " for t in ("brinco", " anel ", "pulseira", " colar ", "choker", "bijuteria"))
    minimo_preco = 6.0 if barato else c["preco_minimo"]   # esmalte e bijuteria avulsos custam menos de R$ 15
    if not (minimo_preco <= p.preco <= c["preco_maximo"]):
        return "preço fora da faixa"
    if p.desconto_pct < c["desconto_minimo"]:
        return f"desconto de {p.desconto_pct}% baixo"
    if any(_normalizar(x) in nome for x in b["palavras_proibidas"]):
        return "palavra proibida (réplica/contratipo etc.)"
    if b["somente_marcas_favoritas"] and not marca_do_produto(p, b["marcas_favoritas"]):
        return "fora das marcas favoritas"

    # Promoção falsa: o preço de hoje está mais caro do que já esteve nos últimos 30 dias
    # (a loja subiu o preço e anuncia "desconto" em cima dele)
    menor = historico.menor_preco_30d_bruto(p)
    if menor and p.preco > menor * 1.10:
        return f"preço subiu (já esteve R$ {menor:.2f} nos últimos 30 dias)"

    if historico.postado_recentemente(p, cfg["geral"]["dias_sem_repetir"]):
        return "já postado recentemente"
    return None


def pontuar(p, cfg) -> float:
    """Quanto maior, melhor. Mistura vendas, nota, desconto, marca e selo."""
    pts = math.log10(max(p.vendas, 1)) * 10       # 1.000 vendas = 30 pts, 10.000 = 40
    pts += (p.nota - 4.5) * 40                     # 4.9 = +16
    pts += min(p.desconto_pct, 70) * 0.5           # 40% = +20
    pts += min(p.comissao_pct, 20) * 0.5
    if marca_do_produto(p, cfg["busca"]["marcas_favoritas"]):
        pts += 15
    if p.selo in ("Shopee Mall", "Loja Oficial", "Vendido pela Amazon"):
        pts += 10
    return pts


def selecionar(produtos, cfg, historico, verboso=False):
    vistos, aprovados = set(), []
    for p in produtos:
        chave = (p.loja, p.id)
        if chave in vistos:
            continue
        vistos.add(chave)
        motivo = motivo_reprovacao(p, cfg, historico)
        if motivo:
            if verboso:
                print(f"  ✗ {p.nome[:60]:60} — {motivo}")
            continue
        aprovados.append(p)
    aprovados.sort(key=lambda p: pontuar(p, cfg), reverse=True)

    # Variedade: no máximo 2 produtos da mesma marca por rodada
    escolhidos, por_marca = [], {}
    for p in aprovados:
        m = marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) or p.id
        if por_marca.get(m, 0) >= 2:
            continue
        por_marca[m] = por_marca.get(m, 0) + 1
        escolhidos.append(p)
        if len(escolhidos) >= cfg["geral"]["posts_por_rodada"]:
            break
    return escolhidos, len(vistos)
