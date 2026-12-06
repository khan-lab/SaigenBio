"use strict";
(() => {
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId("snapshot").textContent);
  const states = new Map(data.states.map(n => [n.id, n]));
  const original = data.states.map(({x, y}) => ({x, y}));
  const groups = data.analysisGroups;
  const canvas = byId("canvas");
  const {W, H, edgePath} = SaigenGeometry;
  const camera = {x: 0, y: 0, scale: 1};
  let scope = null, view, drag = null, ignoreClick = false;

  function element(tag, text, parent) {
    const el = document.createElement(tag);
    if (text != null) el.textContent = text;
    parent.append(el);
    return el;
  }
  function drawArtifact(id, body) {
    const a = data.artifacts[id];
    element("h3", a.name, body);
    if (a.image) {
      const img = element("img", null, body);
      img.src = a.image;
      img.alt = a.name;
    } else if (a.table) {
      element("small", "Table preview", body);
      const table = element("table", null, element("div", null, body));
      table.parentElement.className = "table";
      for (const [index, cells] of [a.table.columns, ...a.table.rows].entries()) {
        const row = table.insertRow();
        for (const value of cells) element(index ? "td" : "th", value, row);
      }
    } else if (a.script !== undefined) {
      element("pre", a.script, body);
    } else {
      element("small", a.available, body);
    }
  }
  function details(n) {
    const body = byId("content");
    body.replaceChildren();
    byId("detail-title").textContent = n.title;
    element("small", [n.status, n.archived && "Archived", n.origin, n.review, n.finishedAt || n.createdAt].filter(Boolean).join(" · "), body);
    if (n.expectedSummary) {
      element("h3", "Expected result", body);
      element("p", n.expectedSummary, body);
    }
    if (n.note) element("p", n.note, body);
    for (const entry of n.statements || []) {
      element("h3", [entry.kind, entry.evidenceKind].filter(Boolean).join(" · "), body);
      element("p", entry.summary, body);
    }
    const artifacts = new Set([...(n.artifactIds || []), ...(n.scripts || [])]);
    for (const a of data.actions.filter(a => a.to === n.id)) {
      element("h3", a.label || "Inputs", body);
      const names = a.from.map(id => states.get(id).title);
      if (a.omitted) names.push(a.omitted + " input(s) outside this snapshot");
      if (names.length) element("p", names.join(" + "), body);
      for (const id of a.scripts || []) artifacts.add(id);
    }
    for (const id of artifacts) drawArtifact(id, body);
    byId("detail").showModal();
  }
  function applyCamera() {
    byId("scene").style.transform = 'translate(' + camera.x + 'px,' + camera.y + 'px) scale(' + camera.scale + ')';
  }
  function fit() {
    if (!view.placed.length) return;
    const bounds = SaigenAnalysisGroups.overviewBounds(view.placed.map(n => ({...n,width:n.width || W,height:n.height || H})));
    camera.scale = Math.max(.04, Math.min(1.15, (canvas.clientWidth - 40) / bounds.w, (canvas.clientHeight - 40) / bounds.h));
    camera.x = canvas.clientWidth/2 - (bounds.x + bounds.w/2) * camera.scale;
    camera.y = canvas.clientHeight/2 - (bounds.y + bounds.h/2) * camera.scale;
    applyCamera();
  }
  function zoom(factor, x = canvas.clientWidth/2, y = canvas.clientHeight/2) {
    const scale = Math.min(5, Math.max(.04, camera.scale * factor));
    camera.x = x - (x - camera.x) * scale / camera.scale;
    camera.y = y - (y - camera.y) * scale / camera.scale;
    camera.scale = scale;
    applyCamera();
  }
  function place() {
    const local = scope ? SaigenAnalysisGroups.internalGraph(data, scope.id) : {nodes:data.states,actions:data.actions};
    const children = groups.filter(g => (g.parentId ?? null) === (scope?.id ?? null));
    const analysisGroups = children.map(g => ({...g,parentId:null,stateIds:[...SaigenAnalysisGroups.memberIds(groups,g.id)]}));
    view = SaigenAnalysisGroups.project({states:local.nodes,actions:local.actions,analysisGroups},{scale:1});
  }
  function lines() {
    const layer = byId("lines");
    layer.replaceChildren();
    function link(source, target, planned) {
      const path = document.createElementNS("http://www.w3.org/2000/svg","path");
      path.setAttribute("d",edgePath(source,target).d);
      path.setAttribute("fill","none");
      path.setAttribute("stroke","#608875");
      path.setAttribute("stroke-width","1.7");
      path.setAttribute("marker-end","url(#arrow)");
      if (planned) path.setAttribute("stroke-dasharray","5 5");
      layer.append(path);
    }
    for (const a of view.actions) for (const id of a.from) link(view.byId.get(id),view.byId.get(a.to),a.status === "planned");
    for (const edge of view.connections) link(edge.from,edge.to,edge.links.every(l => l.action.status === "planned"));
  }
  function render() {
    place();
    const layer = byId("cards");
    layer.replaceChildren();
    for (const n of view.placed) {
      const card = element("button",null,layer);
      card.type = "button";
      card.className = "card " + (n.groupId ? "group" : n.status);
      card.dataset.id = n.id;
      Object.assign(card.style,{left:n.x+"px",top:n.y+"px",width:(n.width || W)+"px",height:(n.height || H)+"px"});
      element("strong",n.title,card);
      element("small",n.groupId ? n.count+" result"+(n.count === 1 ? "" : "s") : n.status,card);
      const figure = (n.artifactIds || []).map(id => data.artifacts[id]).find(a => a.image);
      if (figure) {
        const image = element("img",null,card);
        image.src = figure.image;
        image.alt = "";
      }
      card.onclick = () => {
        if (ignoreClick) return;
        if (n.groupId) enter(groups.find(g => g.id === n.groupId));
        else details(n);
      };
    }
    lines();
    byId("empty").hidden = !!view.placed.length;
    byId("scope").textContent = scope?.title || "";
    byId("back").hidden = !scope;
  }
  function enter(group) {
    scope = group;
    render();
    fit();
    (byId("cards").firstElementChild || byId("fit")).focus({preventScroll:true});
  }
  canvas.onpointerdown = event => {
    if (event.button !== 0 || drag) return;
    const id = event.target.closest(".card")?.dataset.id;
    const n = view.byId.get(id);
    const ids = n?.groupId ? [...SaigenAnalysisGroups.memberIds(groups,n.groupId)] : id ? [id] : [];
    drag = {pointer:event.pointerId,x:event.clientX,y:event.clientY,ids,moving:false};
  };
  canvas.onpointermove = event => {
    if (!drag || event.pointerId !== drag.pointer) return;
    const dx = event.clientX-drag.x, dy = event.clientY-drag.y;
    if (!drag.moving && Math.hypot(dx,dy)<4) return;
    canvas.setPointerCapture(event.pointerId);
    drag.moving = true;
    drag.x = event.clientX;
    drag.y = event.clientY;
    if (drag.ids.length) {
      for (const id of drag.ids) {
        const n = states.get(id);
        n.x += dx/camera.scale;
        n.y += dy/camera.scale;
      }
      place();
      for (const card of byId("cards").children) {
        const n = view.byId.get(card.dataset.id);
        card.style.left = n.x + "px";
        card.style.top = n.y + "px";
      }
      lines();
    } else {
      camera.x += dx;
      camera.y += dy;
      applyCamera();
    }
  };
  function finish(event) {
    if (drag?.pointer !== event.pointerId) return;
    ignoreClick = drag.moving;
    drag = null;
    setTimeout(() => {ignoreClick=false;},0);
  }
  window.addEventListener("pointerup",finish);
  window.addEventListener("pointercancel",finish);
  canvas.addEventListener("wheel",event => {
    event.preventDefault();
    const box = canvas.getBoundingClientRect();
    zoom(Math.exp(-Math.sign(event.deltaY)*.12),event.clientX-box.left,event.clientY-box.top);
  },{passive:false});
  byId("project").textContent = data.project;
  document.title = data.project + " · SaigenBio";
  byId("revision").textContent = "Shared canvas · Revision " + data.revision;
  byId("back").onclick = () => enter(groups.find(g => g.id === scope.parentId) || null);
  byId("fit").onclick = fit;
  byId("zoom-in").onclick = () => zoom(1.25);
  byId("zoom-out").onclick = () => zoom(.8);
  byId("reset").onclick = () => {
    data.states.forEach((n,index) => Object.assign(n,original[index]));
    render();
    fit();
  };
  byId("close").onclick = () => byId("detail").close();
  render();
  fit();
})();
