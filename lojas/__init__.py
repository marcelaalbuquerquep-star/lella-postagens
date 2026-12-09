from dataclasses import dataclass, field


@dataclass
class Produto:
    """Formato único de produto, igual para todas as lojas."""
    loja: str                 # "shopee", "mercadolivre", "amazon"
    id: str
    nome: str
    preco: float
    preco_original: float | None
    nota: float
    vendas: int
    imagem: str
    link_afiliado: str
    loja_nome: str
    selo: str | None          # ex: "Shopee Mall", "MercadoLíder Platinum"; None = sem selo
    comissao_pct: float = 0.0
    extras: dict = field(default_factory=dict)

    @property
    def desconto_pct(self) -> int:
        if not self.preco_original or self.preco_original <= self.preco:
            return 0
        return round((1 - self.preco / self.preco_original) * 100)
