"""
GERA O PACOTE DE OFERTAS QUE O PAINEL LÊ (roda no GitHub Actions, de graça)

Uso:
  python3 gerar_feed.py               busca ofertas novas + confere preços e escreve pacote/feed.js
  python3 gerar_feed.py -n 10         quantas ofertas novas (padrão 10)
  python3 gerar_feed.py --sem-novas   só confere os preços

O arquivo pacote/feed.js define window.LELLA_FEED com:
  novas  -> ofertas novas (texto do post pronto + foto pequena embutida)
  precos -> preço atual de cada produto já sugerido nos últimos 30 dias
O painel, quando a dona abre, coloca as novas em "Revisar" e atualiza os preços.
"""
import argparse
import base64
import io
import json
import math
import re
import sqlite3
import time
import tomllib
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import filtros
import legenda
from historico import Historico
from lojas import shopee, ml_site
from lojas.encurtar import encurtar
from tendencias import ESTILOS, pontos_tendencia

PASTA = Path(__file__).parent
SAIDA = PASTA / "pacote"


FOTOS = {}   # id -> foto grande (pra imagem do story)
IMG_URLS = {}  # id -> endereço da foto do produto (pra trocar fotos antigas por versão boa)
FOTOS_HD = PASTA / "fotos_hd.json"   # ids que já receberam a foto boa
TODOS_SHOPEE = []   # tudo que o robô viu na Shopee nesta rodada (pra aba Tendências)


def foto_base64(url: str, chave: str | None = None) -> str | None:
    """Baixa a foto do produto e devolve uma versão pequena (data URI); guarda a grande pro story."""
    try:
        from PIL import Image
        im = None
        # Mercado Livre: a vitrine da loja mostra a foto pequena; pede a versão grande (-F) da mesma foto
        tentativas = [url]
        if "mlstatic.com" in url:
            cod = re.search(r"(\d+-ML[A-Z]?\d+_\d+)", url)
            if cod:   # -F = foto em tamanho cheio (ex.: 695 × 1025), a da vitrine é só 448
                tentativas.insert(0, f"https://http2.mlstatic.com/D_NQ_NP_{cod.group(1)}-F.jpg")
        if "susercontent.com" in url or "shopee" in url:
            tentativas.insert(0, re.sub(r"_tn$", "", url))
        for u in tentativas:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    im = Image.open(io.BytesIO(r.read())).convert("RGB")
                break
            except Exception:
                continue
        if im is None:
            raise RuntimeError("sem foto")
        if chave:
            FOTOS[chave] = im.copy()
        im.thumbnail((600, 600), Image.LANCZOS)
        # sempre quadrada: produto centralizado no branco (foto em pé ou deitada fica do mesmo tamanho no WhatsApp)
        q = Image.new("RGB", (660, 660), "white"); q.paste(im, ((660 - im.width) // 2, (660 - im.height) // 2)); im = q
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80, optimize=True)
        return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception as e:
        print(f"  ⚠️  foto não baixou ({str(e)[:50]})")
        return None


def buscar_novas(cfg, hist, n: int, ml_produtos=None) -> list[dict]:
    marcas = cfg["busca"]["marcas_favoritas"]
    escolhidos, marcas_usadas, ids = [], set(), set()
    import copy
    cfg_kit = copy.deepcopy(cfg)
    cfg_kit["credibilidade"]["desconto_minimo"] = 0
    cfg_kit["credibilidade"]["vendas_minimas"] = 50
    cfg_decor = copy.deepcopy(cfg_kit)
    cfg_decor["credibilidade"]["vendas_minimas"] = 300
    cfg_decor["credibilidade"]["preco_minimo"] = 10
    if not legenda.epoca_natal():
        ESTILOS_ATIVOS = {k: v for k, v in ESTILOS.items() if not k.startswith(("🎄", "🎅"))}
    else:
        ESTILOS_ATIVOS = ESTILOS
    por_estilo = max(1, math.ceil(n / len(ESTILOS_ATIVOS)))
    for estilo, (buscas, _maximo) in ESTILOS_ATIVOS.items():
        produtos = shopee.buscar(buscas, por_palavra=30)
        TODOS_SHOPEE.extend(produtos)
        cands = []
        natal = estilo.startswith("🎄")
        decor = estilo.startswith("🎅")
        brinde = estilo.startswith("🎁")
        for p in produtos:
            hist.registrar_preco(p)
            if (p.loja, p.id) in ids:
                continue
            if p.extras.get("varia_preco"):   # opções com preços diferentes: o preço não seria o do kit da foto
                continue
            if not legenda.epoca_natal() and (legenda.categoria(p.nome) == "natal" or re.search(r"\bnatal(?!ia)|natalin", p.nome.lower())):
                continue   # passou o Natal: nada de decoração ou kit de Natal
            if decor:  # decoração de Natal: loja com selo, nota boa, sem exigir desconto
                if legenda.categoria(p.nome) != "natal" or filtros.motivo_reprovacao(p, cfg_decor, hist):
                    continue
            elif brinde:  # vem com brinde: o brinde já é a promoção, não exige desconto no preço
                if not legenda.tem_brinde(p.nome) or filtros.motivo_reprovacao(p, cfg_kit, hist):
                    continue
            elif natal:  # kit de presente: de marca, sem exigir desconto
                if not legenda.eh_kit_presente(p.nome) or not filtros.marca_do_produto(p, marcas):
                    continue
                if filtros.motivo_reprovacao(p, cfg_kit, hist):
                    continue
            elif filtros.motivo_reprovacao(p, cfg_kit if p.extras.get("promo_extra") else cfg, hist):
                continue   # "Leve 2 e aproveite 20%" / "Compre 2 ganhe 1": a promoção já vale, não exige desconto no preço
            ids.add((p.loja, p.id))
            cands.append(p)
        cands.sort(key=pontos_tendencia, reverse=True)
        k = 0
        for p in cands:
            marca = (filtros.marca_do_produto(p, marcas) or p.loja_nome or p.id).lower()
            if marca in marcas_usadas:
                continue
            marcas_usadas.add(marca)
            escolhidos.append((estilo, p))
            k += 1
            if k >= por_estilo:
                break
        print(f"{estilo}: {len(cands)} aprovados, {k} escolhidos")
    escolhidos.sort(key=lambda e: pontos_tendencia(e[1]), reverse=True)
    # cada estilo da Shopee (acessórios, unhas, Natal...) garante pelo menos 1 vaga;
    # antes o Mercado Livre enchia a rodada inteira e esses estilos nunca entravam
    primeiro, resto, vistos_est = [], [], set()
    for e in escolhidos:
        (resto if e[0] in vistos_est else primeiro).append(e); vistos_est.add(e[0])
    vagas_shopee = max(len(primeiro), n // 2)
    shopee_final = (primeiro + resto)[:vagas_shopee]
    ml = escolher_ml(cfg, hist, ml_produtos or [], marcas_usadas, ids)
    escolhidos = ml[: max(0, n - len(shopee_final))] + shopee_final
    print(f"rodada: {len(shopee_final)} da Shopee ({len(primeiro)} estilos) + {len(escolhidos) - len(shopee_final)} do Mercado Livre")
    agora = datetime.now(timezone.utc).isoformat()
    saida = []
    for estilo, p in escolhidos:
        # sem foto a oferta não serve pra postar: fica de fora (e pode voltar numa próxima busca, quando a foto abrir)
        foto = foto_base64(p.imagem, f"{p.loja}-{p.id}") if p.imagem else None
        if not foto:
            print(f"  📷 sem foto, fica pra próxima: {p.nome[:50]}")
            continue
        ref = hist.preco_referencia(p)
        if p.loja == "mercadolivre" and p.preco_original and p.preco_original >= p.preco * 1.05:
            ref = p.preco_original   # o riscado que o próprio Mercado Livre mostra na loja oficial (igual ao que a cliente vê)
        textos = legenda.montar(p, cfg, hist.menor_preco_30d(p), ref)
        oficial = legenda.eh_loja_oficial(p, filtros.marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) or p.extras.get("marca"))
        off = round((1 - p.preco / ref) * 100) if ref else 0
        saida.append({
            "id": f"{p.loja}-{p.id}", "loja": p.loja, "nome": p.nome, "preco": p.preco,
            "preco_original": ref, "desconto": off, "desconto_api": p.desconto_pct, "de_confirmado": bool(ref),
            "nota": p.nota, "vendas": p.vendas, "selo": p.selo, "loja_nome": p.loja_nome, "loja_linha": legenda.linha_loja(p, filtros.marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) or p.extras.get("marca")),
            "link": p.link_afiliado, "categoria": legenda.categoria(p.nome),
            "pontos": round(pontos_tendencia(p), 1), "marca": filtros.marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) or p.extras.get("marca"),
            "oficial": oficial, "frete_gratis": bool(p.extras.get("frete_gratis")), "cupom_produto": p.extras.get("cupom_produto") or None, "brinde": legenda.tem_brinde(p.nome), "promo_extra": p.extras.get("promo_extra") or None, "tendencia": estilo, "texto": textos["whatsapp"], "origem": "robo",
            "criado_em": agora, "atualizado_em": agora, "preco_conferido_em": agora,
            "foto": foto,
        })
        hist.marcar_postado(p)
    return saida


def escolher_ml(cfg, hist, produtos, marcas_usadas, ids) -> list:
    """Melhores ofertas das lojas oficiais do Mercado Livre (1 por marca)."""
    import copy
    cm = cfg.get("mercadolivre", {})
    if not produtos or not cm.get("ativo"):
        return []
    c = copy.deepcopy(cfg)
    c["credibilidade"]["vendas_minimas"] = cm.get("avaliacoes_minimas", 30)
    c["credibilidade"]["perfume"]["vendas_minimas_loja_oficial"] = 10
    natal = legenda.epoca_natal()
    cands = []
    for p in produtos:
        if (p.loja, p.id) in ids:
            continue
        cc = copy.deepcopy(c)
        if legenda.tem_brinde(p.nome) or p.extras.get("promo_extra"):   # brinde / "leve 2...": não exige desconto no preço
            cc["credibilidade"]["desconto_minimo"] = 0
        if natal and legenda.eh_kit_presente(p.nome):   # kit de presente: não exige desconto
            cc["credibilidade"]["desconto_minimo"] = 0
        if p.nota == 0 and p.vendas == 0:   # a vitrine não mostrou nota: vale a loja oficial
            cc["credibilidade"]["nota_minima"] = 0
            cc["credibilidade"]["vendas_minimas"] = 0
            cc["credibilidade"]["perfume"]["vendas_minimas_loja_oficial"] = 0
        if filtros.motivo_reprovacao(p, cc, hist):
            continue
        cands.append(p)
    cands.sort(key=pontos_tendencia, reverse=True)
    # lojas de prioridade (ex.: Too Faced) entram primeiro, 1 produto de cada
    prioridade = [x.lower() for x in cm.get("lojas_prioridade", [])]
    def prioritaria(p):
        n = (p.nome or "").lower()
        return p.extras.get("marca", "").lower() in prioridade or any(m in n for m in prioridade)
    cands.sort(key=lambda p: 0 if prioritaria(p) else 1)
    saida = []
    for p in cands:
        marca = ((filtros.marca_do_produto(p, cfg["busca"]["marcas_favoritas"]) if p.extras.get("multimarcas") else None)
                 or p.extras.get("marca", "")).lower()
        if marca in marcas_usadas:
            continue
        marcas_usadas.add(marca); ids.add((p.loja, p.id))
        estilo = "🎄 Kits de Natal" if natal and legenda.eh_kit_presente(p.nome) else "🛒 Mercado Livre · loja oficial"
        saida.append((estilo, p))
        if len(saida) >= cm.get("por_rodada", 3):
            break
    print(f"🛒 Mercado Livre: {len(produtos)} lidos, {len(cands)} aprovados, {len(saida)} escolhidos")
    return saida


def precos_ml(hist, produtos) -> dict:
    """Preço atual (lido agora na loja oficial) dos produtos do ML sugeridos nos últimos 30 dias."""
    desde = (datetime.now() - timedelta(days=30)).isoformat()
    sugeridos = {r[0] for r in hist.db.execute(
        "SELECT DISTINCT id FROM postados WHERE loja='mercadolivre' AND quando>=?", (desde,))}
    agora = datetime.now(timezone.utc).isoformat()
    for p in produtos:
        if p.id in sugeridos and p.imagem: IMG_URLS[f"mercadolivre-{p.id}"] = p.imagem
    return {f"mercadolivre-{p.id}": {"preco": p.preco, "conferido_em": agora, "link": p.link_afiliado}
            for p in produtos if p.id in sugeridos}


JANELA_HD = PASTA / "fotos_janela.json"   # últimas fotos melhoradas (o painel pode não ter aberto na hora)


def fotos_boas(novas, por_vez=30, janela=90) -> dict:
    """Foto nova (grande e nítida) pras ofertas antigas: 30 novas por busca, e o pacote repete as últimas 90
    (assim, mesmo que o painel fique umas buscas sem abrir, ele recebe todas)."""
    feitos = set(json.loads(FOTOS_HD.read_text())) if FOTOS_HD.exists() else set()
    jan = json.loads(JANELA_HD.read_text()) if JANELA_HD.exists() else []
    novos = [pid for pid in IMG_URLS if pid not in feitos][:por_vez]
    feitos |= set(novos)
    jan = [x for x in jan if x not in novos] + novos
    jan = jan[-janela:]
    saida = {}
    for pid in jan:
        if pid in IMG_URLS:
            f = foto_base64(IMG_URLS[pid])
            if f: saida[pid] = f
    FOTOS_HD.write_text(json.dumps(sorted(feitos))); JANELA_HD.write_text(json.dumps(jan))
    print(f"Fotos melhoradas no pacote: {len(saida)} ({len(novos)} novas; faltam {len([i for i in IMG_URLS if i not in feitos])})")
    return saida


def ids_vitrine_e_pedidos() -> list[str]:
    """Produtos que estão na vitrine pública e os compartilhados pelo atalho, pra conferir o preço sempre."""
    ids = []
    try:
        ids += [x["id"] for x in json.loads((PASTA / "pedidos.json").read_text()) if x.get("id")]
    except Exception as e:
        print("pedidos.json:", e)
    try:
        import urllib.request
        with urllib.request.urlopen("https://lellabeauty.github.io/dados.json", timeout=30) as r:
            ids += [p["id"] for p in json.load(r).get("produtos", []) if p.get("id")]
    except Exception as e:
        print("vitrine:", e)
    return list(dict.fromkeys(ids))


def precos_ml_extras(ja: dict) -> dict:
    """Preço dos produtos do Mercado Livre da vitrine/compartilhados que não apareceram na loja oficial (pela API, quando deixa)."""
    try:
        from lojas import mercadolivre as ml
        if not ml.credenciais_ok():
            return {}
    except Exception:
        return {}
    saida, agora = {}, datetime.now(timezone.utc).isoformat()
    for pid in ids_vitrine_e_pedidos():
        if not pid.startswith("mercadolivre-MLB") or pid in ja:
            continue
        try:
            st, d = ml.get(f"/items/{pid.split('-', 1)[1]}")
        except Exception as e:
            print("  ML", pid, str(e)[:60]); continue
        if st == 200 and isinstance(d, dict) and d.get("price"):
            if d.get("status") and d["status"] != "active":
                saida[pid] = {"sumiu": True, "conferido_em": agora}
            else:
                saida[pid] = {"preco": float(d["price"]), "conferido_em": agora}
        time.sleep(0.3)
    print(f"Preços ML extras conferidos: {len(saida)}")
    return saida


def conferir_precos(hist) -> dict:
    """Preço atual de tudo que o robô sugeriu nos últimos 30 dias."""
    desde = (datetime.now() - timedelta(days=30)).isoformat()
    ids = [r[0] for r in hist.db.execute(
        "SELECT DISTINCT id FROM postados WHERE loja='shopee' AND quando>=?", (desde,))]
    # também o que está na vitrine e o que ela compartilhou pelo atalho (não foi o robô que achou)
    for pid in ids_vitrine_e_pedidos():
        if pid.startswith("shopee-") and pid[7:].isdigit() and pid[7:] not in ids:
            ids.append(pid[7:])
    precos, agora = {}, datetime.now(timezone.utc).isoformat()
    for item in ids:
        q = "{ productOfferV2(itemId: %s, limit: 1) { nodes { itemId priceMin priceDiscountRate imageUrl } } }" % int(item)
        try:
            nos = shopee._chamar({"query": q}, tentativas=3)["productOfferV2"]["nodes"]
        except Exception as e:
            print(f"  ⚠️  {item}: Shopee instável ({str(e)[:40]})")
            continue
        if not nos:
            precos[f"shopee-{item}"] = {"sumiu": True, "conferido_em": agora}
            continue
        preco = float(nos[0]["priceMin"])
        if nos[0].get("imageUrl"): IMG_URLS[f"shopee-{item}"] = nos[0]["imageUrl"]
        hist.db.execute("INSERT INTO precos VALUES (?,?,?,?)", ("shopee", str(item), preco, datetime.now().isoformat()))
        precos[f"shopee-{item}"] = {"preco": preco, "desconto_api": int(nos[0].get("priceDiscountRate") or 0),
                                    "conferido_em": agora}
        time.sleep(0.4)
    print(f"Preços conferidos: {len(precos)} de {len(ids)}")
    return precos


RECENTES = PASTA / "recentes.json"

NOMES_CAT = {"perfume": "Perfumes", "skin": "Skincare", "make": "Maquiagem", "cabelo": "Cabelo", "corpo": "Corpo e banho", "biju": "Acessórios", "natal": "Natal"}


def google_em_alta() -> list[dict]:
    """O que o Brasil está buscando hoje no Google (Google Trends)."""
    import re
    try:
        req = urllib.request.Request("https://trends.google.com/trending/rss?geo=BR", headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            x = r.read().decode(errors="replace")
    except Exception as e:
        print(f"  ⚠️  Google Trends: {str(e)[:50]}")
        return []
    beleza = ("perfum", "maquiag", "batom", "skin", "cabelo", "shampoo", "creme", "boticár", "boticar", "natura", "sephora",
              "beleza", "make", "serum", "sérum", "protetor", "hidrat", "unha", "cílios", "cilios", "body splash", "eudora")
    out = []
    for it in re.findall(r"<item>(.*?)</item>", x, re.S):
        t = re.search(r"<title>(.*?)</title>", it, re.S)
        tr = re.search(r"<ht:approx_traffic>(.*?)</ht:approx_traffic>", it)
        if t:
            termo = t.group(1).strip()
            out.append({"termo": termo, "buscas": tr.group(1) if tr else "", "beleza": any(b in termo.lower() for b in beleza)})
    return out


def tendencias(ml_produtos) -> dict:
    """Mais vendidos de beleza agora, por categoria, na Shopee (vendas recentes) e no ML (avaliações)."""
    import re
    cats = {}
    vistos = set()
    def item(p, medida):
        return {"nome": legenda.limpar_nome(p.nome), "loja": p.loja, "preco": p.preco, "nota": p.nota, "vendas": p.vendas,
                "medida": medida, "link": p.link_afiliado, "loja_nome": p.loja_nome}
    for p in sorted(TODOS_SHOPEE, key=lambda p: p.vendas, reverse=True):
        c = legenda.categoria(p.nome)
        if c not in NOMES_CAT or (p.loja, p.id) in vistos or p.nota < 4.5:
            continue
        if any(x in p.nome.lower() for x in ("réplica", "replica", "contratipo", "inspirad")):
            continue
        vistos.add((p.loja, p.id))
        lista = cats.setdefault(NOMES_CAT[c], {"shopee": [], "mercadolivre": []})["shopee"]
        if len(lista) < 6:
            lista.append(item(p, "vendas"))
    for p in sorted(ml_produtos or [], key=lambda p: p.vendas, reverse=True):
        c = legenda.categoria(p.nome)
        if c not in NOMES_CAT or not p.vendas:
            continue
        lista = cats.setdefault(NOMES_CAT[c], {"shopee": [], "mercadolivre": []})["mercadolivre"]
        if len(lista) < 6:
            lista.append(item(p, "avaliações"))
    return {"gerado_em": datetime.now(timezone.utc).isoformat(), "google": google_em_alta(), "categorias": cats}


def gerar_stories(ofertas: list[dict], versao: str, maximo: int = 120):
    """Imagem pronta do Story (1080 × 1920) pra cada oferta que ainda não tem.
    Fica no pacote, num endereço que não muda: o Atalho do iPhone baixa por ele."""
    import story
    from PIL import Image
    (SAIDA / "s").mkdir(parents=True, exist_ok=True)
    feitos = 0
    for o in ofertas:
        if o.get("story") or feitos >= maximo:
            continue
        foto = FOTOS.get(o["id"])
        if foto is None and str(o.get("foto") or "").startswith("data:image"):
            try:
                foto = Image.open(io.BytesIO(base64.b64decode(o["foto"].split(",", 1)[1])))
            except Exception:
                foto = None
        try:
            (SAIDA / "s" / f"{o['id']}.jpg").write_bytes(story.gerar(o, foto))
        except Exception as e:
            print(f"  ⚠️  story {o['id']}: {str(e)[:60]}")
            continue
        o["story"] = f"https://cdn.jsdelivr.net/npm/lella-ofertas@{versao}/s/{o['id']}.jpg"
        feitos += 1
    print(f"📸 Stories gerados: {feitos}")
    RECENTES.write_text(json.dumps(ofertas, ensure_ascii=False))


def juntar_recentes(novas: list[dict], horas: int = 48, maximo: int = 120) -> list[dict]:
    """O pacote leva as ofertas das últimas 48 h (não só as desta rodada):
    se o painel ficou fechado em algumas rodadas, nada se perde. O painel ignora as que já tem."""
    try:
        antigas = json.loads(RECENTES.read_text()) if RECENTES.exists() else []
    except Exception:
        antigas = []
    limite = (datetime.now(timezone.utc) - timedelta(hours=horas)).isoformat()
    ids = {n["id"] for n in novas}
    todas = novas + [o for o in antigas if o.get("criado_em", "") >= limite and o["id"] not in ids]
    todas = todas[:maximo]
    RECENTES.write_text(json.dumps(todas, ensure_ascii=False))
    return todas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", type=int, default=10)
    ap.add_argument("--sem-novas", action="store_true")
    args = ap.parse_args()
    cfg = tomllib.loads((PASTA / "config.toml").read_text())
    hist = Historico(PASTA / "historico.db")

    precos = conferir_precos(hist)
    ml_produtos = []
    cm = cfg.get("mercadolivre", {})
    if cm.get("ativo"):
        afiliado = {k: cm[k] for k in ("matt_word", "matt_tool") if cm.get(k)} or None
        ml_produtos = ml_site.buscar(afiliado)
        for p in ml_produtos:
            hist.registrar_preco(p)
        precos.update(precos_ml(hist, ml_produtos))
    precos.update(precos_ml_extras(precos))
    novas = [] if args.sem_novas else buscar_novas(cfg, hist, args.n, ml_produtos)
    hist.salvar()
    novas = juntar_recentes(novas)
    agora = datetime.now(timezone.utc)
    import os
    rodada = int(os.environ.get("RODADA") or 0)
    # versão "2.0.<nº da rodada>": o painel procura a próxima rodada pelo número exato (nunca pega versão velha do cache)
    versao = f"2.0.{rodada}" if rodada else f"1.{agora.strftime('%Y%m%d')}.{int(agora.strftime('%H%M'))}"
    gerar_stories(novas, versao)

    feed = {"versao": agora.strftime("%Y%m%d-%H%M"), "rodada": rodada, "gerado_em": agora.isoformat(), "novas": novas, "precos": precos,
            "tendencias": tendencias(ml_produtos), "fotos_hd": fotos_boas(novas)}
    SAIDA.mkdir(exist_ok=True)
    (SAIDA / "feed.js").write_text(
        "/* Ofertas da Lella Beauty geradas pelo robô. Só contém ofertas já públicas. */\n"
        "window.LELLA_FEED = " + json.dumps(feed, ensure_ascii=False).replace("</", "<\\/") + ";\n")
    # arquivinho de 1 linha: o painel confere qual é a rodada mais nova sem baixar o feed inteiro
    (SAIDA / "rodada.js").write_text(f"window.LELLA_RODADA = {json.dumps(rodada)};\n")
    # preços do Mercado Livre conferidos nas lojas oficiais vão junto (o painel lê daqui, que sempre carrega)
    pm = Path(__file__).with_name("precos_ml.js")
    if pm.exists():
        (SAIDA / "precos_ml.js").write_text(pm.read_text())
    (SAIDA / "package.json").write_text(json.dumps({
        "name": "lella-ofertas", "version": versao,
        "description": "Ofertas públicas da Lella Beauty · Achadinhos de Beleza (geradas automaticamente)",
        "files": ["feed.js", "rodada.js", "precos_ml.js", "s/"], "license": "UNLICENSED",
        "repository": {"type": "git", "url": "https://github.com/marcelaalbuquerquep-star/lella-postagens"}}, indent=2))
    tam = (SAIDA / "feed.js").stat().st_size
    print(f"\n✅ pacote/feed.js: {len(novas)} novas, {len(precos)} preços, {tam // 1024} KB, versão {versao}")


if __name__ == "__main__":
    main()
