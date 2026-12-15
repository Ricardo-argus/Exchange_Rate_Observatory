from include.scripts.ingestao_moeda import ingest_currency_data

# Function to ingest EUR currency data
def ingest_euro_data(start_date=None, end_date=None, bulletin="TODOS"):
    return ingest_currency_data(
        "EUR",
        start_date=start_date,
        end_date=end_date,
        bulletin=bulletin,
    )