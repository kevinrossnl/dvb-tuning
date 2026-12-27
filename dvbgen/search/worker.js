/* Runs the queries of the search page away from the page itself, so a slow one can be stopped. */
"use strict";
const MAX_ROWS = 1000;
let db = null;

async function open() {
	importScripts("sqljs/sql-wasm.js");
	const SQL = await initSqlJs({ locateFile: (name) => "sqljs/" + name });
	const answer = await fetch("dvb-tuning.sqlite");
	if (!answer.ok) throw new Error("dvb-tuning.sqlite: HTTP " + answer.status);
	db = new SQL.Database(new Uint8Array(await answer.arrayBuffer()));
	const info = {};
	for (const [key, value] of db.exec("SELECT key, value FROM info")[0].values) info[key] = value;
	return info;
}

function run(sql, params) {
	const statement = db.prepare(sql);
	try {
		// only the parameters the query names: SQL typed by hand need not use them all
		const used = {};
		for (const [name, value] of Object.entries(params)) if (sql.includes(name)) used[name] = value;
		statement.bind(used);
		const rows = [];
		let more = false;
		while (statement.step()) {
			if (rows.length === MAX_ROWS) { more = true; break; }
			rows.push(statement.get());
		}
		return { columns: statement.getColumnNames(), rows, more };
	} finally {
		statement.free();
	}
}

const ready = open();
ready.then((info) => postMessage({ type: "ready", info }), (e) => postMessage({ type: "failed", text: String(e.message || e) }));
onmessage = async (event) => {
	try {
		await ready;
		postMessage({ type: "result", ...run(event.data.sql, event.data.params) });
	} catch (e) {
		postMessage({ type: "error", text: String(e.message || e) });
	}
};
