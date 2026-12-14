"""Vídeo vertical do TikTok (1080 × 1920, ~16 s) com 3 achadinhos, no visual da Lella Beauty.

Abertura (2 s) -> cada produto (arte do Story, 4 s com zoom suave) -> fechamento "link na bio" (2,5 s).
Sem música: ela escolhe uma música em alta no próprio TikTok (dá mais alcance).
"""
import base64
import io
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

import story

W, H, FPS = 1080, 1920, 30


def _foto(o: dict):
    f = str(o.get("foto") or "")
    try:
        if f.startswith("data:"):
            dados = base64.b64decode(f.split(",", 1)[1])
        elif f.startswith("https://"):
            with urllib.request.urlopen(urllib.request.Request(f, headers={"User-Agent": "lella-robo"}), timeout=30) as r:
                dados = r.read()
        else:
            return None
        return Image.open(io.BytesIO(dados)).convert("RGB")
    except Exception:
        return None


def _cartao(linhas: list, rodape: str = "") -> Image.Image:
    """Cartão rosé com texto centralizado (abertura e fechamento)."""
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip((246, 223, 224), (239, 207, 211))))
    y = H // 2 - sum(int(t * 1.25) for _, t, _, _ in linhas) // 1 // 2 - 60
    for txt, tam, cor, script in linhas:
        f = story._fonte("GreatVibes.ttf", tam) if script else story._fonte("CormorantGaramond.ttf", tam, b"Bold")
        w = d.textlength(txt, font=f)
        d.text(((W - w) / 2, y), txt, font=f, fill=cor)
        y += int(tam * 1.25)
    if rodape:
        f = story._fonte("Inter.ttf", 46, b"Bold")
        w = d.textlength(rodape, font=f)  # noqa
        d.rounded_rectangle(((W - w) / 2 - 40, H - 420, (W + w) / 2 + 40, H - 320), 50, fill=story.VINHO)
        d.text(((W - w) / 2, H - 398), rodape, font=f, fill="#ffffff")
    return img


def gerar(ofertas: list, saida: Path, titulo: str | None = None) -> Path:
    titulo = titulo or story.titulo_do_mes()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        cenas = []   # (arquivo, segundos, zoom)
        _cartao([(f"{len(ofertas)} achadinhos", 150, story.VINHO, True), ("DE BELEZA", 96, story.VINHO, False),
                 ("em promoção hoje", 60, "#3b1220", False)]).save(tmp / "0.png"); cenas.append(("0.png", 2.0, False))
        for i, o in enumerate(ofertas, 1):
            Image.open(io.BytesIO(story.gerar(o, _foto(o), titulo))).convert("RGB").save(tmp / f"{i}.png")
            cenas.append((f"{i}.png", 4.0, True))
        _cartao([("Link de todos", 140, story.VINHO, True), ("NA BIO", 110, story.VINHO, False),
                 ("Preços conferidos hoje.", 52, "#3b1220", False), ("Podem mudar a qualquer momento.", 42, "#7d5f66", False)],
                "Entre no Grupo VIP").save(tmp / "fim.png"); cenas.append(("fim.png", 2.5, False))
        juntar(tmp, cenas, saida)
    return saida


def juntar(tmp: Path, cenas: list, saida) -> Path:
    """Junta as cenas (arquivo, segundos, zoom) num mp4 vertical."""
    partes = []
    for n, (arq, seg, zoom) in enumerate(cenas):
        out = tmp / f"p{n}.mp4"
        q = int(seg * FPS)
        vf = (f"scale=2160:-1,zoompan=z='min(1+0.0009*on,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={q}:s={W}x{H}:fps={FPS}"
              if zoom else f"scale={W}:{H},fps={FPS}")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", str(tmp / arq), "-t", str(seg),
                        "-vf", vf + ",format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)], check=True)
        partes.append(out)
    lista = tmp / "lista.txt"
    lista.write_text("".join(f"file '{p}'\n" for p in partes))
    saida = Path(saida)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(saida)], check=True)
    return saida
