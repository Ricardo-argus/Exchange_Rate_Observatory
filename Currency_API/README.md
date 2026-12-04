# Aplicação Web — Observatório de Câmbio

Aplicação web para iniciar os pipelines cambiais do Airflow, acompanhar execuções e exportar tabelas Gold. A ingestão agora consulta diretamente a API PTAX do Banco Central; não depende das URLs armazenadas na planilha Excel.

## Páginas

- **Pipeline (`/`)**: seleciona USD e/ou EUR, datas (a partir de 01/01/2022) e boletim; envia uma execução da DAG `monitoramento_cambial`.
- **Execuções (`/historico`)**: consulta os estados e parâmetros recentes da DAG no Airflow e oferece link para seus detalhes.
- **Exportação (`/exportacao`)**: baixa `gold_dol_cambio` ou `gold_euro_cambio` em CSV ou XLSX.

As três páginas compartilham uma identidade visual azul/navy, navegação em cápsulas e layouts responsivos. Os formulários, botões e endpoints permanecem os mesmos. Com os containers ativos, alterações de HTML/CSS aparecem ao atualizar o navegador; use `Ctrl+F5` se os estilos estiverem em cache.

Os pipelines implementados atualmente processam apenas USD e EUR. A seleção de uma moeda executa ingestão, Silver e Gold dessa moeda. O join USD/EUR, os modelos dbt e a DAG de gráficos são executados quando ambas são selecionadas.

## Inicialização com Docker Compose

Configure no `.env` as variáveis já usadas pelo projeto para PostgreSQL e Airflow, e inclua as credenciais de uma conta Airflow autorizada a usar a API:

```env
AIRFLOW_API_USER=seu_usuario_airflow
AIRFLOW_API_PASSWORD=sua_senha_airflow
AIRFLOW_WEB_URL=http://localhost:8080
```

O serviço `airflow-webserver` habilita autenticação Basic para a API REST. Use credenciais de uma conta criada no Airflow; não use credenciais padrão em ambiente compartilhado.

Suba a aplicação e os serviços:

```powershell
docker compose up --build -d
```

A aplicação fica em `http://localhost:8000`; o Airflow em `http://localhost:8080`.

## API da aplicação

- `GET /api/moedas`: moedas e tipos de boletim suportados.
- `POST /api/pipelines/executar`: cria uma execução da DAG com `currencies`, `start_date`, `end_date` e `bulletin`.
- `GET /api/execucoes?limit=50`: consulta o histórico de execuções.
- `GET /api/exportacoes/gold?moeda=USD&formato=csv`: exporta a tabela Gold; `formato` também aceita `xlsx`.

Exemplo de requisição para iniciar o pipeline:

```json
{
  "currencies": ["USD", "EUR"],
  "start_date": "2022-01-01",
  "end_date": "2026-12-03",
  "bulletin": "TODOS"
}
```

## Fluxo e limitações atuais

O serviço consulta a PTAX em lote, cria a tabela Bronze correspondente durante a ingestão e faz upsert pela data/hora da cotação. As tarefas existentes de processamento, Gold, dbt e gráficos permanecem no Airflow. O histórico é fornecido pela API REST do Airflow; as exportações leem as tabelas Gold diretamente do PostgreSQL.

Os horários da PTAX são interpretados com `strptime`, preservando frações de segundo de uma a seis casas decimais, inclusive no Python 3.8 da imagem Airflow. Valide esse parser no container, sem instalar dependências adicionais, com `docker compose exec -T airflow-scheduler python -m unittest discover -s include/test/pytest -p pytest1.py -v`.

O seletor ainda não aceita moedas arbitrárias: a DAG, as tabelas Bronze/Silver/Gold e os modelos dbt atuais estão definidos separadamente para USD e EUR. O modelo dimensão/fato multi-moeda e relatórios PDF seguem como evolução futura.