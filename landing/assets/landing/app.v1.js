/* Форма заявки на доступ: POST https://praktik-ai.ru/api/request → ссылка в Telegram. */
(function () {
  "use strict";

  var form = document.querySelector("[data-access-form]");
  if (!form) return;

  var endpoint = "https://praktik-ai.ru/api/request";
  var telegram = "https://t.me/asen_nik";
  var project = form.getAttribute("data-project") || "excel-mcp-agent";
  var submit = form.querySelector("[data-submit]");
  var status = form.querySelector("[data-status]");
  var note = form.querySelector("#note");
  var busy = false;

  function setStatus(tone, text, action) {
    status.textContent = "";
    status.setAttribute("data-tone", tone || "info");
    var p = document.createElement("span");
    p.textContent = text;
    status.appendChild(p);
    if (action && action.href) {
      var link = document.createElement("a");
      link.href = action.href;
      link.textContent = action.label;
      link.className = "btn btn-primary btn-small";
      if (action.external) {
        link.target = "_blank";
        link.rel = "noopener";
      }
      status.appendChild(document.createElement("br"));
      status.appendChild(link);
    }
  }

  function setBusy(state) {
    busy = state;
    submit.disabled = state;
    submit.textContent = state ? "Отправляем…" : "Запросить доступ";
    form.setAttribute("aria-busy", state ? "true" : "false");
  }

  function networkFallback() {
    setStatus("error", "Не удалось отправить заявку. Напишите в Telegram и укажите, что хотите посмотреть.", {
      href: telegram, label: "Написать @asen_nik", external: true
    });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setStatus("info", "Отправляем заявку…");

    fetch(endpoint, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({project: project, note: note ? note.value.trim().slice(0, 500) : ""})
    })
      .then(function (response) {
        if (response.status === 429) {
          setStatus("error", "Слишком много заявок с этого адреса. Попробуйте через час или напишите в Telegram.", {
            href: telegram, label: "Написать @asen_nik", external: true
          });
          return null;
        }
        if (!response.ok) throw new Error("bad status");
        return response.json();
      })
      .then(function (data) {
        if (!data) return;
        setStatus("ok", "Заявка принята, номер " + data.id + ".", {
          href: data.url, label: "Открыть Telegram", external: true
        });
      })
      .catch(networkFallback)
      .finally(function () {
        setBusy(false);
      });
  });
})();
