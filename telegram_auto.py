"""
POSTA SOZINHO NO CANAL DO TELEGRAM

Pega as ofertas da vitrine (lellabeauty.github.io/dados.json: só loja oficial,
desconto conferido e preço atualizado a cada 2 horas) e posta no canal as que
ainda não foram postadas, com foto, preço e link.

Chaves (em Settings > Secrets and variables > Actions, nunca no código):
  TELEGRAM_TOKEN  o token do bot (do @BotFather)
  TELEGRAM_CANAL  @nome_do_canal (ou o ID numérico)

Uso: python telegram_auto.py [quantas]   (padrão: 2 por vez)
"""
import html
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import legenda

PASTA = Path(__file__).parent
POSTADOS = PASTA / "telegram_postados.json"
SITE = "https://lellabeauty.github.io"


def brl(v) -> str:
    return f"R$ {float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def baixar(url: str, tentativas: int = 3) -> bytes:
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "lella-telegram"}), timeout=60) as r:
                return r.read()
        except Exception:
            if i == tentativas - 1:
                raise
            time.sleep(5 * (i + 1))


def legenda_html(p: dict) -> str:
    e = html.escape
    preco, de = p.get("preco"), p.get("preco_original")
    off = p.get("desconto") or 0
    ns = SimpleNamespace(id=p["id"], nome=p.get("nome", ""), selo=p.get("selo"), loja_nome=p.get("loja_nome") or "",
                         loja=p.get("loja"), vendas=p.get("vendas") or 0, preco=preco or 0)
    try:
        abertura = legenda.frase(ns, off, bool(p.get("cupom_produto"))).replace("*", "")
    except Exception:
        abertura = "Achadinho do dia ✨"
    t = [f"<b>{e(abertura)}</b>", "", f"🛍️ <b>{e(legenda.nome_curto(p.get('nome', '')))}</b>"]
    if p.get("oficial") and p.get("marca"):
        t.append(f"✅ Loja oficial {e(p['marca'])}")
    if de and preco and de > preco:
        t.append(f"De <s>{brl(de)}</s>")
    t.append(f"💸 Por <b>{brl(preco)}</b>" + (f"  ({off}% OFF)" if off else ""))
    if p.get("cupom_produto"):
        t.append(f"🎟️ Cupom: <b>{e(str(p['cupom_produto']))}</b> (é só ativar na página do produto)")
    t += ["", f'🛒 <a href="{e(p["link"])}">COMPRAR</a>', "",
          "⚠️ <i>Promoção pode acabar a qualquer momento</i>",
          f'🛍️ <a href="{SITE}">Todas as ofertas do dia</a>',
          f'💖 <a href="{legenda.GRUPO}">Entre no Grupo VIP do WhatsApp</a>']
    return "\n".join(t)[:1024]


def enviar_foto(token: str, canal: str, foto: bytes, texto: str):
    limite = "----lella" + str(int(time.time() * 1000))
    partes = []
    for k, v in (("chat_id", canal), ("caption", texto), ("parse_mode", "HTML")):
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="photo"; filename="achadinho.jpg"\r\n'
                  f"Content-Type: image/jpeg\r\n\r\n".encode() + foto + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendPhoto", data=b"".join(partes),
                                 headers={"Content-Type": f"multipart/form-data; boundary={limite}"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.load(r)
    except urllib.error.HTTPError as erro:
        resp = json.loads(erro.read() or b"{}")
    if not resp.get("ok"):
        raise RuntimeError(resp.get("description") or "Telegram recusou")


def main():
    quantas = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    token, canal = os.environ.get("TELEGRAM_TOKEN", ""), os.environ.get("TELEGRAM_CANAL", "")
    if not token or not canal:
        print("Telegram ainda não configurado (faltam TELEGRAM_TOKEN e TELEGRAM_CANAL nos Secrets). Nada a fazer.")
        return
    canal = canal.strip().replace("https://", "").replace("t.me/", "")
    if not canal.startswith(("@", "-")) and not canal.isdigit():
        canal = "@" + canal   # aceita o nome do canal com ou sem @
    feitos = json.loads(POSTADOS.read_text()) if POSTADOS.exists() else {}
    dados = json.loads(baixar(f"{SITE}/dados.json?t={int(time.time())}"))
    agora = datetime.now(timezone.utc)
    recente = (agora - timedelta(hours=26)).isoformat()   # preço conferido há pouco
    fila = [p for p in dados.get("produtos", [])
            if p.get("id") not in feitos and p.get("link") and p.get("preco") and str(p.get("quando") or "") >= recente]
    # melhores primeiro: mais desconto, depois mais vendidos
    fila.sort(key=lambda p: (-(p.get("desconto") or p.get("desconto_api") or 0), -(p.get("vendas") or 0)))
    print(f"Na vitrine: {len(dados.get('produtos', []))} · ainda não postados (preço de hoje): {len(fila)}")
    postou = 0
    for p in fila:
        if postou >= quantas:
            break
        try:
            foto = baixar(f"{SITE}/img/{p.get('foto_id') or p['id']}.jpg")
            enviar_foto(token, canal, foto, legenda_html(p))
        except Exception as e:
            print(f"  ⚠️  {p['nome'][:40]}: {str(e)[:120]}")
            if "chat not found" in str(e).lower() or "unauthorized" in str(e).lower() or "not enough rights" in str(e).lower():
                print("::error::O bot não consegue postar no canal. Confira o @ do canal e se o bot é administrador dele.")
                sys.exit(1)
            continue
        feitos[p["id"]] = agora.isoformat()
        postou += 1
        print(f"  ✈️  {p['nome'][:50]} · {brl(p['preco'])}")
        if postou < quantas:
            time.sleep(int(os.environ.get("INTERVALO", "900")))   # espaça os posts
    # guarda só os últimos 30 dias
    limite = (agora - timedelta(days=30)).isoformat()
    feitos = {k: v for k, v in feitos.items() if v >= limite}
    POSTADOS.write_text(json.dumps(feitos, ensure_ascii=False, indent=0))
    print(f"Postados agora: {postou}")


if __name__ == "__main__":
    main()
