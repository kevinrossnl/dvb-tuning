/* The page of a country in map/: the search field, and the chosen area on the map. Without this script the links still work. */
"use strict";
(() => {
	const letters = { "ł": "l", "ø": "o", "đ": "d", "ß": "ss", "æ": "ae", "œ": "oe", "ı": "i" };
	const plain = (text) => text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[łøđßæœı]/g, (c) => letters[c])
		.replace(/[^\p{L}\p{N}]+/gu, " ").trim();
	const field = document.getElementById("q");
	const found = document.getElementById("found");
	const rows = [...document.querySelectorAll(".regions > li")].map((row) => ({
		row, text: " " + plain(row.textContent), outline: document.getElementById(row.id.replace("area-", "outline-")),
	}));

	function search() {
		const wanted = plain(field.value);
		let hits = 0;
		for (const { row, text, outline } of rows) {
			const hit = text.includes(" " + wanted);
			hits += hit;
			row.hidden = !hit;
			for (const more of row.querySelectorAll("details")) more.open = Boolean(wanted) && plain(more.textContent).includes(wanted);
			if (outline) outline.classList.toggle("off", !hit);
		}
		found.textContent = !wanted ? "" : hits ? `${hits} ${hits === 1 ? "region" : "regions"}`
			: "Not found. The list only has the places of transmitters: tap your area on the map.";
	}

	function choose() {
		for (const { row, outline } of rows) if (outline) outline.classList.toggle("on", "#" + row.id === location.hash);
	}

	field.addEventListener("input", search);
	document.querySelector("svg.map").addEventListener("click", () => { field.value = ""; search(); }); // a hidden row can not be shown
	window.addEventListener("hashchange", choose);
	document.getElementById("search").hidden = false;
	if (field.value) search(); // the browser fills it in again after "back"
	choose();
})();
