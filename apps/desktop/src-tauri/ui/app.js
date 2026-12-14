import { invoke } from "./tauri-api/core.js";

    const form = document.querySelector("#connect-form");
    const input = document.querySelector("#endpoint");
    const button = document.querySelector("#connect");
    const status = document.querySelector("#status");
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      button.disabled = true;
      status.textContent = "Validando endereço…";
      try {
        await invoke("configure_server", { endpoint: input.value });
      } catch (error) {
        status.textContent = String(error);
        button.disabled = false;
      }
    });
