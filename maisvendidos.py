"""Mais vendidos de cada categoria, direto das lojas (não só o que está no painel).

Shopee: busca oficial da API de afiliados, ordenada por vendas (número de vendidos da Shopee).
Mercado Livre: a página "mais vendidos" do ML bloqueia robôs, então usa as LOJAS OFICIAIS
(páginas públicas) e ordena pelo número de avaliações (quem vende mais tem mais avaliações).
Grava maisvendidos.json e maisvendidos.js (o painel lê pela aba Vitrine → Mais vendidos).
"""
import json, os, time
from datetime import datetime, timezone
from pathlib import Path

from legenda import categoria

PASTA = Path(__file__).parent
ARQ = PASTA / "maisvendidos.json"
AFI_ML = {"matt_word": "lellabeauty", "matt_tool": "16443474"}
CATS = {
    "perfume": ["perfume feminino", "perfume masculino", "perfume importado", "body splash"],
    "make": ["maquiagem", "base maquiagem", "batom", "mascara de cilios", "paleta de sombra"],
    "skin": ["skincare", "serum facial", "protetor solar facial", "hidratante facial"],
    "cabelo": ["mascara capilar", "shampoo", "finalizador cabelo", "secador de cabelo"],
    "corpo": ["hidratante corporal", "esfoliante corporal", "oleo corporal", "desodorante"],
    "unhas": ["esmalte", "kit unhas"],
}
POR_CAT = 10
import re
FORA = re.compile(r"(?i)r[ée]plica|inspira[çc][ãa]o|inspirado|contratipo|similar|1[ªa] linha|primeira linha|paraguai|amostra|decant|tester|"
                  r"prateleira|suporte|porta[ -]shampoo|organizador|dispenser|trio perfume|kit 3 perfumes|milion\b")


def _item(p, extra):
    d = {"id": f"{p.loja}-{p.id}", "nome": p.nome.strip(), "preco": p.preco, "preco_original": p.preco_original,
         "desconto": round((1 - p.preco / p.preco_original) * 100) if p.preco_original and p.preco and p.preco_original > p.preco else 0,
         "link": p.link_afiliado, "nota": p.nota, "loja_nome": p.loja_nome}
    d.update(extra)
    return d


def shopee():
    from lojas import shopee as sp
    if not sp.credenciais_ok():
        print("Shopee: sem as chaves (SHOPEE_APP_ID/SHOPEE_SECRET) — mantenho a lista anterior")
        return None
    cats = {}
    for cat, palavras in CATS.items():
        vistos, itens = set(), []
        for p in sp.buscar(palavras, por_palavra=40):
            if p.id in vistos or FORA.search(p.nome) or categoria(p.nome) != cat or not p.vendas or (p.nota and p.nota < 4.5):
                continue
            vistos.add(p.id); itens.append(p)
        itens.sort(key=lambda p: p.vendas, reverse=True)
        cats[cat] = [_item(p, {"vendas": p.vendas}) for p in itens[:POR_CAT]]
        print(f"Shopee {cat}: {len(itens)} achados, top {len(cats[cat])}")
    return cats


def mercadolivre(lidos=None):
    if lidos is None:
        from lojas import ml_site
        lidos = ml_site.buscar(None)
    from lojas.ml_site import com_afiliado
    cats = {c: [] for c in CATS}
    vistos = set()
    for p in sorted(lidos, key=lambda p: (p.extras or {}).get("avaliacoes", 0), reverse=True):
        c = categoria(p.nome); av = (p.extras or {}).get("avaliacoes", 0)
        if c not in cats or FORA.search(p.nome) or p.id in vistos or not av or not p.preco or len(cats[c]) >= POR_CAT:
            continue
        vistos.add(p.id)
        it = _item(p, {"avaliacoes": av})
        it["link"] = com_afiliado(p.link_afiliado, AFI_ML, p.id)
        cats[c].append(it)
    print("Mercado Livre:", {c: len(v) for c, v in cats.items()})
    return cats if any(cats.values()) else None


def gravar(shp=None, ml=None):
    agora = datetime.now(timezone.utc).isoformat()
    try:
        d = json.loads(ARQ.read_text())
    except Exception:
        d = {}
    if shp: d["shopee"] = shp; d["shopee_em"] = agora
    if ml: d["mercadolivre"] = ml; d["ml_em"] = agora
    d["nomes"] = {"perfume": "Perfumes", "make": "Maquiagem", "skin": "Skincare", "cabelo": "Cabelo", "corpo": "Corpo e banho", "unhas": "Unhas"}
    ARQ.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
    (PASTA / "maisvendidos.js").write_text("window.LELLA_MAISVENDIDOS=" + json.dumps(d, ensure_ascii=False, separators=(",", ":"))
                                           .replace("<", "\\u003c") + ";\n")


if __name__ == "__main__":
    import sys
    so = sys.argv[1] if len(sys.argv) > 1 else "tudo"
    gravar(shopee() if so in ("tudo", "shopee") else None, mercadolivre() if so in ("tudo", "ml") else None)
