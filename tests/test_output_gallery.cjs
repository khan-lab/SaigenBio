// Exercise gallery controls with the same item shape used by the live and offline viewers.
const assert = require("node:assert/strict");
class Element {
  constructor(tag) { this.tag = tag; this.dataset = {}; this.children = []; this.attrs = {}; this.classList = {add: cls => this.className = cls}; }
  append(node) { this.children.push(node); }
  replaceChildren() { this.children = []; }
  setAttribute(k,v) { this.attrs[k] = v; }
  getBoundingClientRect() { return {left:0}; }
  focus() { document.activeElement=this; }
  createTHead() { return this.child("thead"); }
  createTBody() { return this.child("tbody"); }
  insertRow() { return this.child("tr"); }
  child(tag) { const node=new Element(tag); this.append(node); return node; }
  descendants() { return this.children.flatMap(c => [c,...c.descendants()]); }
}
global.document = {createElement: tag => new Element(tag)};
require("../ui/output-gallery.js");
const fig={id:"f",name:"Plot.svg",image:"data:image/svg+xml;base64,AA=="};
const sheet={id:"t",name:"Counts.tsv",table:{columns:["sample","counts"],rows:[["a","10"]]},embedded:true};
const root=new Element("div"), selected=[];
SaigenOutputGallery.mount(root,[fig,sheet],{selected:"t",onSelect:id=>selected.push(id)});
const find=cls=>root.descendants().find(n=>n.className===cls);
const strip=find("gallery-strip");
assert.equal(find("gallery-heading").children[0].textContent,sheet.name);
assert.equal(find("gallery-stage").descendants().filter(n=>n.tag==="td").length,2);
assert.equal(strip.children[1].attrs["aria-pressed"],"true");
assert.ok(!root.descendants().some(n=>n.tag==="a"));
strip.children[1].focus();
strip.onkeydown({key:"ArrowLeft",preventDefault(){}});
assert.equal(document.activeElement,strip.children[0]);
assert.deepEqual(selected,["t","f"]);
assert.equal(find("gallery-stage").children[0].src,fig.image);
const single=new Element("div");
SaigenOutputGallery.mount(single,[{...sheet,download:"/api/artifacts/t"}]);
assert.ok(!single.descendants().some(n=>n.className==="gallery-nav"));
assert.equal(single.descendants().find(n=>n.tag==="a").download,"Counts.tsv");
console.log("Output gallery: initial selection, keyboard movement, single previews and scoped downloads passed.");
