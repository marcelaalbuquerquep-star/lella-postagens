"""TikTok da Lella: manda o vídeo do dia para os RASCUNHOS da conta (API oficial, escopo video.upload).

Nada é publicado sozinho: ela abre o TikTok, escolhe a música e publica.

  python3 tiktok.py conectar <codigo>   -> troca o código da página "Conectar TikTok" pelo acesso (guardado criptografado)
  python3 tiktok.py enviar              -> gera o vídeo com 3 achadinhos e manda para os rascunhos

Precisa de TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET (secrets do GitHub). O acesso fica em tiktok_auth.enc,
criptografado com o próprio segredo do app (o arquivo sozinho não serve para nada).
"""
import io
import json
import os
import random
import subprocess
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw

AQUI = Path(__file__).parent
AUTH = AQUI / "tiktok_auth.enc"
ENVIADOS = AQUI / "tiktok_enviados.json"
REDIRECT = "https://lellabeauty.github.io/tiktok.html"
API = "https://open.tiktokapis.com"
UA = {"User-Agent": "lella-robo"}


def _env(n):
    v = os.environ.get(n, "").strip()
    if not v:
        sys.exit(f"Falta o secret {n} no GitHub.")
    return v


def _post(url, dados=None, token=None, form=False):
    h = dict(UA)
    if token:
        h["Authorization"] = f"Bearer {token}"
    if form:
        corpo = urllib.parse.urlencode(dados).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    else:
        corpo = json.dumps(dados or {}).encode()
        h["Content-Type"] = "application/json; charset=UTF-8"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, corpo, h, method="POST"), timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)
        except Exception:
            return {"error": {"code": str(e.code), "message": e.reason}}


def _cripto(dados: bytes, abrir=False) -> bytes:
    args = ["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-salt", "-pass", "env:TT_CHAVE"]
    if abrir:
        args.insert(3, "-d")
    env = dict(os.environ, TT_CHAVE=_env("TIKTOK_CLIENT_SECRET"))
    return subprocess.run(args, input=dados, capture_output=True, check=True, env=env).stdout


def _guardar(tok: dict):
    AUTH.write_bytes(_cripto(json.dumps({"refresh_token": tok["refresh_token"], "open_id": tok.get("open_id"),
                                         "renovado_em": datetime.now(timezone.utc).isoformat()}).encode()))


def _token_oauth(extra: dict) -> dict:
    r = _post(f"{API}/v2/oauth/token/", dict(client_key=_env("TIKTOK_CLIENT_KEY"),
                                              client_secret=_env("TIKTOK_CLIENT_SECRET"), **extra), form=True)
    if not r.get("access_token"):
        sys.exit(f"TikTok recusou: {r.get('error')} {r.get('error_description') or ''}".strip())
    return r


def conectar(codigo: str):
    codigo = urllib.parse.unquote(codigo.strip())
    tok = _token_oauth(dict(code=codigo, grant_type="authorization_code", redirect_uri=REDIRECT))
    _guardar(tok)
    print("TikTok conectado. Os vídeos vão para os rascunhos da conta.")


def _acesso() -> str:
    if not AUTH.exists():
        sys.exit("TikTok ainda não conectado (abra a página Conectar TikTok).")
    salvo = json.loads(_cripto(AUTH.read_bytes(), abrir=True))
    tok = _token_oauth(dict(grant_type="refresh_token", refresh_token=salvo["refresh_token"]))
    _guardar(tok)   # o TikTok pode devolver um refresh_token novo
    return tok["access_token"]


# ---------- vídeo ----------

def _baixar(url: str) -> Image.Image | None:
    if not str(url or "").startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            return Image.open(io.BytesIO(r.read())).convert("RGB")
    except Exception:
        return None


def _link_na_bio(img: Image.Image) -> Image.Image:
    """Troca a parte de baixo do Story ("toque no link abaixo") por "link na bio"."""
    import story
    img = img.resize((1080, 1920))
    d = ImageDraw.Draw(img)
    for y in range(1585, 1920):
        d.line([(0, y), (1079, y)], fill=img.getpixel((6, y)))
    escuro = sum(img.getpixel((6, 1700))) < 200
    cor = story.OURO if escuro else story.VINHO
    caixa = story.NUDE if escuro else "#ffffff"
    d.text((540, 1640), "COMPRE PELO LINK DA BIO", font=story._fonte("Inter.ttf", 34, b"Bold"), fill=cor, anchor="ms")
    d.rounded_rectangle((170, 1675, 910, 1795), 60, fill=caixa)
    d.text((540, 1755), "LINK NA BIO", font=story._fonte("Inter.ttf", 56, b"ExtraBold"), fill=story.VINHO, anchor="ms")
    d.text((540, 1870), "Preços de hoje. Podem mudar a qualquer momento.", font=story._fonte("Inter.ttf", 32, b"Medium"),
           fill=story.NUDE if escuro else "#3b1220", anchor="ms")
    return img


def _escolher(n=3) -> list:
    fila = json.loads((AQUI / "fila_telegram/_atual.json").read_text()).get("itens", {})
    env = json.loads(ENVIADOS.read_text()) if ENVIADOS.exists() else {}
    corte = (datetime.now(timezone.utc) - timedelta(days=5)).isoformat()
    usados = {k for k, v in env.items() if v >= corte}
    cands = [(k, v) for k, v in fila.items() if v.get("story") and k not in usados]
    random.shuffle(cands)
    # um de cada loja/marca quando der, pra variar
    escolhidos, marcas = [], set()
    for k, v in cands:
        m = (v.get("marca") or "").lower()
        if m and m in marcas:
            continue
        escolhidos.append((k, v)); marcas.add(m)
        if len(escolhidos) == n:
            break
    return escolhidos


def montar(saida: Path) -> list:
    import video
    itens = []
    for k, v in _escolher(5):
        img = _baixar(v["story"])
        if img is not None:
            itens.append((k, _link_na_bio(img)))
        if len(itens) == 3:
            break
    if len(itens) < 2:
        sys.exit("Poucos produtos com arte pronta na fila; vídeo não gerado.")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cenas = []
        video._cartao([(f"{len(itens)} achadinhos", 150, video.story.VINHO, True), ("DE BELEZA", 96, video.story.VINHO, False),
                       ("em promoção hoje", 60, "#3b1220", False)]).save(tmp / "0.png"); cenas.append(("0.png", 2.0, False))
        for i, (_, img) in enumerate(itens, 1):
            img.save(tmp / f"{i}.png"); cenas.append((f"{i}.png", 4.0, True))
        video._cartao([("Link de todos", 140, video.story.VINHO, True), ("NA BIO", 110, video.story.VINHO, False),
                       ("Preços conferidos hoje.", 52, "#3b1220", False), ("Podem mudar a qualquer momento.", 42, "#7d5f66", False)],
                      "Entre no Grupo VIP").save(tmp / "fim.png"); cenas.append(("fim.png", 2.5, False))
        video.juntar(tmp, cenas, saida)
    return [k for k, _ in itens]


def enviar():
    token = _acesso()
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "lella.mp4"
        ids = montar(arq)
        tam = arq.stat().st_size
        r = _post(f"{API}/v2/post/publish/inbox/video/init/",
                  {"source_info": {"source": "FILE_UPLOAD", "video_size": tam, "chunk_size": tam, "total_chunk_count": 1}}, token)
        url = (r.get("data") or {}).get("upload_url")
        if not url:
            sys.exit(f"TikTok não aceitou o envio: {r.get('error')}")
        req = urllib.request.Request(url, arq.read_bytes(), {"Content-Type": "video/mp4", "Content-Length": str(tam),
                                                             "Content-Range": f"bytes 0-{tam - 1}/{tam}"}, method="PUT")
        with urllib.request.urlopen(req, timeout=300) as resp:
            if resp.status not in (200, 201):
                sys.exit(f"Falha ao subir o vídeo ({resp.status}).")
    env = json.loads(ENVIADOS.read_text()) if ENVIADOS.exists() else {}
    agora = datetime.now(timezone.utc).isoformat()
    corte = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    env = {k: v for k, v in env.items() if v >= corte}
    env.update({k: agora for k in ids})
    ENVIADOS.write_text(json.dumps(env, indent=1, ensure_ascii=False))
    print(f"Vídeo com {len(ids)} achadinhos enviado para os rascunhos do TikTok.")


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "conectar":
        conectar(sys.argv[2])
    elif len(sys.argv) > 1 and sys.argv[1] == "montar":
        print(montar(Path(sys.argv[2] if len(sys.argv) > 2 else "tiktok-teste.mp4")))
    else:
        enviar()
