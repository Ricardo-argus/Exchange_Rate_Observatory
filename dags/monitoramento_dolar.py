from airflow import DAG
from airflow.operators.python import PythonOperator
from airflow.operators.bash import BashOperator
from airflow.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.exceptions import AirflowSkipException
from airflow.utils.trigger_rule import TriggerRule
from datetime import date, datetime
from include.scripts.ingestao_dol import ingest_data
from include.scripts.ingestao_euro import ingest_euro_data
from include.scripts.ingestao_gbp import ingest_gbp_data
from include.scripts.processamento_moeda import process_currency_data
from include.scripts.Gold_dol import gold_dol_data
from include.scripts.Gold_euro import gold_euro_data
from include.scripts.Gold_libra import gold_gbp_data
from include.scripts.variacoes_cambio import joins_cambio
from airflow.utils.task_group import TaskGroup


def _run_conf(context):
    dag_run = context.get("dag_run")
    conf = getattr(dag_run, "conf", None) or {}
    return conf


def _selected(currency, context):
    conf = _run_conf(context)
    return currency in conf.get("currencies", ["USD", "EUR"])


def _ingest(currency, function, context):
    if not _selected(currency, context):
        raise AirflowSkipException("{} não selecionada para esta execução".format(currency))

    conf = _run_conf(context)
    today = date.today().isoformat()
    return function(
        start_date=conf.get("start_date", today),
        end_date=conf.get("end_date", today),
        bulletin=conf.get("bulletin", "TODOS"),
    )


def _run_selected(currency, function, context):
    if not _selected(currency, context):
        raise AirflowSkipException("{} não selecionada para esta execução".format(currency))
    return function()


def ingest_dolar(**context):
    return _ingest("USD", ingest_data, context)


def ingest_euro(**context):
    return _ingest("EUR", ingest_euro_data, context)

def ingest_gbp(**context):
    return _ingest("GBP", ingest_gbp_data, context)


def process_dolar(**context):
    return _run_selected("USD", lambda: process_currency_data("USD"), context)


def process_euro(**context):
    return _run_selected("EUR", lambda: process_currency_data("EUR"), context)

def process_gbp(**context):
   return _run_selected("GBP", lambda: process_currency_data("GBP"), context)


def gold_dolar(**context):
    return _run_selected("USD", gold_dol_data, context)


def gold_euro(**context):
    return _run_selected("EUR", gold_euro_data, context)

def gold_gbp(**context):
    return _run_selected("GBP", gold_gbp_data, context)


def join_selected_currencies(**context):
    currencies = set(_run_conf(context).get("currencies", ["USD", "EUR", "GBP"]))
    if currencies != {"USD", "EUR", "GBP"}:
        raise AirflowSkipException(
            "O join cambial e os modelos dbt atuais precisam de USD, EUR e GBP."
        )
    return joins_cambio()


with DAG(
    dag_id="monitoramento_cambial",
    start_date=datetime(2022,1,1),
    schedule_interval = "@daily",
    catchup=False
) as dag:
    
    with TaskGroup("pipeline_dolar") as pipeline_dolar:
        t1 = PythonOperator(task_id="ingestao_dol", python_callable=ingest_dolar)
        t3 = PythonOperator(task_id="processamento_dol", python_callable=process_dolar)
        t5 = PythonOperator(task_id="Gold_dol", python_callable=gold_dolar)
        t1 >> t3 >> t5


    with TaskGroup("pipeline_euro") as pipeline_euro:
        t2 = PythonOperator(task_id="ingestao_euro", python_callable=ingest_euro)
        t4 = PythonOperator(task_id="processamento_euro", python_callable=process_euro)
        t6 = PythonOperator(task_id="Gold_euro", python_callable=gold_euro)
        t2 >> t4 >> t6

    with TaskGroup("pipeline_gbp") as pipeline_gbp:
        t7 = PythonOperator(task_id="ingestao_gbp", python_callable=ingest_gbp)
        t8 = PythonOperator(task_id="processamento_gbp", python_callable=process_gbp)
        t9 = PythonOperator(task_id="Gold_gbp", python_callable=gold_gbp)
        t7 >> t8 >> t9


    join_cambios = PythonOperator(
        task_id="join_cambial",
        python_callable=join_selected_currencies,
        trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
    )


    with TaskGroup("dbt_process") as dbt_process:
        rodar_dbt = BashOperator(
        task_id = "dbt_run",
        bash_command="cd /opt/airflow/include/analysys_dbt && dbt run --profiles-dir /opt/airflow/include/analysys_dbt"
        )

        teste_models = BashOperator(
        task_id = "dbt_test",
        bash_command="cd /opt/airflow/include/analysys_dbt && dbt test --profiles-dir /opt/airflow/include/analysys_dbt"
        )

        criar_DAG_models = BashOperator(
        task_id = "dbt_dag",
        bash_command = "cd /opt/airflow/include/analysys_dbt && dbt docs generate --profiles-dir /opt/airflow/include/analysys_dbt"
        )

        rodar_dbt >> teste_models >> criar_DAG_models

    trigger_graficos = TriggerDagRunOperator(
        task_id = "trigger_graficos_dag",
        trigger_dag_id = "graficos_dag"
    )


    [pipeline_dolar, pipeline_euro, pipeline_gbp] >> join_cambios >> dbt_process >> trigger_graficos 
