"use strict";

// Both viewers supply the same minimal display model. Offline items have no download URL.
globalThis.SaigenOutputGallery = (() => {
  function el(parent, tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }
  function button(parent, label, click) {
    const b = el(parent, "button", label);
    b.type = "button";
    b.onclick = click;
    return b;
  }
  function table(parent, data, mini = false) {
    const wrap = el(parent, "div", null, "gallery-table");
    const grid = el(wrap, "table");
    const cells = (row, tag, values) => {
      for (const value of (mini ? values.slice(0, 3) : values)) el(row, tag, value);
    };
    cells(grid.createTHead().insertRow(), "th", data.columns);
    const body = grid.createTBody();
    for (const values of (mini ? data.rows.slice(0, 2) : data.rows)) cells(body.insertRow(), "td", values);
    if (mini) wrap.setAttribute("aria-hidden", "true");
    else {
      wrap.tabIndex = 0;
      wrap.setAttribute("aria-label", "Scrollable table preview");
    }
  }
  function image(parent, item, mini = false) {
    const img = el(parent, "img");
    img.alt = mini ? "" : item.name;
    img.draggable = false;
    img.onerror = () => {
      img.hidden = true;
      if (!mini) el(parent, "p", "Figure preview unavailable.");
    };
    img.src = item.image;
    return img;
  }
  function caption(parent, item) {
    if (item.table) {
      const {columns, rows} = item.table;
      el(parent, "small", (item.embedded ? "Embedded preview" : "Table preview") +
        " · " + rows.length + " rows × " + columns.length + " columns");
      if (item.download) {
        const link = el(parent, "a", "Download full " + (/\.tsv$/i.test(item.name) ? "TSV" : "CSV"));
        link.href = item.download;
        link.download = item.name;
      }
    }
    if (item.checksum) el(parent, "small", "SHA-256 " + item.checksum.slice(0, 16) + "…");
  }
  function enlarge(item, restore) {
    const modal = el(document.body, "dialog", null, "gallery-dialog");
    modal.setAttribute("aria-label", item.name);
    const head = el(modal, "div", null, "gallery-heading");
    el(head, "strong", item.name);
    button(head, "Close", () => modal.close());
    const tools = el(modal, "div", null, "gallery-tools");
    const viewport = el(modal, "div", null, "gallery-viewport");
    let observer;
    if (item.image) {
      const img = image(viewport, item);
      let zoom = 1;
      function resize() {
        if (!img.naturalWidth || !viewport.clientWidth) return;
        const fit = Math.min(viewport.clientWidth / img.naturalWidth, viewport.clientHeight / img.naturalHeight);
        img.style.width = Math.max(1, Math.round(img.naturalWidth * fit * zoom)) + "px";
        minus.disabled = zoom <= 1;
        plus.disabled = zoom >= 16;
      }
      const minus = button(tools, "Zoom out", () => { zoom = Math.max(1, zoom / 1.5); resize(); });
      const plus = button(tools, "Zoom in", () => { zoom = Math.min(16, zoom * 1.5); resize(); });
      button(tools, "Fit", () => { zoom = 1; resize(); viewport.scrollTo(0, 0); });
      img.onload = resize;
      viewport.tabIndex = 0;
      viewport.setAttribute("aria-label", "Figure viewport. Scroll to pan the enlarged figure.");
      let drag;
      viewport.onpointerdown = e => {
        if (e.pointerType !== "mouse" || e.button !== 0 || zoom <= 1) return;
        drag = [e.clientX, e.clientY, viewport.scrollLeft, viewport.scrollTop];
        viewport.setPointerCapture(e.pointerId);
      };
      viewport.onpointermove = e => {
        if (drag) viewport.scrollTo(drag[2] + drag[0] - e.clientX, drag[3] + drag[1] - e.clientY);
      };
      viewport.onlostpointercapture = () => { drag = null; };
      observer = new ResizeObserver(resize);
      observer.observe(viewport);
    } else {
      tools.hidden = true;
      table(viewport, item.table);
    }
    const foot = el(modal, "div", null, "gallery-caption");
    caption(foot, item);
    modal.addEventListener("close", () => {
      observer?.disconnect();
      modal.remove();
      restore?.();
    }, {once:true});
    // Escape dismisses only the magnifier, including inside the offline result dialog.
    modal.addEventListener("keydown", event => {
      if (event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      modal.close();
    });
    modal.showModal();
  }

  function mount(root, items, {selected, onSelect, restoreFocus} = {}) {
    if (!items.length) return;
    root.classList.add("output-gallery");
    let index = Math.max(0, items.findIndex(item => item.id === selected));
    const heading = el(root, "div", null, "gallery-heading");
    const name = el(heading, "strong");
    const count = el(heading, "small");
    count.setAttribute("aria-live", "polite");
    const expand = button(heading, "Enlarge", () => enlarge(items[index], () =>
      (root.isConnected ? expand : restoreFocus?.())?.focus({preventScroll:true})));
    expand.dataset.galleryFocus = "enlarge";
    const stage = el(root, "div", null, "gallery-stage");
    const foot = el(root, "div", null, "gallery-caption");
    let previous, next, strip;
    const thumbs = [];
    function select(at, focus = false) {
      index = at;
      const item = items[index];
      name.textContent = item.name;
      count.textContent = items.length > 1 ? (index + 1) + " of " + items.length : "";
      stage.replaceChildren();
      foot.replaceChildren();
      if (item.image) image(stage, item);
      else table(stage, item.table);
      caption(foot, item);
      if (strip) {
        previous.disabled = index === 0;
        next.disabled = index === items.length - 1;
        thumbs.forEach((thumb, i) => thumb.setAttribute("aria-pressed", String(i === index)));
        const thumb = thumbs[index];
        if (focus) thumb.focus({preventScroll:true});
        const offset = thumb.getBoundingClientRect().left - strip.getBoundingClientRect().left;
        if (offset < 0) strip.scrollLeft += offset;
        else if (offset + thumb.offsetWidth > strip.clientWidth) strip.scrollLeft += offset + thumb.offsetWidth - strip.clientWidth;
      }
      onSelect?.(item.id);
    }
    if (items.length > 1) {
      const nav = el(root, "div", null, "gallery-nav");
      previous = button(nav, "‹", () => select(index - 1, true));
      previous.setAttribute("aria-label", "Previous output");
      strip = el(nav, "div", null, "gallery-strip");
      strip.setAttribute("role","group");
      strip.setAttribute("aria-label","Choose output");
      items.forEach((item, i) => {
        const thumb = button(strip, "", () => select(i));
        thumb.dataset.galleryFocus = item.id;
        thumb.title = item.name;
        const mini = el(thumb, "div", null, "gallery-mini");
        mini.setAttribute("aria-hidden","true");
        if (item.image) image(mini, item, true);
        else table(mini, item.table, true);
        el(thumb, "span", (i + 1) + "  " + item.name);
        thumbs.push(thumb);
      });
      strip.onkeydown = e => {
        const current = thumbs.indexOf(document.activeElement);
        if (current < 0) return;
        const at = {ArrowLeft:Math.max(0,current-1),ArrowRight:Math.min(items.length-1,current+1),Home:0,End:items.length-1}[e.key];
        if (typeof at === "number") { e.preventDefault(); select(at,true); }
      };
      next = button(nav, "›", () => select(index + 1, true));
      next.setAttribute("aria-label", "Next output");
    }
    select(index);
  }
  return {mount, enlarge};
})();
