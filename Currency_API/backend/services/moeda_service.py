from backend.models.moeda import BOLETINS_DISPONIVEIS, MOEDAS_DISPONIVEIS

# Service for managing available currencies and bulletins
def listar_moedas():
    return {
        "moedas": MOEDAS_DISPONIVEIS,
        "boletins": BOLETINS_DISPONIVEIS,
    }