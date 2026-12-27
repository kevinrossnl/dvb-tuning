/* The search page: the ready-made queries, their fields and the result table. The queries run in worker.js. */
"use strict";
const $ = (id) => document.getElementById(id);
let queries = [];
let worker = null;
let busy = false;
let asked = false; // the address has a search in it: run it when the data are there

function say(text) { $("status").textContent = text; }

function setBusy(on) {
	busy = on;
	$("stop").disabled = !on;
	document.querySelector("#form button[type=submit]").disabled = on;
}

function start() {
	worker = new Worker("worker.js");
	worker.onmessage = ({ data }) => {
		if (data.type === "ready") {
			$("form").hidden = false;
			say("Data of " + data.info.generated + ".");
			if (asked) { asked = false; $("form").requestSubmit(); }
		} else if (data.type === "failed") {
			say("The search is not available: " + data.text + ". The page needs a web server: it does not work from a file.");
		} else if (data.type === "error") {
			setBusy(false);
			say("The query failed: " + data.text);
		} else {
			setBusy(false);
			show(data);
		}
	};
	worker.onerror = (e) => { setBusy(false); say("The search is not available: " + (e.message || "the library did not load") + "."); };
}

function cell(tag, value) {
	const el = document.createElement(tag);
	el.textContent = value === null ? "" : String(value);
	if (typeof value === "number") el.className = "n";
	return el;
}

function show({ columns, rows, more }) {
	const head = document.createElement("thead");
	const body = document.createElement("tbody");
	const top = head.appendChild(document.createElement("tr"));
	for (const c of columns) top.append(cell("th", c));
	for (const r of rows) {
		const tr = body.appendChild(document.createElement("tr"));
		for (const v of r) tr.append(cell("td", v));
	}
	$("result").replaceChildren(head, body);
	say(more ? "The first " + rows.length + " rows; narrow the search to see the others." : rows.length + (rows.length === 1 ? " row." : " rows."));
}

function choose() {
	const q = queries[$("query").selectedIndex];
	$("sql").value = q.sql;
	$("params").replaceChildren(...q.params.map((p) => {
		const line = document.createElement("p");
		const label = document.createElement("label");
		const input = document.createElement("input");
		input.id = "param-" + p.name;
		input.name = p.name;
		input.value = p.value;
		label.htmlFor = input.id;
		label.textContent = p.label;
		line.append(label, " ", input);
		return line;
	}));
}

/* A search with its fields is in the address (#line?place=19.2E&mhz=11494), so a link can point at an answer. */
function fromAddress() {
	const [id, fields] = location.hash.slice(1).split("?");
	const found = queries.findIndex((q) => q.id === id);
	if (found < 0) return false;
	$("query").selectedIndex = found;
	choose();
	for (const [name, value] of new URLSearchParams(fields || "")) {
		const input = $("param-" + name);
		if (input) input.value = value;
	}
	return true;
}

function toAddress() {
	const q = queries[$("query").selectedIndex];
	if ($("sql").value !== q.sql) return history.replaceState(null, "", location.pathname); // SQL typed by hand
	const fields = new URLSearchParams();
	for (const input of $("params").querySelectorAll("input")) fields.set(input.name, input.value.trim());
	history.replaceState(null, "", "#" + q.id + "?" + fields);
}

$("query").addEventListener("change", choose);
window.addEventListener("hashchange", () => { if (fromAddress() && !busy && !$("form").hidden) $("form").requestSubmit(); });
$("form").addEventListener("submit", (event) => {
	event.preventDefault();
	if (busy) return;
	const params = {};
	for (const input of $("params").querySelectorAll("input")) params["$" + input.name] = input.value.trim();
	toAddress();
	setBusy(true);
	say("Searching...");
	worker.postMessage({ sql: $("sql").value, params });
});
$("stop").addEventListener("click", () => {
	worker.terminate();
	setBusy(false);
	start();
	say("Stopped.");
});

say("Loading the data...");
fetch("queries.json").then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then((found) => {
	queries = found;
	$("query").replaceChildren(...queries.map((q) => new Option(q.title, q.id)));
	choose();
	asked = fromAddress();
	start();
}).catch((e) => say("The search is not available: " + e.message + ". The page needs a web server: it does not work from a file."));
