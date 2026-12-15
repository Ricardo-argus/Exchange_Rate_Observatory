from include.scripts.ingestao_moeda import ingest_currency_data

# Function to ingest GBP currency data
def ingest_gbp_data(start_date=None, end_date=None, bulletin="TODOS"):
    return ingest_currency_data(
        "GBP", 
        start_date=start_date, 
        end_date=end_date, 
        bulletin=bulletin,
    )