from datetime import date, datetime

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


def _run_conf(context):
    dag_run = context.get("dag_run")
    return getattr(dag_run, "conf", None) or {}


def _ingest(currency, **context):
    conf = _run_conf(context)
    if currency not in conf.get("currencies", list(TABLES_BY_CURRENCY)):
        raise AirflowSkipException("{} não selecionada para esta execução".format(currency))
    today = date.today().isoformat()
    return ingest_currency_data(
        currency, start_date=conf.get("start_date", today),
        end_date=conf.get("end_date", today), bulletin=conf.get("bulletin", "TODOS"),
    )


def join_selected_currencies(**context):
    currencies = set(_run_conf(context).get("currencies", list(TABLES_BY_CURRENCY)))
    if not {"USD", "EUR"}.issubset(currencies):
        raise AirflowSkipException("A comparação cambial requer USD e EUR.")
    return joins_cambio()


with DAG(
    dag_id="monitoramento_cambial",
    start_date=datetime(2022, 1, 1),
    schedule_interval="@daily",
    catchup=False,
    max_active_runs=1,
) as dag:
    ingest_tasks = [
        PythonOperator(task_id="ingestao_{}".format(code.lower()),
                       python_callable=_ingest, op_kwargs={"currency": code})
        for code in TABLES_BY_CURRENCY
    ]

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

    silver_task = PythonOperator(task_id="silver_cambio", python_callable=process_silver_data)
    gold_task = PythonOperator(task_id="gold_cambio", python_callable=process_gold_data)
    join_task = PythonOperator(task_id="join_cambial", python_callable=join_selected_currencies)

    with TaskGroup("dbt_process") as dbt_process:
        rodar_dbt = BashOperator(
            task_id="dbt_run",
            bash_command="cd /opt/airflow/include/analysys_dbt && dbt run --profiles-dir /opt/airflow/include/analysys_dbt",
        )
        teste_models = BashOperator(
            task_id="dbt_test",
            bash_command="cd /opt/airflow/include/analysys_dbt && dbt test --profiles-dir /opt/airflow/include/analysys_dbt",
        )
        criar_dag_models = BashOperator(
            task_id="dbt_dag",
            bash_command="cd /opt/airflow/include/analysys_dbt && dbt docs generate --profiles-dir /opt/airflow/include/analysys_dbt",
        )
        rodar_dbt >> teste_models >> criar_dag_models

    trigger_graficos = TriggerDagRunOperator(
        task_id="trigger_graficos_dag", trigger_dag_id="graficos_dag"
    )
    ingest_complete = PythonOperator(
        task_id="ingestoes_concluidas", python_callable=lambda: None,
        trigger_rule=TriggerRule.NONE_FAILED_MIN_ONE_SUCCESS,
    )
    ingest_tasks >> ingest_complete >> dimensoes >> silver_task >> gold_task >> join_task
    join_task >> dbt_process >> trigger_graficos
