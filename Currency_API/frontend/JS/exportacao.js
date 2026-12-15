// Get references to the export form and message elements
const exportForm = document.getElementById("export-form");
const exportMessage = document.getElementById("export-message");


// Handle export form submission and file download
exportForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const currency = document.getElementById("export-currency").value;
  const format = document.getElementById("export-format").value;
  const url = `/api/exportacoes/gold?moeda=${encodeURIComponent(currency)}&formato=${encodeURIComponent(format)}`;
  exportMessage.hidden = true;

  try {
    const response = await fetch(url);
    if (!response.ok) {
      const body = await response.json();
      throw new Error(body.detail || "Não foi possível gerar a exportação.");
    }

    // Create a download link for the exported file and trigger the download
    const blob = await response.blob();
    const link = document.createElement("a");
    const downloadUrl = URL.createObjectURL(blob);
    link.href = downloadUrl;
    link.download = `gold_${currency.toLowerCase()}.${format}`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
    CurrencyApi.showMessage(exportMessage, "Arquivo gerado e baixado.", "success");
  } catch (error) {
    CurrencyApi.showMessage(exportMessage, error.message, "error");
  }
});
