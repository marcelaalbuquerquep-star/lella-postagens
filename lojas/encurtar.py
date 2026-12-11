"""Encurta links (TinyURL; se falhar, is.gd). Guarda no histórico pra não encurtar o mesmo link duas vezes."""
import urllib.parse
import urllib.request

SERVICOS = [
    "https://tinyurl.com/api-create.php?url={}",
    "https://is.gd/create.php?format=simple&url={}",
]


def encurtar(url: str, db=None) -> str:
    if not url or len(url) < 40:
        return url
    if db is not None:
        db.execute("CREATE TABLE IF NOT EXISTS links (longo TEXT PRIMARY KEY, curto TEXT)")
        r = db.execute("SELECT curto FROM links WHERE longo=?", (url,)).fetchone()
        if r:
            return r[0]
    for modelo in SERVICOS:
        try:
            req = urllib.request.Request(modelo.format(urllib.parse.quote(url, safe="")), headers={"User-Agent": "lella-robo"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                curto = resp.read().decode().strip()
            if curto.startswith("https://") and len(curto) < 40:
                if db is not None:
                    db.execute("INSERT OR REPLACE INTO links VALUES (?,?)", (url, curto))
                return curto
        except Exception as e:
            print(f"  ⚠️  encurtador falhou ({str(e)[:40]})")
    return url
