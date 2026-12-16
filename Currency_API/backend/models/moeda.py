from typing import Dict, List

# List of available currencies
MOEDAS_DISPONIVEIS: List[Dict[str, str]] = [
    {"codigo": "USD", "nome": "Dólar dos Estados Unidos"},
    {"codigo": "EUR", "nome": "Euro"},
    {"codigo": "GBP", "nome": "Libra Esterlina"},
    {"codigo": "AUD", "nome": "Dólar Australiano"},
    {"codigo": "CAD", "nome": "Dólar Canadense"},
    {"codigo": "JPY", "nome": "Iene Japonês"},
    {"codigo": "CHF", "nome": "Franco Suíço"},
    {"codigo": "DKK", "nome": "Coroa Dinamarquesa"},
    {"codigo": "SEK", "nome": "Coroa Sueca"},
    {"codigo": "NOK", "nome": "Coroa Norueguesa"}
]
# List of available bulletins
BOLETINS_DISPONIVEIS: List[str] = ["TODOS", "Abertura", "Fechamento", "Intermediário"]