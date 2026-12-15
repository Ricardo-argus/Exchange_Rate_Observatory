from typing import Dict, List


MOEDAS_DISPONIVEIS: List[Dict[str, str]] = [
    {"codigo": "USD", "nome": "Dólar dos Estados Unidos"},
    {"codigo": "EUR", "nome": "Euro"},
    {"codigo": "GBP", "nome": "Libra Esterlina"},
]

BOLETINS_DISPONIVEIS: List[str] = ["TODOS", "Abertura", "Fechamento", "Intermediário"]