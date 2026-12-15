// Get references to the history table rows and message elements
const rows = document.getElementById("history-rows");
const message = document.getElementById("history-message");

// Function to map execution status to a human-readable label
function statusLabel(status) {
  const labels = {
    queued: "Na fila",
    running: "Em execução",
    success: "Concluída",
    failed: "Falhou",
  };
  return labels[status] || status || "Desconhecido";
}

// Function to load the execution history from the API and populate the table
async function loadHistory() {
  rows.innerHTML = '<tr><td class="empty-state" colspan="5">Carregando execuções...</td></tr>';
  message.hidden = true;
  try {
    const data = await CurrencyApi.request("/api/execucoes?limit=50");
    if (!data.execucoes.length) {
      rows.innerHTML = '<tr><td class="empty-state" colspan="5">Ainda não há execuções registradas.</td></tr>';
      return;
    }
    rows.innerHTML = "";
    data.execucoes.forEach((run) => {
      const conf = run.conf || {};
      const currencyCodes = Array.isArray(conf.currencies)
        ? conf.currencies.join(", ")
        : "—";
      const period = conf.start_date && conf.end_date
        ? `${conf.start_date} – ${conf.end_date}`
        : "Agendada";
      const tr = document.createElement("tr");
      const started = document.createElement("td");
      started.textContent = CurrencyApi.formatDate(run.start_date || run.execution_date);
      const currencies = document.createElement("td");
      currencies.textContent = currencyCodes;
      const dates = document.createElement("td");
      dates.textContent = period;
      const stateCell = document.createElement("td");
      const state = document.createElement("span");
      state.className = `run-state state-${run.state || "unknown"}`;
      state.textContent = statusLabel(run.state);
      stateCell.append(state);
      const details = document.createElement("td");
      const link = document.createElement("a");
      link.className = "table-link";
      link.href = run.airflow_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = "Abrir no Airflow ↗";
      details.append(link);
      tr.append(started, currencies, dates, stateCell, details);
      rows.append(tr);
    });
  } catch (error) {
    rows.innerHTML = "";
    CurrencyApi.showMessage(message, error.message, "error");
  }
}

document.getElementById("refresh-history").addEventListener("click", loadHistory);
loadHistory();