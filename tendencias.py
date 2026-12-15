"""
BUSCA DE TENDÊNCIAS — produtos em alta, variando estilos de marca

Uso:
  python3 tendencias.py            busca e gera saida/tendencias.json
  python3 tendencias.py -n 18      quantos produtos escolher (padrão 18)

Cada estilo tem suas buscas. O robô ordena por mais vendidos na Shopee,
aplica os filtros de credibilidade e escolhe no máximo 1 produto por marca,
espalhando entre os estilos.
"""
import argparse
import json
import math
import tomllib
from datetime import datetime
from pathlib import Path

import filtros
import legenda
from historico import Historico
from lojas import shopee

PASTA = Path(__file__).parent

# estilo -> (buscas, quantos escolher no máximo)
ESTILOS = {
    "🔥 Viral do TikTok": (["body splash", "blush líquido", "lip oil gloss", "protetor solar com cor",
                           "sérum vitamina c", "spray finalizador liso"], 4),
    "🧴 Dermocosméticos": (["la roche-posay", "cerave", "episol", "principia", "sallve", "creamy skincare",
                           "avène", "cetaphil", "bioderma", "eucerin", "vichy", "isdin", "neutrogena", "nivea facial", "adcos",
                           "tracta", "darrow", "sesderma", "dermage", "payot", "simple organic", "nupill", "mantecorp hidrabene"], 7),
    "✨ Skincare de luxo": (["skinceuticals", "clinique skincare", "estée lauder advanced night", "lancôme skincare", "kiehl's",
                           "shiseido", "the ordinary", "minimalista skincare", "beyoung", "vult skincare"], 4),
    "🇰🇷 Skincare coreano": (["cosrx", "skin1004", "anua", "laneige", "some by mi", "beauty of joseon", "isntree", "torriden", "skincare coreano"], 4),
    "💄 Make nacional": (["ruby rose", "vult", "bruna tavares", "mari maria", "max love", "dailus"], 3),
    "💇‍♀️ Cabelo de salão": (["wella professionals", "truss", "kérastase", "lola cosmetics", "forever liss", "elseve"], 3),
    "🌸 Perfumaria nacional": (["boticário perfume", "natura perfume", "eudora perfume", "o.u.i paris"], 2),
    "✨ Árabes e importados": (["lattafa", "al wataniah", "maison alhambra", "carolina herrera", "lancôme perfume", "too faced", "dior perfume", "benefit cosmetics"], 2),
    "💎 Make de luxo": (["rare beauty", "fenty beauty", "charlotte tilbury", "huda beauty", "nars", "mac cosmetics",
                        "too faced", "benefit cosmetics", "dior maquiagem", "clinique"], 3),
    "💨 Secadores e chapinhas": (["secador de cabelo", "escova secadora", "chapinha", "prancha alisadora", "babyliss modelador",
                                  "escova rotativa", "taiff", "gama italy"], 3),
    "💖 Nacionais queridinhas": (["quem disse berenice", "boticário maquiagem", "niina secrets", "eudora", "boca rosa beauty",
                                 "vizzela", "bruna tavares", "mari maria"], 3),
    "💅 Unhas": (["esmalte risqué", "esmalte colorama", "esmalte impala", "esmalte dailus", "esmalte vult", "kit esmaltes",
                 "base fortalecedora unhas", "óleo de cutícula", "top coat secante", "cabine led unhas", "esmalte em gel"], 3),
    "💍 Bijuterias e semijoias": (["brinco feminino", "kit brincos", "colar feminino", "choker", "pulseira feminina", "anel feminino",
                                   "semijoias folheadas", "brinco argola", "colar com pingente", "pulseira berloque"], 3),
    "🛁 Corpo e banho": (["nivea hidratante", "granado", "phebo", "hidratante corporal"], 2),
    "🍳 Cozinha": (["jogo de panelas", "panela antiaderente", "air fryer", "potes herméticos", "garrafa térmica", "jogo de facas",
                   "utensílios de cozinha silicone", "cafeteira", "liquidificador", "tramontina", "jogo de pratos", "organizador de geladeira"], 3),
    "🛏️ Cama, mesa e banho": (["jogo de cama", "jogo de lençol", "edredom", "travesseiro", "jogo de toalhas", "toalha de banho",
                                "roupão", "toalha de mesa", "jogo americano", "tapete de banheiro", "buddemeyer", "santista"], 3),
    "🎁 Com brinde": (["perfume com brinde", "kit com brinde", "maquiagem com brinde", "skincare com brinde",
                       "shampoo com brinde", "hidratante com brinde", "protetor solar brinde", "ganhe brinde"], 4),
    "🎄 Kits de Natal": (["kit presente boticário", "kit natura presente", "kit eudora presente", "kit nivea presente",
                          "kit granado presente", "kit siàge", "kit cerave", "kit principia", "kit creamy", "kit lola cosmetics",
                          "kit truss", "kit wella presente", "kit ruby rose", "kit mari maria"], 4),
    "🥂 Réveillon": (["iluminador facial", "glitter corporal", "sombra glitter", "batom vermelho", "delineador", "cílios postiços",
                     "perfume feminino marcante", "spray fixador de maquiagem", "esmalte dourado", "kit maquiagem festa"], 3),
    "🎅 Decoração de Natal": (["pisca pisca natal", "cortina de luz led", "fio de fada led", "boneco papai noel", "enfeite de natal",
                               "árvore de natal", "guirlanda de natal", "festão natal", "presépio"], 3),
}


def pontos_tendencia(p) -> float:
    """Mais vendidos pesam mais; desconto e nota completam."""
    return math.log10(max(p.vendas, 1)) * 14 + min(p.desconto_pct, 70) * 0.35 + (p.nota - 4.5) * 25


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=18)
    args = ap.parse_args()
    cfg = tomllib.loads((PASTA / "config.toml").read_text())
    hist = Historico(PASTA / "historico.db")
    marcas = cfg["busca"]["marcas_favoritas"]

    escolhidos, marcas_usadas, ids = [], set(), set()
    for estilo, (buscas, maximo) in ESTILOS.items():
        produtos = shopee.buscar(buscas, por_palavra=30)
        candidatos = []
        for p in produtos:
            if (p.loja, p.id) in ids or filtros.motivo_reprovacao(p, cfg, hist):
                continue
            ids.add((p.loja, p.id))
            candidatos.append(p)
        candidatos.sort(key=pontos_tendencia, reverse=True)
        n = 0
        for p in candidatos:
            marca = filtros.marca_do_produto(p, marcas) or p.loja_nome or p.id
            if marca.lower() in marcas_usadas:
                continue
            marcas_usadas.add(marca.lower())
            escolhidos.append((estilo, p))
            n += 1
            if n >= maximo:
                break
        print(f"{estilo}: {len(produtos)} encontrados, {len(candidatos)} aprovados, {n} escolhidos")

    escolhidos = escolhidos[: args.n]
    saida = []
    for estilo, p in escolhidos:
        hist.registrar_preco(p)
        textos = legenda.montar(p, cfg, hist.menor_preco_30d(p), hist.preco_referencia(p))
        saida.append({
            "id": f"{p.loja}-{p.id}", "criado_em": datetime.now().isoformat(), "status": "pendente",
            "loja": p.loja, "nome": p.nome, "preco": p.preco, "preco_original": hist.preco_referencia(p),
            "desconto": 0, "desconto_api": p.desconto_pct, "de_confirmado": bool(hist.preco_referencia(p)), "nota": p.nota, "vendas": p.vendas, "selo": p.selo,
            "loja_nome": p.loja_nome, "imagem": p.imagem, "link": p.link_afiliado,
            "categoria": legenda.categoria(p.nome), "pontos": round(pontos_tendencia(p), 1),
            "marca": filtros.marca_do_produto(p, marcas), "tendencia": estilo, "texto": textos["whatsapp"],
        })
        hist.marcar_postado(p)
    hist.salvar()
    (PASTA / "saida").mkdir(exist_ok=True)
    (PASTA / "saida" / "tendencias.json").write_text(json.dumps(saida, ensure_ascii=False, indent=2))
    print(f"\n✅ {len(saida)} produtos em alta salvos em saida/tendencias.json")
    for o in saida:
        print(f"  {o['tendencia']:24} {o['vendas']:>6} vend  -{o['desconto']}%  R$ {o['preco']:7.2f}  {o['nome'][:55]}")


if __name__ == "__main__":
    main()
