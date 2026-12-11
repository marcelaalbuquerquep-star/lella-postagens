"""Imagem do Story (1080 × 1920) feita pelo robô, no visual da Lella Beauty.

Novembro: "Oferta de Black" com fundo preto (dourado, rosé nude e vinho).
Dezembro: "Achadinho de Natal"; resto do ano: "Achadinho do dia" (fundo rosé).
"""
import io
from datetime import date
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

PASTA = Path(__file__).parent / "marca"
F = PASTA / "fontes"
VINHO, OURO, NUDE, CREME = "#8e2140", "#c9a05c", "#f3e7e2", "#fbeee8"
W, H = 1080, 1920


def _fonte(arq: str, tam: int, peso: str | None = None):
    f = ImageFont.truetype(str(F / arq), tam)
    if peso:
        try:
            f.set_variation_by_name(peso)
        except Exception:
            pass
    return f


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _quebrar(d, txt, fonte, largura, linhas):
    pal, out, atual = (txt or "").split(), [], ""
    for p in pal:
        t = (atual + " " + p).strip()
        if d.textlength(t, font=fonte) > largura and atual:
            out.append(atual); atual = p
        else:
            atual = t
    if atual:
        out.append(atual)
    if len(out) > linhas:
        out = out[:linhas]
        u = out[-1]
        while d.textlength(u + "…", font=fonte) > largura:
            u = u[:-1]
        out[-1] = u.rstrip() + "…"
    return out


def _espacado(d, xy, txt, fonte, cor, esp, centro=False):
    larg = sum(d.textlength(c, font=fonte) + esp for c in txt) - esp
    x, y = xy
    if centro:
        x -= larg / 2
    for c in txt:
        d.text((x, y), c, font=fonte, fill=cor)
        x += d.textlength(c, font=fonte) + esp


def titulo_do_mes(hoje: date | None = None) -> str:
    d = hoje or date.today()
    if d.month == 11: return "Oferta de Black"
    if d.month == 12 and d.day <= 25: return "Achadinho de Natal"
    if (d.month == 12 and d.day >= 26) or (d.month == 1 and d.day == 1): return "Achadinho de Réveillon"
    return "Achadinho do dia"


def gerar(o: dict, foto: Image.Image | None, titulo: str | None = None) -> bytes:
    titulo = titulo or titulo_do_mes()
    preta = titulo in ("Oferta de Black", "Achadinho de Réveillon")
    T = (dict(bg1=(22, 16, 15), bg2=(0, 0, 0), topo=OURO, marca=NUDE, titulo=OURO, cartao=NUDE, borda=OURO, rodape=NUDE, caixa=NUDE)
         if preta else
         dict(bg1=(246, 223, 224), bg2=(239, 207, 211), topo=VINHO, marca=VINHO, titulo=VINHO, cartao="#ffffff", borda=None,
              rodape="#3b1220", caixa="#ffffff"))
    # fundo em degradê
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(T["bg1"], T["bg2"])))
    # topo: logo + nome
    logo = Image.open(PASTA / "logo-lella-512.png").convert("RGB").crop((120, 45, 365, 290)).resize((124, 124))
    masc = Image.new("L", (124, 124), 0); ImageDraw.Draw(masc).ellipse((0, 0, 123, 123), fill=255)
    img.paste(logo, (48, 58), masc)
    d.ellipse((48, 58, 172, 182), outline=OURO, width=5)
    _espacado(d, (200, 78), "LELLABEAUTY", _fonte("CormorantGaramond.ttf", 44, b"Bold"), T["marca"], 9)
    _espacado(d, (202, 132), "ACHADINHOS DE BELEZA", _fonte("Inter.ttf", 20, b"SemiBold"), T["marca"], 6)
    d.rounded_rectangle((836, 92, 1032, 144), 26, outline=T["topo"], width=3)
    _espacado(d, (934, 108), "PUBLICIDADE", _fonte("Inter.ttf", 19, b"Bold"), T["topo"], 3, centro=True)
    ft = _fonte("GreatVibes.ttf", 138)
    d.text((W / 2, 330), titulo, font=ft, fill=T["titulo"], anchor="ms")
    # cartão com sombra
    cx, cy, cw, ch = 50, 380, 980, 1180
    sombra = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sombra).rounded_rectangle((cx, cy + 18, cx + cw, cy + ch + 18), 64, fill=110)
    sombra = sombra.filter(ImageFilter.GaussianBlur(30))
    img.paste(Image.new("RGB", (W, H), (40, 8, 18)), (0, 0), sombra.point(lambda v: int(v * 0.6)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((cx, cy, cx + cw, cy + ch), 64, fill=T["cartao"], outline=T["borda"], width=4 if T["borda"] else 0)
    # foto do produto bem grande; o fundo branco some na cor do cartão ("multiply")
    fx, fy, fw, fh = 100, 420, 880, 680
    if foto is not None:
        f = foto.convert("RGB")
        # corta a borda branca em volta do produto e amplia pra ocupar o espaço todo
        caixa = ImageChops.difference(f, Image.new("RGB", f.size, "white")).convert("L").point(lambda v: 255 if v > 18 else 0).getbbox()
        if caixa:
            m = 12
            f = f.crop((max(0, caixa[0] - m), max(0, caixa[1] - m), min(f.width, caixa[2] + m), min(f.height, caixa[3] + m)))
        k = min(fw / f.width, fh / f.height)
        f = f.resize((max(1, int(f.width * k)), max(1, int(f.height * k))), Image.LANCZOS)
        px, py = fx + (fw - f.width) // 2, fy + (fh - f.height) // 2
        base = img.crop((px, py, px + f.width, py + f.height))
        img.paste(ImageChops.multiply(base, f), (px, py))
    else:
        d.rounded_rectangle((fx, fy, fx + fw, fy + fh), 30, fill="#f6e6e6")
    d = ImageDraw.Draw(img)
    # nome
    fn = _fonte("Inter.ttf", 50, b"Bold")
    for i, ln in enumerate(_quebrar(d, o.get("nome", ""), fn, 880, 2)):
        d.text((100, 1170 + i * 60), ln, font=fn, fill="#3b1220", anchor="ls")
    # De / desconto
    y = 1295
    if o.get("preco_original"):
        fd = _fonte("Inter.ttf", 44, b"SemiBold")
        t = _brl(o["preco_original"]); w = d.textlength(t, font=fd)
        d.text((100, y), t, font=fd, fill="#8a6f75", anchor="ls"); d.rectangle((100, y - 17, 100 + w, y - 13), fill="#8a6f75")
        if o.get("desconto"):
            d.text((100 + w + 24, y), f"-{o['desconto']}%", font=_fonte("Inter.ttf", 40, b"ExtraBold"), fill=VINHO, anchor="ls")
        y += 24
    # preço
    fp = _fonte("Inter.ttf", 104, b"ExtraBold")
    pt = _brl(o.get("preco") or 0); pw = d.textlength(pt, font=fp) + 70
    d.rounded_rectangle((100, y, 100 + pw, y + 136), 24, fill=VINHO)
    d.text((135, y + 106), pt, font=fp, fill=CREME, anchor="ls")
    if o.get("cupom"):
        fc = _fonte("Inter.ttf", 32, b"Bold"); ct = "CUPOM " + o["cupom"]; cw2 = d.textlength(ct, font=fc) + 48
        cabe = 100 + pw + 24 + cw2 <= 980
        cxp, cyp = (100 + pw + 24, y + 34) if cabe else (100, y + 152)
        d.rounded_rectangle((cxp, cyp, cxp + cw2, cyp + 68), 34, outline=VINHO, width=3)
        d.text((cxp + 24, cyp + 46), ct, font=fc, fill=VINHO, anchor="ls")
    # espaço do adesivo do link
    d.text((W / 2, 1625), "TOQUE NO LINK ABAIXO PARA COMPRAR", font=_fonte("Inter.ttf", 30, b"Bold"), fill=T["topo"], anchor="ms")
    d.rounded_rectangle((140, 1655, 940, 1780), 26, fill=T["caixa"])
    d.text((W / 2, 1733), "@LELLABEAUTY.ACHADINHOS", font=_fonte("Inter.ttf", 44, b"ExtraBold"), fill=VINHO, anchor="ms")
    d.text((W / 2, 1860), "A promoção pode acabar a qualquer momento!", font=_fonte("Inter.ttf", 36, b"Medium"), fill=T["rodape"], anchor="ms")
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82, optimize=True)
    return buf.getvalue()


if __name__ == "__main__":
    teste = Image.new("RGB", (600, 800), "white")
    ImageDraw.Draw(teste).rounded_rectangle((200, 80, 400, 720), 40, fill="#2aa7b8")
    o = {"nome": "Firmador Pró Colágeno Sallve 30g Todo Tipo De Pele Dia/noite", "preco": 56.7, "preco_original": 109.9,
         "desconto": 48, "cupom": "PROMOBELEZA"}
    Path("saida").mkdir(exist_ok=True)
    Path("saida/story-teste.jpg").write_bytes(gerar(o, teste))
    print(len(gerar(o, teste)) // 1024, "KB")
