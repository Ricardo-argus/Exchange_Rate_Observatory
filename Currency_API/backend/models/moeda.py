from typing import Dict, List

# List of available currencies
MOEDAS_DISPONIVEIS: List[Dict[str, str]] = [
    {"codigo": "USD", "nome": "Dólar dos Estados Unidos"},
    {"codigo": "EUR", "nome": "Euro"},
    {"codigo": "GBP", "nome": "Libra Esterlina"},
]
# List of available bulletins
BOLETINS_DISPONIVEIS: List[str] = ["TODOS", "Abertura", "Fechamento", "Intermediário"]