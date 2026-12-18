"""Render a frozen Canvas snapshot as a standalone, script-free document."""
from collections import defaultdict
from html import escape
from textwrap import wrap
from urllib.parse import urlsplit

WIDTH, HEIGHT, MARGIN = 192, 132, 48

STYLE = """
:root { color-scheme: light; color: #233c35; background: #f7f8f3;
        font: 16px/1.5 system-ui, sans-serif; }
body { max-width: 72rem; margin: auto; padding: 1rem; }
h1, h2, h3 { line-height: 1.2; overflow-wrap: anywhere; }
a { color: #24614d; }
a:focus-visible, .overview:focus-visible, .table:focus-visible {
  outline: 3px solid #28765a; outline-offset: 2px; }
.overview, article { border: 1px solid #bdcbc1; background: #fff; border-radius: .6rem; }
.overview, .table { overflow: auto; }
.overview svg { display: block; }
.overview a rect { fill: #f7faf6; stroke: #657f71; stroke-width: 1.5; }
.overview a:hover rect, .overview a:focus rect { stroke: #28674f; stroke-width: 3; }
.overview text { fill: #233c35; font-size: 15px; }
.overview .status { font-size: 12px; }
.unfinished { stroke-dasharray: 5 4; }
article { margin: 1.25rem 0; padding: 1rem; scroll-margin-top: 1rem; }
article:target { border-color: #28765a; }
figure { margin: 1rem 0; }
img { display: block; max-width: 100%; height: auto; }
figcaption { margin-top: .4rem; }
pre { overflow: auto; padding: .8rem; background: #f7f8f3; }
p { white-space: pre-wrap; overflow-wrap: anywhere; }
table { border-collapse: collapse; }
th, td { border: 1px solid #bdcbc1; padding: .35rem .6rem; text-align: left; }
summary { cursor: pointer; }
"""


def node_link(state):
    return f'<a href="#state-{escape(state["id"])}">{escape(state["title"])}</a>'


def overview(states, incoming):
    if not states:
        return "<p>No results in this snapshot.</p>"
    left = min(n["x"] for n in states.values()) - MARGIN
    top = min(n["y"] for n in states.values()) - MARGIN
    width = max(n["x"] for n in states.values()) - left + WIDTH + MARGIN
    height = max(n["y"] for n in states.values()) - top + HEIGHT + MARGIN
    edges, cards = [], []
    for ident, state in states.items():
        x, y = state["x"], state["y"]
        for action in incoming[ident]:
            style = ' class="unfinished"' if action["status"] in {"planned", "running"} else ""
            for parent in action["from"]:
                start_x = states[parent]["x"] + WIDTH
                start_y = states[parent]["y"] + HEIGHT / 2
                end_y = y + HEIGHT / 2
                curve = max(35, (x - start_x) / 2)
                edges.append(f'<path{style} d="M {start_x} {start_y} C {start_x + curve} {start_y}, '
                             f'{x - curve} {end_y}, {x} {end_y}" marker-end="url(#arrow)"/>')
        status = state["status"]
        style = ' class="unfinished"' if status in {"planned", "running"} else ""
        display_title = wrap(state["title"], width=19, max_lines=4, placeholder="…")
        lines = "".join(f'<text x="{x + 12}" y="{y + 25 + 19 * i}">{escape(line)}</text>'
                        for i, line in enumerate(display_title))
        label = escape(f'{state["title"]} ({status})')
        cards.append(f'<a href="#state-{escape(ident)}" aria-label="{label}"><title>{label}</title>'
                     f'<rect{style} x="{x}" y="{y}" width="{WIDTH}" height="{HEIGHT}" rx="10"/>'
                     f'{lines}<text class="status" x="{x + 12}" y="{y + 116}">{escape(status)}</text></a>')
    return (f'<div class="overview" tabindex="0" role="region" aria-label="Scrollable Canvas overview">'
            f'<svg width="{width}" height="{height}" viewBox="{left} {top} {width} {height}" '
            'aria-label="Workflow and recorded dependencies">'
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            'orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 Z" fill="#657f71"/></marker></defs>'
            '<g fill="none" stroke="#657f71" stroke-width="1.6" aria-hidden="true">'
            + "".join(edges) + "</g>" + "".join(cards) + "</svg></div>")


def output(artifact):
    name = escape(artifact["name"])
    if "image" in artifact:
        return (f'<figure><img loading="lazy" src="{escape(artifact["image"])}" alt="{name}">'
                f'<figcaption>{name}</figcaption></figure>')
    if "table" in artifact:
        table = artifact["table"]
        headers = "".join(f'<th scope="col">{escape(v)}</th>' for v in table["columns"])
        rows = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in row) + "</tr>"
                       for row in table["rows"])
        return (f'<div class="table" tabindex="0" role="region" aria-label="{name} table preview">'
                f'<table><caption>{name} · preview</caption><thead><tr>{headers}</tr></thead>'
                f'<tbody>{rows}</tbody></table></div>')
    return f'<p>{name} · {escape(artifact.get("available", "Filename only"))}</p>'


def statement_html(statement):
    refs = []
    for ref in statement.get("references", []):
        url = ref["id"]
        label = escape(ref["location"])
        try:
            parts = urlsplit(url)
            valid = parts.scheme in {"http", "https"} and parts.hostname
        except ValueError:
            valid = False
        refs.append(f'<li><a href="{escape(url)}" rel="noreferrer">{label}</a></li>' if valid else f"<li>{label}</li>")
    references = "<ul>" + "".join(refs) + "</ul>" if refs else ""
    kind = escape(statement["kind"].capitalize())
    classification = escape(statement.get("evidenceKind", ""))
    return f'<p><strong>{kind}</strong> · {classification}\n{escape(statement["summary"])}</p>{references}'


def details(state, actions, states, artifacts, group):
    title = escape(state["title"])
    status = escape(state["status"])
    parts = [f'<article id="state-{escape(state["id"])}"><h2>{title}</h2>',
             f'<p>{status}' + (" · Archived" if state.get("archived") else "") + "</p>"]
    if group:
        parts.append(f"<p>{escape(group)}</p>")
    if state.get("expectedSummary"):
        parts.append(f'<p><strong>Expected result</strong> · {escape(state["expectedSummary"])}</p>')
    if state.get("note"):
        parts.append(f'<p>{escape(state["note"])}</p>')
    parts.extend(statement_html(entry) for entry in state.get("statements", []))
    if actions:
        parts.append("<h3>Inputs and steps</h3><ul>")
        for action in actions:
            sources = [node_link(states[sid]) for sid in action["from"]]
            if action["omitted"]:
                sources.append(f'{action["omitted"]} input(s) outside this snapshot')
            label = escape(action["label"])
            description = " · ".join(filter(None, [label, ", ".join(sources)]))
            if description:
                parts.append(f"<li>{description}</li>")
        parts.append("</ul>")
    if state.get("artifactIds"):
        parts.append("<h3>Outputs</h3>")
        parts.extend(output(artifacts[aid]) for aid in state["artifactIds"])
    scripts = list(state.get("scripts", []))
    for action in actions:
        scripts.extend(action.get("scripts", []))
    for aid in dict.fromkeys(scripts):
        script = artifacts[aid]
        parts.append(f'<details><summary>{escape(script["name"])}</summary>'
                     f'<pre>{escape(script.get("script", script.get("available", "")))}</pre></details>')
    parts.append('<p><a href="#canvas">Back to overview</a></p></article>')
    return "".join(parts)


def render(data):
    states = {state["id"]: state for state in data["states"]}
    incoming = defaultdict(list)
    for action in data["actions"]:
        incoming[action["to"]].append(action)
    groups = {group["id"]: group for group in data["analysisGroups"]}
    membership = {}
    for group in groups.values():
        path = [group["title"]]
        parent = group.get("parentId")
        while parent in groups:
            path.append(groups[parent]["title"])
            parent = groups[parent].get("parentId")
        for ident in group["stateIds"]:
            membership[ident] = " / ".join(reversed(path))
    title = escape(data["project"])
    graph = overview(states, incoming)
    index = "".join(f"<li>{node_link(state)}</li>" for state in states.values())
    nodes = "".join(details(state, incoming[ident], states, data["artifacts"], membership.get(ident))
                    for ident, state in states.items())
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<title>{title} · SaigenBio Canvas</title><style>{STYLE}</style></head>
<body><header><h1>{title}</h1><p>SaigenBio Canvas · Revision {data["revision"]}</p></header>
<main><section id="canvas"><h2>Canvas overview</h2>{graph}</section>
{"<nav aria-label='Results'><h2>Results</h2><ul>" + index + "</ul></nav>" if index else ""}
{nodes}</main></body></html>
"""
