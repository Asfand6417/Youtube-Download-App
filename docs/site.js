const progress = document.querySelector("[data-progress]");
const status = document.querySelector("[data-status]");
const percent = document.querySelector("[data-percent]");

const states = [
  { label: "Queued", value: 8 },
  { label: "Downloading", value: 43 },
  { label: "Finalizing", value: 76 },
  { label: "Completed", value: 100 },
];

let index = 0;

function renderState() {
  const current = states[index % states.length];
  if (progress) {
    progress.style.width = `${current.value}%`;
  }
  if (status) {
    status.textContent = current.label;
  }
  if (percent) {
    percent.textContent = `${current.value}%`;
  }
  index += 1;
}

renderState();
window.setInterval(renderState, 2400);

