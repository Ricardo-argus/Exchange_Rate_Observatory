
// API interacting with the Currency backend, including request handling, message display, and date formatting.
window.CurrencyApi = {
  async request(path, options) {
    const response = await fetch(path, options || {});
    const contentType = response.headers.get("content-type") || "";
    const body = contentType.includes("application/json")
      ? await response.json()
      : await response.text();

    if (!response.ok) {
      const rawDetail = body && body.detail;
      const detail = Array.isArray(rawDetail)
        ? rawDetail.map((item) => item.msg).join(" ")
        : rawDetail || "Ocorreu um erro na solicitação.";
      throw new Error(detail);
    }
    return body;
  },

  // Display a message in the specified element with the given kind (info, success, error)
  showMessage(element, message, kind) {
    element.textContent = message;
    element.className = "notice notice-" + (kind || "info");
    element.hidden = false;
  },

  // Format a date value according to the Brazilian Portuguese locale, handling both date and datetime strings.
  formatDate(value) {
    if (!value) return "—";
    return new Intl.DateTimeFormat("pt-BR", {
      dateStyle: "short",
      timeStyle: value.includes("T") ? "short" : undefined,
    }).format(new Date(value));
  },
};