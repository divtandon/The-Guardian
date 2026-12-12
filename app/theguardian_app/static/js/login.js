import { api } from "./dom.js";

const error = document.getElementById("error");
const password = document.getElementById("password");

document.getElementById("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  error.hidden = true;
  try {
    await api("/login", { method: "POST", body: { password: password.value } });
    location.href = "/overview";
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
    password.select();
  }
});
