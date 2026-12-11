"""Guarda histórico de preços e de posts (arquivo historico.db).

Serve para:
- não repetir o mesmo produto em poucos dias
- detectar "promoção falsa" (preço subiu antes do desconto)
"""
import sqlite3
import statistics
from datetime import datetime, timedelta
from pathlib import Path

ARQUIVO = Path(__file__).parent / "historico.db"


class Historico:
    def __init__(self, arquivo=ARQUIVO):
        self.db = sqlite3.connect(arquivo)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS precos (loja TEXT, id TEXT, preco REAL, quando TEXT);
            CREATE TABLE IF NOT EXISTS postados (loja TEXT, id TEXT, quando TEXT);
            CREATE INDEX IF NOT EXISTS ix_precos ON precos (loja, id);
            CREATE INDEX IF NOT EXISTS ix_postados ON postados (loja, id);
        """)

    def registrar_preco(self, p):
        self.db.execute("INSERT INTO precos VALUES (?,?,?,?)",
                        (p.loja, p.id, p.preco, datetime.now().isoformat()))

    def preco_mediano_30d(self, p) -> float | None:
        desde = (datetime.now() - timedelta(days=30)).isoformat()
        linhas = self.db.execute(
            "SELECT preco FROM precos WHERE loja=? AND id=? AND quando>=?",
            (p.loja, p.id, desde)).fetchall()
        return statistics.median(r[0] for r in linhas) if len(linhas) >= 3 else None

    def menor_preco_30d_bruto(self, p) -> float | None:
        """Menor preço visto em 30 dias, sem exigir histórico mínimo."""
        desde = (datetime.now() - timedelta(days=30)).isoformat()
        r = self.db.execute("SELECT MIN(preco), COUNT(*) FROM precos WHERE loja=? AND id=? AND quando>=?",
                            (p.loja, p.id, desde)).fetchone()
        return r[0] if r[1] and r[1] >= 2 else None

    def menor_preco_30d(self, p) -> float | None:
        desde = (datetime.now() - timedelta(days=30)).isoformat()
        # Só afirma "menor preço" com pelo menos 7 dias de histórico
        r = self.db.execute(
            "SELECT MIN(preco), MIN(quando), COUNT(*) FROM precos WHERE loja=? AND id=? AND quando>=?",
            (p.loja, p.id, desde)).fetchone()
        if not r[2] or r[2] < 3 or datetime.fromisoformat(r[1]) > datetime.now() - timedelta(days=7):
            return None
        return r[0]

    def preco_referencia(self, p) -> float | None:
        """Maior preço visto nos últimos 30 dias, só se houver 7+ dias de histórico.
        É o único 'De R$' que o robô pode afirmar com segurança."""
        desde = (datetime.now() - timedelta(days=30)).isoformat()
        r = self.db.execute(
            "SELECT MAX(preco), MIN(quando), COUNT(*) FROM precos WHERE loja=? AND id=? AND quando>=?",
            (p.loja, p.id, desde)).fetchone()
        if not r[2] or r[2] < 3 or datetime.fromisoformat(r[1]) > datetime.now() - timedelta(days=7):
            return None
        return r[0] if r[0] and r[0] >= p.preco * 1.05 else None

    def postado_recentemente(self, p, dias: int) -> bool:
        desde = (datetime.now() - timedelta(days=dias)).isoformat()
        return self.db.execute(
            "SELECT 1 FROM postados WHERE loja=? AND id=? AND quando>=?",
            (p.loja, p.id, desde)).fetchone() is not None

    def marcar_postado(self, p):
        self.db.execute("INSERT INTO postados VALUES (?,?,?)",
                        (p.loja, p.id, datetime.now().isoformat()))

    def salvar(self):
        self.db.commit()
