import { hello } from "./hello";

const root = document.querySelector<HTMLDivElement>("#app");
if (root) root.textContent = hello();
