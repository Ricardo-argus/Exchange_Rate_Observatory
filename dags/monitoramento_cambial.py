from datetime import date, datetime, timedelta
from airflow import DAG
from airflow.exceptions import AirflowSkipException
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator
from airflow.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.utils.task_group import TaskGroup
from airflow.utils.trigger_rule import TriggerRule
from include.scripts.dimensao_bulletin import process_bronze_bulletins, process_bulletin_data
from include.scripts.dimensao_currency import process_currency_type_data
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, ingest_currency_data
from include.scripts.processamento_gold import process_gold_data
from include.scripts.processamento_moeda import process_silver_data
from include.scripts.variacoes_cambio import joins_cambio


# Each scheduled run re-reads the last days so missed runs, weekends and holidays are
# recovered automatically (ingestion and Silver/Gold upserts are idempotent)
LOOKBACK_DAYS = 7


# Functions for handling DAG run configuration and currency ingestion
def _run_conf(context):
    dag_run = context.get("dag_run")
    return getattr(dag_run, "conf", None) or {}


# Ingestion window: conf dates (manual/API runs) or the run's data interval plus the lookback
def _ingestion_window(context):
    conf = _run_conf(context)
    today = date.today()

    interval_end = context.get("data_interval_end")
    end = min(interval_end.date(), today) if interval_end else today

    interval_start = context.get("data_interval_start")
    start = min(interval_start.date(), end) if interval_start else end
    start -= timedelta(days=int(conf.get("lookback_days", LOOKBACK_DAYS)))

    return conf.get("start_date", start.isoformat()), conf.get("end_date", end.isoformat())


# Silver/Gold start date: None (full refresh) only when explicitly requested via conf
def _processing_start(context):
    if _run_conf(context).get("full_refresh"):
        return None
    return _ingestion_window(context)[0]

# Function to ingest currency data for a specific currency if selected in the DAG run configuration
def _ingest(currency, **context):

    conf = _run_conf(context)

    if currency not in conf.get("currencies", list(TABLES_BY_CURRENCY)):
        raise AirflowSkipException("{} não selecionada para esta execução".format(currency))
    
    start_date, end_date = _ingestion_window(context)

    return ingest_currency_data(
        currency, start_date=start_date,
        end_date=end_date, bulletin=conf.get("bulletin", "TODOS"),
    )


# Process Silver incrementally from the ingestion window start
def _process_silver(**context):
    return process_silver_data(start_date=_processing_start(context))


# Process Gold from the same start Silver effectively used (Silver may force a full refresh)
def _process_gold(**context):
    silver_result = context["ti"].xcom_pull(task_ids="silver_cambio")
    if silver_result is not None:
        start_date = silver_result.get("start_date")
    else:
        start_date = _processing_start(context)
    return process_gold_data(start_date=start_date)

# Function to join selected currencies for exchange rate comparison
def join_selected_currencies(**context):

    currencies = set(_run_conf(context).get("currencies", list(TABLES_BY_CURRENCY)))

    if not {"USD", "EUR"}.issubset(currencies):
        raise AirflowSkipException("A comparação cambial requer USD e EUR.")
    return joins_cambio()

# DAG definition for monitoring exchange rates
with DAG(
    dag_id="monitoramento_cambial",
    start_date=datetime(2022, 1, 1),
    schedule_interval="@daily",
    catchup=False,
    max_active_runs=1,
    default_args={"retries": 2, "retry_delay": timedelta(minutes=5)},
) as dag:
    
    ingest_tasks = [
        PythonOperator(task_id="ingestao_{}".format(code.lower()),
                       python_callable=_ingest, op_kwargs={"currency": code})
        for code in TABLES_BY_CURRENCY
    ]

    # Task group for processing dimension tables
    with TaskGroup("dimensoes") as dimensoes:
        currency_tasks = [
            PythonOperator(task_id="currency_{}".format(code.lower()),
                           python_callable=process_currency_type_data,
                           op_args=[code])
            for code in TABLES_BY_CURRENCY
        ]
        bulletin_tasks = [
            PythonOperator(task_id="bulletin_{}".format(name.lower()),
                           python_callable=process_bulletin_data, op_args=[name])
            for name in ("Abertura", "Fechamento", "Intermediário")
        ]
        bronze_bulletins = PythonOperator(
            task_id="bulletins_bronze", python_callable=process_bronze_bulletins
        )
        for before, after in zip(currency_tasks, currency_tasks[1:]):
            before >> after
        for before, after in zip(bulletin_tasks, bulletin_tasks[1:]):
            before >> after
        bulletin_tasks[-1] >> bronze_bulletins

    # Task for processing silver-level exchange rate data
    silver_task = PythonOperator(task_id="silver_cambio", python_callable=_process_silver)

    # Task for processing gold-level exchange rate data
    gold_task = PythonOperator(task_id="gold_cambio", python_callable=_process_gold)

    # Task for joining selected currencies for exchange rate comparison
    join_task = PythonOperator(task_id="join_cambial", python_callable=join_selected_currencies)

    # Task group for running dbt processes
    with TaskGroup("dbt_process") as dbt_process:

    # Execute all dbt models
        rodar_dbt = BashOperator(
            task_id="dbt_run",
            bash_command="dbt run --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt --target-path /tmp/dbt_target_airflow --log-path /tmp/dbt_logs_airflow",
        )

    # Execute all dbt tests
        teste_models = BashOperator(
            task_id="dbt_test",
            bash_command="dbt test --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt --target-path /tmp/dbt_target_airflow --log-path /tmp/dbt_logs_airflow",
        )

    # Generate dbt documentation
        criar_dag_models = BashOperator(
            task_id="dbt_dag",
            bash_command="dbt docs generate --project-dir /opt/airflow/include/analysys_dbt --profiles-dir /opt/airflow/include/analysys_dbt --target-path /tmp/dbt_target_airflow --log-path /tmp/dbt_logs_airflow",
        )

    # Dependências
    rodar_dbt >> teste_models >> criar_dag_models

    # Task for triggering the graphs DAG after dbt processes are complete
    trigger_graficos = TriggerDagRunOperator(
        task_id="trigger_graficos_dag", trigger_dag_id="graficos_dag"
    )

    # Task for marking the completion of all ingestion tasks
    ingest_complete = PythonOperator(
        task_id="ingestoes_concluidas", python_callable=lambda: None,
        trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
    )

    # Define the task dependencies for the DAG
    ingest_tasks >> ingest_complete >> dimensoes >> silver_task >> gold_task >> join_task
    join_task >> dbt_process >> trigger_graficos
