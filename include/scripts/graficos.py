import os
import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
import sqlalchemy as sa
from include.scripts.ingestao_moeda import _database_engine

# Use the Agg backend for matplotlib to enable rendering without a display (useful for server environments)
matplotlib.use("Agg")

DEFAULT_OUTPUT_DIR = "/opt/airflow/output_charts"

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

# Currencies rendered by graph_py: (code, label with article used in titles, file suffix)
MOEDAS_GRAFICOS = [
    ("USD", "do dólar", "dolar"),
    ("EUR", "do euro", "euro"),
    ("GBP", "da libra", "libra"),
    ("CHF", "do franco suíço", "franco_suico"),
]

# Closing quotes from the gold layer, resolved through the dimensions instead of hardcoded IDs
CLOSING_QUOTES_QUERY = sa.text(
    "SELECT g.data_publicacao, g.hora_publicacao, g.cotacao_compra, g.cotacao_venda "
    "FROM gold_cambio g "
    "JOIN currency_dimension c ON c.currency_code_id = g.currency_code_id "
    "JOIN bulletin_dimension b ON b.bulletin_id = g.bulletin_id "
    "WHERE c.currency_code = :currency AND b.bulletin_type = 'FECHAMENTO' "
    "ORDER BY g.data_publicacao, g.hora_publicacao"
)

# Set the Seaborn theme for all plots
sns.set_theme(style="whitegrid")

# Functions for loading, processing, and plotting currency exchange rate data
def _load_closing_quotes(engine, currency):
    with engine.connect() as connection:
        quotes = pd.read_sql(CLOSING_QUOTES_QUERY, connection, params={"currency": currency})

    # Convert the publication date to a datetime object and ensure numeric types for the exchange rates
    quotes["data_publicacao"] = pd.to_datetime(quotes["data_publicacao"])
    quotes["cotacao_compra"] = quotes["cotacao_compra"].astype(float)
    quotes["cotacao_venda"] = quotes["cotacao_venda"].astype(float)

    # Keep a single closing quote per day (the latest one published)
    quotes = quotes.drop_duplicates(subset=["data_publicacao"], keep="last")
    return quotes.reset_index(drop=True)

# Function to calculate the daily percentage variation of a specified column in the quotes DataFrame
def _daily_variation_pct(quotes, column="cotacao_venda"):
    # Percentage change between consecutive closing quotes; the first day has no previous value
    return (quotes[column].pct_change() * 100).dropna()

# Function to save a plot to the specified output directory with the given filename
def _save(fig, output_dir, filename):
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, filename), dpi=120)
    plt.close(fig)


# Function to plot the closing exchange rates over time
def _plot_line(quotes, label, output_dir, filename):
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(quotes["data_publicacao"], quotes["cotacao_venda"], linewidth=1.2)
    ax.set_title("Cotação de venda {} (fechamento PTAX)".format(label))
    ax.set_xlabel("")
    ax.set_ylabel("R$")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%Y"))
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    _save(fig, output_dir, filename)


# Function to plot the histogram of daily percentage variations
def _plot_variation_histogram(quotes, label, output_dir, filename):

    # Calculate the daily percentage variation of the closing exchange rates
    variation = _daily_variation_pct(quotes)

    # Create the histogram plot for the daily percentage variations
    fig, ax = plt.subplots(figsize=(10, 5))

    # Check if there is sufficient data to plot the histogram
    if variation.empty:
        ax.text(0.5, 0.5, "Dados insuficientes", ha="center", va="center", transform=ax.transAxes)
    else:
        sns.histplot(variation, bins=50, kde=True, ax=ax)
        mean, std = variation.mean(), variation.std()
        ax.axvline(0, color="black", linewidth=1)
        ax.axvline(mean, color="red", linestyle="--", linewidth=1.2,
                   label="média = {:.3f}%".format(mean))
        ax.axvspan(mean - std, mean + std, color="red", alpha=0.08,
                   label="±1 desvio padrão ({:.3f}%)".format(std))
        ax.legend()

    # Set the title, labels, and save the histogram plot
    ax.set_title("Distribuição da variação diária da cotação de venda {} (fechamento)".format(label))
    ax.set_xlabel("Variação diária (%)")
    ax.set_ylabel("Dias")
    _save(fig, output_dir, filename)


# Function to plot the year-over-year monthly average exchange rates
def _plot_year_over_year(quotes, label, output_dir, filename):

    # Calculate the monthly average exchange rates for each year and month
    monthly = (
        quotes.assign(ano=quotes["data_publicacao"].dt.year, mes=quotes["data_publicacao"].dt.month)
        .groupby(["ano", "mes"], as_index=False)["cotacao_venda"].mean()
    )
    pivot = monthly.pivot(index="mes", columns="ano", values="cotacao_venda").reindex(range(1, 13))


    # Calculate the year-over-year variation based on the same month of the previous year
    yoy = (pivot / pivot.shift(1, axis=1) - 1) * 100
    yoy = yoy.drop(columns=pivot.columns[:1])

    # Create the figure and axes for the level and year-over-year plots
    fig, (ax_level, ax_yoy) = plt.subplots(2, 1, figsize=(13, 9), sharex=True)
    palette = sns.color_palette("viridis", n_colors=len(pivot.columns))

    # Plot the monthly average exchange rates for each year (level plot)
    for color, year in zip(palette, pivot.columns):
        ax_level.plot(pivot.index, pivot[year], marker="o", color=color, label=str(year))
    ax_level.set_title("Comparação ano a ano — média mensal da cotação de venda {}".format(label))
    ax_level.set_ylabel("R$ (média mensal)")
    ax_level.legend(title="Ano", loc="upper left", bbox_to_anchor=(1.01, 1))

    # Plot the year-over-year variation for each month (yoy plot)
    if yoy.columns.empty:
        ax_yoy.text(0.5, 0.5, "É necessário mais de um ano de dados", ha="center", va="center",
                    transform=ax_yoy.transAxes)
    else:
        width = 0.8 / len(yoy.columns)
        offsets = [(i - (len(yoy.columns) - 1) / 2) * width for i in range(len(yoy.columns))]

        # Plot the year-over-year variation as a bar chart for each month
        for offset, color, year in zip(offsets, palette[1:], yoy.columns):
            ax_yoy.bar(yoy.index + offset, yoy[year], width=width, color=color,
                       label="{} vs {}".format(year, year - 1))
        ax_yoy.axhline(0, color="black", linewidth=1)
        ax_yoy.legend(loc="upper left", bbox_to_anchor=(1.01, 1))

    # Set the title, labels, and x-axis ticks for the year-over-year plot
    ax_yoy.set_title("Variação em relação ao mesmo mês do ano anterior")
    ax_yoy.set_ylabel("Variação (%)")
    ax_yoy.set_xticks(range(1, 13))
    ax_yoy.set_xticklabels(MESES)
    _save(fig, output_dir, filename)


# Function to generate line, histogram and year-over-year graphs for exchange rates
def graph_py(output_dir=DEFAULT_OUTPUT_DIR):

    os.makedirs(output_dir, exist_ok=True)
    engine = _database_engine()

    try:
        quotes_by_currency = {
            code: _load_closing_quotes(engine, code) for code, _, _ in MOEDAS_GRAFICOS
        }
    finally:
        engine.dispose()

    # Generate line and histogram graphs for each currency in MOEDAS_GRAFICOS
    for code, label, suffix in MOEDAS_GRAFICOS:
        quotes = quotes_by_currency[code]
        if quotes.empty:
            continue
        _plot_line(quotes, label, output_dir, "cotacao_venda_{}.png".format(suffix))
        _plot_variation_histogram(quotes, label, output_dir, "hist_variacao_{}.png".format(suffix))

    # Generate year-over-year graphs for USD and EUR
    for code in ("USD", "EUR"):
        quotes = quotes_by_currency[code]
        if quotes.empty:
            continue
        label, suffix = next((label, suffix) for c, label, suffix in MOEDAS_GRAFICOS if c == code)
        _plot_year_over_year(quotes, label, output_dir, "ano_a_ano_{}.png".format(suffix))


# Function to generate bar graphs for monthly average exchange rates
def graph_sql(output_dir=DEFAULT_OUTPUT_DIR):

    os.makedirs(output_dir, exist_ok=True)

    # Monthly average closing rates for USD and EUR over the last 12 months
    query_sql = """
        SELECT DATE_TRUNC('month', data_publicacao) AS mes,
            AVG(cotacao_venda_dol) AS media_dolar,
            AVG(cotacao_venda_euro) AS media_euro
        FROM public.cambio_eur_usd
        WHERE data_publicacao >= DATE_TRUNC('month', CURRENT_DATE) - INTERVAL '11 months'
        AND tipoboletim = 'FECHAMENTO'
        GROUP BY mes
        ORDER BY mes
    """

    # Execute the SQL query to retrieve the monthly average exchange rates
    engine = _database_engine()
    try:
        exchange_rate_obj = pd.read_sql(query_sql, engine)
    finally:
        engine.dispose()

    # Format the month column for display on the x-axis of the bar chart
    exchange_rate_obj["mes"] = pd.to_datetime(exchange_rate_obj["mes"]).dt.strftime("%m/%Y")

    # Create the bar chart for monthly average exchange rates
    fig, ax = plt.subplots(figsize=(12, 5))
    exchange_rate_obj.plot(x="mes", y=["media_dolar", "media_euro"], kind="bar", ax=ax,
    color=["#2a9d8f", "#264653"], xlabel="")
    ax.set_title("Média mensal das cotações de venda — últimos 12 meses (USD vs EUR)")
    ax.set_ylabel("R$")
    ax.legend(["Dólar", "Euro"], loc="upper left", bbox_to_anchor=(1.01, 1))
    for container in ax.containers:
        ax.bar_label(container, fmt="%.2f", fontsize=8, padding=2)
    plt.setp(ax.get_xticklabels(), rotation=45, ha="right")
    _save(fig, output_dir, "grafico_medias_mensais.png")
