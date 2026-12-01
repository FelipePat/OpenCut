let jobTimer = null;

function toast(message, isError = false) {
  let box = document.getElementById("toast");
  if (!box) {
    box = document.createElement("div");
    box.id = "toast";
    document.body.appendChild(box);
  }
  box.textContent = message;
  box.className = isError ? "toast error" : "toast";
  clearTimeout(box._timer);
  box._timer = setTimeout(() => {
    box.style.display = "none";
  }, 5000);
}

async function apiRequest(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body || {}),
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || `HTTP ${response.status}`);
  }
  return response.json();
}

function setText(id, value) {
  const element = document.getElementById(id);
  if (element) element.textContent = value;
}

function startPolling(jobId) {
  const panel = document.querySelector(".job-panel");
  if (!panel) return;
  panel.dataset.jobId = jobId;

  const update = async () => {
    try {
      const response = await fetch(`/jobs/${jobId}`);
      if (!response.ok) return;
      const job = await response.json();
      setText("job-stage", job.stage);
      setText("job-status", job.status);
      setText("job-progress-text", job.progress);
      setText("job-message", job.message || "");
      const bar = document.getElementById("job-progress-bar");
      if (bar) bar.style.width = `${job.progress}%`;
      const logs = document.getElementById("job-logs");
      if (logs) logs.textContent = (job.logs || []).join("\n");

      if (job.status === "done" || job.status === "failed") {
        if (jobTimer) clearInterval(jobTimer);
        jobTimer = null;
        toast(job.status === "done" ? "Etapa concluída." : `Falha: ${job.error || job.message}`, job.status === "failed");
        setTimeout(() => location.reload(), 1500);
      }
    } catch (error) {
      console.error(error);
    }
  };

  if (jobTimer) clearInterval(jobTimer);
  update();
  jobTimer = setInterval(update, 1000);
}

function handleJobResponse(data) {
  if (!data || !data.job_id) return false;
  if (document.querySelector(".job-panel")) {
    startPolling(data.job_id);
  } else {
    location.href = `${location.pathname}?job=${data.job_id}`;
  }
  return true;
}

document.addEventListener("DOMContentLoaded", () => {
  const panel = document.querySelector(".job-panel[data-job-id]");
  if (panel) startPolling(panel.dataset.jobId);

  document.querySelectorAll(".api-button").forEach((button) => {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        const body = JSON.parse(button.dataset.body || "{}");
        const data = await apiRequest(button.dataset.api, body);
        if (!handleJobResponse(data)) {
          toast("Operação concluída.");
          setTimeout(() => location.reload(), 500);
        }
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    });
  });

  document.getElementById("render-button")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const projectId = button.dataset.projectId;
    const candidateIds = Array.from(document.querySelectorAll(".candidate-check:checked")).map(
      (input) => input.value
    );
    button.disabled = true;
    try {
      const data = await apiRequest(`/projects/${projectId}/render`, {
        candidate_ids: candidateIds,
        format: document.getElementById("render-format")?.value || "9:16",
        force: Boolean(document.getElementById("render-force")?.checked),
        no_jump_cut: Boolean(document.getElementById("render-no-jump-cut")?.checked),
        no_auto_crop: Boolean(document.getElementById("render-no-auto-crop")?.checked),
        loudnorm: Boolean(document.getElementById("render-loudnorm")?.checked),
        compile: Boolean(document.getElementById("render-compile")?.checked),
        transition: document.getElementById("render-transition")?.value || "cut",
        transition_s: Number(document.getElementById("render-transition-s")?.value || 0.4),
        order: (document.getElementById("render-order")?.value || "")
          .split(/\s+/)
          .map((value) => value.trim())
          .filter(Boolean),
      });
      if (!handleJobResponse(data)) {
        toast("Render iniciado.");
        setTimeout(() => location.reload(), 500);
      }
    } catch (error) {
      toast(error.message, true);
      button.disabled = false;
    }
  });

  document.getElementById("rights-button")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      const data = await apiRequest(`/projects/${button.dataset.projectId}/rights?force=true`);
      document.getElementById("rights-summary").textContent = data.summary;
      toast("Checagem de direitos concluída.");
    } catch (error) {
      toast(error.message, true);
    } finally {
      button.disabled = false;
    }
  });

  document.querySelectorAll(".save-candidate").forEach((button) => {
    button.addEventListener("click", async () => {
      const card = button.closest(".candidate-card");
      const hashtags = (card.querySelector(".cand-hashtags")?.value || "")
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean);
      button.disabled = true;
      try {
        await apiRequest(
          `/projects/${button.dataset.projectId}/candidates/${button.dataset.candidateId}/update`,
          {
            start: Number(card.querySelector(".cand-start")?.value || 0),
            end: Number(card.querySelector(".cand-end")?.value || 0),
            title: card.querySelector(".cand-title")?.value || "",
            hook_text: card.querySelector(".cand-hook")?.value || "",
            description: card.querySelector(".cand-description")?.value || "",
            hashtags,
          }
        );
        toast("Candidato salvo.");
        setTimeout(() => location.reload(), 500);
      } catch (error) {
        toast(error.message, true);
        button.disabled = false;
      }
    });
  });
});
