"use strict";

globalThis.SaigenReconstructionReview = (() => {
  const names = {
    state: ["node", "nodes"],
    connection: ["connection", "connections"],
    evidence: ["evidence update", "evidence updates"],
  };

  function pendingReview(flow) {
    const items = {state: [], connection: [], evidence: []};
    const states = new Map(flow.states.map(state => [state.id, state]));
    const actions = new Map(flow.actions.map(action => [action.id, action]));
    const title = id => states.get(id)?.title || id;
    const endpoints = action => action.from.map(title).join(" + ") + " → " + title(action.to);
    let nodeCount = 0, accepted = 0;

    for (const proposal of Object.values(flow.reconstructions || {})) {
      if (!["draft", "partial"].includes(proposal.status)) continue;
      nodeCount += proposal.states.length;
      for (const id of proposal.states) {
        const node = states.get(id);
        if (node?.reconstruction?.review === "accepted") accepted++;
        if (node?.reconstruction?.review !== "draft") continue;
        items.state.push({proposal: proposal.id, id, title: node.title, description: node.note,
          hint: "Rejecting this node also archives its pending connections.", evidence: node.reconstruction.evidence});
      }
      for (const id of proposal.actions) {
        const action = actions.get(id);
        if (action?.reconstruction?.review !== "draft") continue;
        const blocked = [...action.from, action.to].some(id => !states.has(id) ||
          (states.get(id).reconstruction?.review ?? "accepted") !== "accepted");
        items.connection.push({proposal: proposal.id, id, title: endpoints(action), description: action.label,
          blocked, hint: blocked ? "Review and accept the endpoint nodes before accepting this connection." : "",
          evidence: action.reconstruction.evidence});
      }
      for (const update of proposal.evidenceUpdates || []) {
        if (update.review !== "draft") continue;
        const action = update.targetType === "action" && actions.get(update.targetId);
        items.evidence.push({proposal: proposal.id, id: update.id,
          title: action ? endpoints(action) : title(update.targetId), description: action?.label,
          evidence: update.evidence});
      }
    }
    const summary = accepted && accepted === nodeCount
      ? (accepted === 1 ? "1 node accepted" : "All " + accepted + " nodes accepted")
      : "Reconstruction review";
    return {items, summary};
  }

  function create({query: $, escape, applyChange, openArtifact, toast}) {
    const dialog = $("#reconstruction-review"), banner = $("#reconstruction-notice");
    const categories = [...banner.querySelectorAll("[data-review-kind]")];
    let flow, items, kind, index = 0, current, previousMarkup, saving = false;
    const remaining = () => Object.values(items).some(rows => rows.length);
    function display() {
      const row = items[kind][index];
      const changed = !current || current.id !== row.id || current.proposal !== row.proposal;
      current = row;
      const noun = names[kind][0];
      $("#review-title").textContent = noun[0].toUpperCase() + noun.slice(1) + " " + (index + 1) + " of " + items[kind].length;
      const markup =
        '<p class="action-meta">Proposal ' + escape(row.proposal) + '</p><h3>' + escape(row.title) + '</h3>' +
        (row.description ? '<p>' + escape(row.description) + '</p>' : '') +
        '<h4>Supporting evidence</h4>' + SaigenReconstruction.evidenceMarkup(row.evidence || [], flow.artifacts, escape) +
        (row.hint ? '<p>' + escape(row.hint) + '</p>' : '');
      if (markup !== previousMarkup) {
        $("#review-item").innerHTML = markup;
        previousMarkup = markup;
      }
      if (changed) {
        $("#review-reason").value = "";
        $("#review-error").textContent = "";
        $("#review-title").focus();
      }
      $("#review-next").hidden = items[kind].length < 2;
      $("#review-accept").disabled = saving || !!row.blocked;
      $("#review-reject").disabled = $("#review-next").disabled = saving;
    }

    function refresh(next) {
      if (next === flow) return;
      const previouslyOpen = Object.values(flow?.reconstructions || {}).filter(p => ["draft", "partial"].includes(p.status));
      flow = next;
      const review = pendingReview(flow);
      items = review.items;
      const pending = remaining();
      banner.hidden = !pending;
      $("#review-summary").textContent = review.summary;
      for (const button of categories) {
        const category = button.dataset.reviewKind, count = items[category].length;
        button.hidden = !count;
        if (count) button.textContent = "Review " + count + " " + names[category][count === 1 ? 0 : 1];
      }
      if (dialog.open) {
        if (items[kind].length) {
          const same = items[kind].findIndex(row => row.id === current.id && row.proposal === current.proposal);
          index = same >= 0 ? same : index % items[kind].length;
          display();
        } else {
          dialog.close();
          (categories.find(button => !button.hidden) || $("#canvas-menu-toggle")).focus();
        }
      }
      if (!pending && previouslyOpen.length && previouslyOpen.every(p =>
        ["accepted", "rejected", "reviewed"].includes(flow.reconstructions?.[p.id]?.status))) {
        toast("Reconstruction review complete");
      }
    }

    for (const button of categories) button.onclick = () => {
      kind = button.dataset.reviewKind;
      index = 0;
      current = null;
      dialog.showModal();
      display();
    };
    $("#close-review").onclick = () => dialog.close();
    $("#review-next").onclick = () => {
      index = (index + 1) % items[kind].length;
      display();
    };
    $("#review-item").onclick = event => {
      const source = event.target.closest("[data-artifact]");
      if (source) openArtifact(source.dataset.artifact);
    };
    async function decide(decision) {
      if (saving) return;
      const submitted = current;
      saving = true;
      display();
      try {
        await applyChange("/api/reconstructions/" + encodeURIComponent(current.proposal) + "/" + decision,
          {[kind + "Id"]: current.id, reason: $("#review-reason").value});
      } catch (error) {
        if (dialog.open && current.id === submitted.id && current.proposal === submitted.proposal)
          $("#review-error").textContent = error.message;
        else toast(error.message);
      } finally {
        saving = false;
        if (dialog.open) display();
      }
    }
    $("#review-accept").onclick = () => decide("accept");
    $("#review-reject").onclick = () => decide("reject");
    return {refresh};
  }
  return Object.freeze({pendingReview, create});
})();
