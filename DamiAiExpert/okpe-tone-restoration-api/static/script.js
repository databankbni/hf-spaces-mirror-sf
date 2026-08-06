const input = document.getElementById("input");
const output = document.getElementById("output");
const statusText = document.getElementById("status");
const meta = document.getElementById("meta");
const button = document.getElementById("restore");

async function restoreToneMarks() {
  const text = input.value.trim();
  if (!text) {
    output.value = "";
    meta.textContent = "";
    statusText.textContent = "Enter text first.";
    return;
  }

  button.disabled = true;
  statusText.textContent = "Running model...";
  meta.textContent = "";

  try {
    const response = await fetch("/restore", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Request failed");
    }

    output.value = data.restored;
    meta.textContent = `${data.processed_grapheme_count || 0}/${data.grapheme_count} graphemes processed${
      data.truncated ? " (input truncated to model limit)" : ""
    }.`;
    statusText.textContent = "Done.";
  } catch (error) {
    output.value = "";
    statusText.textContent = error.message;
  } finally {
    button.disabled = false;
  }
}

button.addEventListener("click", restoreToneMarks);
