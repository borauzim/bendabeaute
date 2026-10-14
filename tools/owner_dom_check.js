/* Exécution des interactions sur un DOM simulé lorsque le navigateur est indisponible.
   Ce contrôle ne valide pas la mise en page CSS. Il n'utilise que des données fictives. */
'use strict';
const fs = require('fs');
const vm = require('vm');
const {fileURLToPath} = require('url');
const {webcrypto} = require('crypto');
const html = fs.readFileSync(process.argv[2] || 'tools/previews/owner-browser.html', 'utf8');
const decode = value => value.replace(/&quot;/g, '"').replace(/&#10;/g, '\n').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>');
class DOMEvent {
  constructor(type, options = {}) { this.type = type; Object.assign(this, options); this.defaultPrevented = false; }
  preventDefault() { this.defaultPrevented = true; }
}
class DOMNode {
  constructor(tag = '') {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null; this.attributes = {}; this.listeners = new Map(); this._text = ''; this._value = undefined;
    this.disabled = false; this.checked = false; this.hidden = false; this.style = {}; this.files = [];
    this.dataset = new Proxy({}, {get: (_, key) => this.attributes['data-' + key.replace(/[A-Z]/g, char => '-' + char.toLowerCase())],
      set: (_, key, value) => { this.attributes['data-' + key.replace(/[A-Z]/g, char => '-' + char.toLowerCase())] = String(value); return true; }});
    this.classList = {contains: value => this.className.split(/\s+/).includes(value), toggle: (value, enabled) => {
      const set = new Set(this.className.split(/\s+/).filter(Boolean)); const yes = enabled === undefined ? !set.has(value) : enabled;
      if (yes) set.add(value); else set.delete(value); this.className = [...set].join(' '); return yes;
    }};
    this.classList.add = (...values) => values.forEach(value => this.classList.toggle(value, true));
    this.classList.remove = (...values) => values.forEach(value => this.classList.toggle(value, false));
  }
  get id() { return this.attributes.id || ''; } set id(value) { this.attributes.id = value; }
  get className() { return this.attributes.class || ''; } set className(value) { this.attributes.class = value; }
  get type() { return this.attributes.type || ''; } set type(value) { this.attributes.type = value; }
  get href() { return this.attributes.href || ''; } set href(value) { this.attributes.href = value; }
  get src() { return this.attributes.src || ''; } set src(value) { this.attributes.src = value; }
  get options() { return this.children.filter(child => child.tagName === 'OPTION'); }
  get value() {
    if (this._value !== undefined) return this._value;
    if (this.tagName === 'SELECT') return (this.options.find(item => 'selected' in item.attributes) || this.options[0])?.value || '';
    if (this.tagName === 'TEXTAREA') return this._text;
    return this.attributes.value || '';
  }
  set value(value) { this._value = String(value); }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set textContent(value) { this._text = String(value); this.children = []; }
  setAttribute(name, value) { this.attributes[name] = String(value); if (name === 'hidden') this.hidden = true; if (name === 'disabled') this.disabled = true; }
  getAttribute(name) { return this.attributes[name] ?? null; }
  removeAttribute(name) { delete this.attributes[name]; }
  append(...nodes) { nodes.forEach(child => { if (typeof child === 'string') { const text = new DOMNode(); text.textContent = child; child = text; } if (child.parentNode) child.parentNode.children = child.parentNode.children.filter(node => node !== child); child.parentNode = this; this.children.push(child); }); }
  insertBefore(child, reference) { if (child.parentNode) child.parentNode.children = child.parentNode.children.filter(node => node !== child); const index = this.children.indexOf(reference); if (index < 0) throw new Error('Reference node is not a child'); child.parentNode = this; this.children.splice(index, 0, child); return child; }
  contains(other) { for (let node = other; node; node = node.parentNode) if (node === this) return true; return false; }
  setCustomValidity(message) { this.validationMessage = message; }
  replaceChildren(...nodes) { this.children.forEach(child => { child.parentNode = null; }); this.children = []; this._text = ''; if (this.tagName === 'SELECT') this._value = undefined; this.append(...nodes); }
  addEventListener(type, handler) { const handlers = this.listeners.get(type) || []; handlers.push(handler); this.listeners.set(type, handlers); }
  dispatchEvent(event) {
    if (!event.target) event.target = this;
    event.currentTarget = this;
    if (typeof this['on' + event.type] === 'function') this['on' + event.type](event);
    (this.listeners.get(event.type) || []).forEach(handler => handler(event));
    if (event.bubbles && this.parentNode) this.parentNode.dispatchEvent(event);
    return !event.defaultPrevented;
  }
  click() { if (!this.disabled) this.dispatchEvent(new DOMEvent('click', {bubbles: true})); }
  focus() {} select() {} scrollIntoView() {} showModal() { this.open = true; } close() { this.open = false; }
  reportValidity() {
    if (this.validationMessage) return false;
    if (this.tagName === 'FORM') return this.querySelectorAll('input,select,textarea').every(node => node.disabled || node.reportValidity());
    if (this.required && !this.value) return false;
    if (this.type === 'number' && this.value) return Number.isFinite(Number(this.value)) && (this.min === undefined || Number(this.value) >= Number(this.min)) && (this.max === undefined || Number(this.value) <= Number(this.max));
    return true;
  }
  reset() { this.dispatchEvent(new DOMEvent('reset')); this.querySelectorAll('input,select,textarea').forEach(node => { node._value = undefined; node.checked = 'checked' in node.attributes; if (node.type === 'file') node.files = []; }); }
  closest(selector) { for (let node = this; node; node = node.parentNode) if (node.matches(selector)) return node; return null; }
  matches(selector) {
    if (selector.includes(',')) return selector.split(',').some(part => this.matches(part.trim()));
    const pieces = selector.trim().split(/\s+(?![^\[]*\])/);
    if (pieces.length > 1) { const last = pieces.pop(); return this.matches(last) && Boolean(this.parentNode?.closest(pieces.join(' '))); }
    if (selector.includes('>')) { const [parent, child] = selector.split('>'); return this.matches(child.trim()) && Boolean(this.parentNode?.matches(parent.trim())); }
    const attrs = [...selector.matchAll(/\[([^=\]]+)(?:="([^"]*)")?\]/g)];
    if (!attrs.every(([, name, value]) => value === undefined ? name in this.attributes : this.attributes[name] === value)) return false;
    const plain = selector.replace(/\[[^\]]+\]/g, '');
    const id = plain.match(/#([\w-]+)/); if (id && id[1] !== this.id) return false;
    const classes = [...plain.matchAll(/\.([\w-]+)/g)]; if (!classes.every(([, value]) => this.classList.contains(value))) return false;
    const tag = plain.match(/^[\w-]+/); return !tag || tag[0].toUpperCase() === this.tagName;
  }
  querySelectorAll(selector) { const result = []; const visit = node => node.children.forEach(child => { if (child.matches(selector)) result.push(child); visit(child); }); visit(this); return result; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
}
const document = new DOMNode('#document');
document.__simulatedDOM = true;
document.createElement = tag => new DOMNode(tag);
document.getElementById = id => document.querySelector('#' + id);
const voids = new Set(['meta', 'link', 'img', 'input', 'br', 'hr', 'source', 'wbr']);
const withoutScripts = html.replace(/<script\b([^>]*)>[\s\S]*?<\/script>/g, (whole, attrs) => attrs.includes('application/json') ? whole : '');
const stack = [document];
for (const token of withoutScripts.match(/<!--[^]*?-->|<![^>]*>|<[^>]+>|[^<]+/g)) {
  if (token.startsWith('<!')) continue;
  if (token.startsWith('</')) { const tag = token.slice(2, -1).trim().toUpperCase(); while (stack.length > 1) if (stack.pop().tagName === tag) break; continue; }
  if (token.startsWith('<')) {
    const tag = token.match(/^<([\w-]+)/)[1]; const node = new DOMNode(tag);
    for (const [, name, double, single, bare] of token.slice(tag.length + 1, -1).matchAll(/([\w-]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) {
      const value = decode(double ?? single ?? bare ?? ''); node.setAttribute(name, value);
      if (['required', 'checked'].includes(name)) node[name] = true;
      if (['min', 'max', 'step'].includes(name)) node[name] = value;
    }
    stack.at(-1).append(node); if (!voids.has(tag.toLowerCase())) stack.push(node);
  } else stack.at(-1)._text += decode(token);
}
document.body = document.querySelector('body'); document.documentElement = document.querySelector('html');
const window = new DOMNode('#window');
const storage = new Map();
const context = {document, window, console, Event: DOMEvent, CustomEvent: DOMEvent, URL, URLSearchParams, crypto: webcrypto, FormData: globalThis.FormData, File: globalThis.File, Blob: globalThis.Blob,
  navigator: {}, localStorage: {getItem: key => storage.get(key) || null, setItem: (key, value) => storage.set(key, value)},
  sessionStorage: {getItem: key => storage.get('session:' + key) || null, setItem: (key, value) => storage.set('session:' + key, value)},
  location: {hash: '', protocol: 'file:'}, history: {pushState: (_, __, hash) => { context.location.hash = hash; }},
  setTimeout, clearTimeout, setInterval: () => 0, clearInterval: () => {}};
Object.assign(window, context); window.innerWidth = 1440; window.scrollTo = () => {};
// Lire les champs du formulaire simulé, comme FormData(HTMLFormElement).
class DOMFormData extends globalThis.FormData {
  constructor(form) {
    super();
    if (!form) return;
    for (const input of form.querySelectorAll('input,select,textarea')) {
      const name = input.getAttribute('name');
      if (!name || input.disabled || ['checkbox', 'radio'].includes(input.type) && !input.checked) continue;
      if (input.type === 'file') { for (const file of input.files) this.append(name, file); }
      else this.append(name, input.value);
    }
  }
}
context.FormData = window.FormData = DOMFormData;
vm.createContext(context);
for (const [, attrs, inline] of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)) {
  if (attrs.includes('application/json')) continue;
  const source = attrs.match(/src="([^"]+)"/);
  const code = source ? fs.readFileSync(fileURLToPath(new URL(source[1])), 'utf8') : inline;
  vm.runInContext(code, context, {filename: source ? source[1] : 'fixture-inline'});
  // A browser exposes properties set on window as global variables.
  for (const [key, value] of Object.entries(window)) if (!(key in context) && !key.startsWith('_')) context[key] = value;
}
window.dispatchEvent(new DOMEvent('load'));
setTimeout(() => {
  const output = document.getElementById('owner-check-result');
  if (!output) { console.error('Interaction check did not finish.', {loadHandlers: window.listeners.get('load')?.length, loading: document.getElementById('owner-loading')?.textContent, errors: context.ownerBrowserErrors, status: document.body.dataset.browserCheck}); process.exitCode = 1; return; }
  const result = JSON.parse(output.textContent); console.log(JSON.stringify(result, null, 2));
  if (result.status !== 'passed') console.log('Diagnostic', JSON.stringify({requests: context.ownerRequests, prices: context.OWNER_FIXTURE.catalogue, status: document.getElementById('status')?.textContent}));
  if (result.status !== 'passed') process.exitCode = 1;
}, 10000);
