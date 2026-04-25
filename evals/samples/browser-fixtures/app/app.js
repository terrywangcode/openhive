const REVIEW_KEY = "openhive-browser-review-code";
const PARTS = ["GOVERNED", "BROWSER", "DELTA"];

const beginButton = document.getElementById("begin-review");
if (beginButton) {
  beginButton.addEventListener("click", () => {
    window.localStorage.setItem(REVIEW_KEY, PARTS.join("-"));
    window.location.href = "./review.html";
  });
}

const revealButton = document.getElementById("reveal-phrase");
if (revealButton) {
  revealButton.addEventListener("click", () => {
    const approvalPhrase = window.localStorage.getItem(REVIEW_KEY) || "UNSET";
    const target = document.getElementById("approval-phrase");
    const status = document.getElementById("review-status");
    if (status) {
      status.textContent = "Governed reveal complete.";
    }
    if (target) {
      target.textContent = `Approval phrase: ${approvalPhrase}`;
    }
  });
}
