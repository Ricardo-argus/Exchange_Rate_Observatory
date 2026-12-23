import os
import pandas as pd
import numpy as np
import sqlalchemy as sa
import seaborn as sns
from include.scripts.ingestao_moeda import _database_engine
import matplotlib.pyplot as plt


# Database connection for PostgreSQL and engine creation
engine = _database_engine()

# function to generate line and histogram graphs for exchange rates
def graph_py(output_dir="/opt/airflow/output_charts"):

    os.makedirs(output_dir, exist_ok=True)

    # Fetch exchange rate data from the database only EURO & Dolar
    exchange_rate_obj = pd.read_sql("SELECT * FROM public.cambio_eur_usd  WHERE tipoboletim = 'FECHAMENTO'ORDER BY id DESC", engine)

    #line plot for dollar selling rate over time
    sns.lineplot(data=exchange_rate_obj, x="data_publicacao", y="cotacao_venda_dol")
    plt.title("Cotação de Venda do Dólar ao longo do tempo")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "cotacao_vendadol.png"))
    plt.close()

    #Histogram for the variation in currency purchase rate

    sns.histplot(exchange_rate_obj["variacao_compra_moeda"], bins=30, kde=True)
    plt.title("Distribuição da variação de compra da moeda")
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "hist_variacao.png"))
    plt.close()

    # Fetch libra exchange rate data from the database and closed bulletin only
    libra_cambio = pd.read_sql("SELECT * FROM public.gold_cambio WHERE currency_code_id = 3 AND bulletin_id = 2 ORDER BY id DESC", engine)

    #line plot for GBP exchange rate over time
    sns.lineplot(data=libra_cambio, x="data_publicacao", y="cotacao_venda")
    plt.title("Cotação de Venda libra ao longo do tempo")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "cotacao_venda_libra.png"))
    plt.close()

    #Histogram for the variation in GBP purchase rate
    sns.histplot(libra_cambio["variacao_compra"], bins=30, kde=True)
    plt.title("Distribuição da variação de compra da libra")
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "hist_variacao_libra.png"))
    plt.close()

    # Fetch Franco suico exchange rate data from the database and closed bulletin only
    franco_suico_cambio = pd.read_sql("SELECT * FROM public.gold_cambio WHERE currency_code_id = 7 AND bulletin_id = 2 ORDER BY id DESC", engine)

    #line plot for CHF exchange rate over time
    sns.lineplot(data=franco_suico_cambio, x="data_publicacao", y="cotacao_venda")
    plt.title("Cotação de Venda franco suíço ao longo do tempo")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "cotacao_venda_franco_suico.png"))
    plt.close()

    #Histogram for the variation in CHF purchase rate
    sns.histplot(franco_suico_cambio["variacao_compra"], bins=30, kde=True)
    plt.title("Distribuição da variação de compra do franco suíço")
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "hist_variacao_franco_suico.png"))
    plt.close()

# function to generate bar graphs for monthly average exchange rates
def graph_sql(output_dir="/opt/airflow/output_charts"):

    os.makedirs(output_dir, exist_ok=True)

    # Fetch monthly average exchange rates for USD and EUR from the database with closed bulletin only
    query_sql = """
        SELECT DATE_TRUNC('month', data_publicacao) AS mes,
            AVG(cotacao_venda_dol) AS media_dolar,
            AVG(cotacao_venda_euro) AS media_euro
        FROM public.cambio_eur_usd
        WHERE data_publicacao >= '2025-09-01'
        AND tipoboletim = 'FECHAMENTO'
        GROUP by mes
        ORDER BY mes
    """
    exchange_rate_obj = pd.read_sql(query_sql, engine)

    # Format the 'mes' column to display only Year-Month
    exchange_rate_obj["mes"] = pd.to_datetime(exchange_rate_obj["mes"]).dt.strftime("%Y-%m")

    # Plot the bar graph for monthly average exchange rates
    ax = exchange_rate_obj.plot(x="mes", y=["media_dolar", "media_euro"], kind="bar", xlabel="")
    
    plt.title("Média mensal das cotações de venda (USD vs EUR)")
    plt.xticks(rotation=45, ha="right")
    plt.tight_layout()
    plt.savefig(os.path.join(output_dir, "grafico_medias_mensais.png"))
    plt.close()