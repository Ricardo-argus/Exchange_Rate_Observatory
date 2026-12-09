const form = document.getElementById("pipeline-form");
const currencyDropdown = document.getElementById("currency-dropdown");
const currencyContainer = document.getElementById("currencies");
const currencySelection = document.getElementById("currency-selection");
const message = document.getElementById("pipeline-message");
const submitButton = document.getElementById("submit-button");
const today = new Date();
const localToday = [
  today.getFullYear(),
  String(today.getMonth() + 1).padStart(2, "0"),
  String(today.getDate()).padStart(2, "0"),
].join("-");

document.getElementById("start-date").value = "2022-01-01";
document.getElementById("end-date").value = localToday;
document.getElementById("end-date").max = localToday;

function updateCurrencySelection() {
  const selected = Array.from(
    currencyContainer.querySelectorAll('input[name="currency"]:checked')
  ).map((input) => input.dataset.label);
  currencySelection.textContent = selected.length
    ? selected.join(", ")
    : "Selecione as moedas";
}

async function loadCurrencies() {
  try {
    const data = await CurrencyApi.request("/api/moedas");
    currencyContainer.innerHTML = "";
    data.moedas.forEach((moeda) => {
      const label = document.createElement("label");
      label.className = "currency-choice";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.name = "currency";
      checkbox.value = moeda.codigo;
      checkbox.dataset.label = `${moeda.nome} (${moeda.codigo})`;
      checkbox.checked = true;
      checkbox.addEventListener("change", updateCurrencySelection);
      const name = document.createElement("span");
      name.textContent = checkbox.dataset.label;
      label.append(checkbox, name);
      currencyContainer.append(label);
    });
    updateCurrencySelection();
  } catch (error) {
    currencyContainer.textContent = error.message;
    currencyContainer.classList.add("error-text");
    currencySelection.textContent = "Não foi possível carregar as moedas";
  }
}

document.addEventListener("click", (event) => {
  if (!currencyDropdown.contains(event.target)) {
    currencyDropdown.open = false;
  }
});

currencyDropdown.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && currencyDropdown.open) {
    currencyDropdown.open = false;
    currencyDropdown.querySelector("summary").focus();
  }
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const currencies = Array.from(
    form.querySelectorAll('input[name="currency"]:checked')
  ).map((input) => input.value);

  submitButton.disabled = true;
  submitButton.querySelector("span").textContent = "Enviando...";
  message.hidden = true;
  try {
    const result = await CurrencyApi.request("/api/pipelines/executar", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        currencies,
        start_date: document.getElementById("start-date").value,
        end_date: document.getElementById("end-date").value,
        bulletin: document.getElementById("bulletin").value,
      }),
    });
    CurrencyApi.showMessage(
      message,
      `Execução ${result.dag_run_id || ""} enviada ao Airflow. Acompanhe o status no histórico.`,
      "success"
    );
  } catch (error) {
    CurrencyApi.showMessage(message, error.message, "error");
  } finally {
    submitButton.disabled = false;
    submitButton.querySelector("span").textContent = "Executar pipeline";
  }
});

loadCurrencies();