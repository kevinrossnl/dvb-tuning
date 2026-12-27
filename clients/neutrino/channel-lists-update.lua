-- Channel Lists Update for Neutrino (gui-neutrino, neutrino-ddt, neutrino-tangos): a menu for
-- channel-lists-update-neutrino.sh of the dvb-tuning project. Update the scan lists, put them back, choose the country
-- (and part) of terrestrial.xml. Every action runs the script and shows how it went, then the last lines it wrote.
-- Lua API used: menu, hintbox and messagebox of Neutrino's Lua plugins (src/gui/lua), the same in the three forks.

local TITLE = "Channel Lists Update"
local SCRIPT_NAME = "channel-lists-update-neutrino.sh"
local SHOWN_LINES = 14

local function plugin_dir()
	local src = debug.getinfo(1, "S").source or ""
	return src:match("^@(.*/)") or "/var/tuxbox/plugins/"
end

local function find_script()
	local dirs = { plugin_dir(), "/var/tuxbox/plugins/", "/etc/neutrino/plugins/", "/usr/share/tuxbox/neutrino/plugins/", "/var/bin/", "/usr/bin/" }
	for _, dir in ipairs(dirs) do
		local f = io.open(dir .. SCRIPT_NAME, "r")
		if f then
			f:close()
			return dir .. SCRIPT_NAME
		end
	end
	return nil
end

-- Run the script with args (made only of fixed words and checked codes); return what it wrote and its exit code
-- (0 done, 1 refused or failed, 2 wrong use). The code comes on a last line of its own: io.popen's close gives it
-- only from Lua 5.2 on.
local function run(args)
	local script = find_script()
	if not script then
		return "ERROR: " .. SCRIPT_NAME .. " not found next to this plugin", 1
	end
	local h = hintbox.new{ caption = TITLE, text = "Please wait ..." }
	h:paint()
	local p = io.popen("sh '" .. script .. "' " .. args .. " 2>&1; echo \"@exit=$?\"")
	local out = ""
	if p then
		out = p:read("*a") or ""
		p:close()
	end
	h:hide()
	local code = tonumber(out:match("@exit=(%d+)%s*$") or "1")
	out = out:gsub("@exit=%d+%s*$", "")
	return out, code
end

local function last_lines(text, n)
	local lines = {}
	for line in text:gmatch("[^\n]+") do
		lines[#lines + 1] = line
	end
	if #lines == 0 then
		return "(no output)"
	end
	local first = math.max(1, #lines - n + 1)
	return table.concat(lines, "\n", first)
end

local function show(text)
	messagebox.exec{ title = TITLE, text = last_lines(text, SHOWN_LINES), buttons = { "ok" } }
end

-- How a run went, in one line above its output: the error of a failed run, otherwise done (ok: the line for a run
-- that changed something).
local function result(out, code, ok)
	if code ~= 0 then
		local err = nil
		for line in out:gmatch("[^\n]+") do
			err = line:match("^ERROR: (.*)") or err
		end
		return "Failed: " .. (err or "see the lines below")
	end
	if out:find("up to date", 1, true) then
		return "The lists are up to date."
	end
	return ok
end

-- Show the result line, then the last lines of the script.
local function show_result(out, code, ok)
	show(result(out, code, ok) .. "\n\n" .. last_lines(out, SHOWN_LINES - 2))
end

-- zapit-bg: zapit reads the lists again after the script has ended, not while this menu waits for it.
function update_now()
	local out, code = run("-R zapit-bg update")
	local ok = "Done: nothing was installed."
	if out:find("installed ", 1, true) then
		ok = "Lists updated."
	end
	show_result(out, code, ok)
	return MENU_RETURN.REPAINT
end

function restore_previous()
	local out, code = run("-R zapit-bg previous")
	show_result(out, code, "Done.")
	return MENU_RETURN.REPAINT
end

function restore_original()
	local answer = messagebox.exec{ title = TITLE, text = "Put the lists of the image back?", buttons = { "yes", "no" },
		default = "no" }
	if answer == "yes" then
		local out, code = run("-R zapit-bg original")
		show_result(out, code, "Done.")
	end
	return MENU_RETURN.REPAINT
end

function show_status()
	show(run("status"))
	return MENU_RETURN.REPAINT
end

-- A country code as the script takes it: nl, gb-2, generic, generic-1 or auto. Always true or false: the code goes
-- into the command line of the script.
local function valid_code(code)
	if code == nil then
		return false
	end
	if code == "auto" or code:match("^%l%l$") or code:match("^%l%l%-%d%d?$") or code:match("^generic$")
		or code:match("^generic%-%d%d?$") then
		return true
	end
	return false
end

function set_country(code)
	if valid_code(code) then
		local out, rc = run("-R zapit-bg -o terrestrial -c " .. code .. " update")
		local ok = "terrestrial.xml of " .. code .. " installed."
		if code == "auto" then
			-- the script says which country it found, or that it found none
			local found = out:match("auto: country (%S+),")
			ok = found and ("terrestrial.xml of " .. found .. " installed.") or "No country found: choose one."
		end
		show_result(out, rc, ok)
	end
	return MENU_RETURN.EXIT_ALL
end

-- A country in parts: one line per part with its regions ("gb-2  236 regions: first ... last").
function choose_part(country)
	if not valid_code(country) then
		return MENU_RETURN.REPAINT
	end
	local out = run("countries " .. country)
	local m = menu.new{ name = "terrestrial.xml: " .. country, icon = "settings" }
	m:addItem{ type = "back" }
	m:addItem{ type = "separatorline" }
	local found = false
	for line in out:gmatch("[^\n]+") do
		local code = line:match("^(%S+)%s")
		if valid_code(code) then
			m:addItem{ type = "forwarder", name = line, action = "set_country", id = code }
			found = true
		end
	end
	if not found then
		show(out)
		return MENU_RETURN.REPAINT
	end
	m:exec()
	return MENU_RETURN.REPAINT
end

function choose_country()
	local out = run("countries")
	local m = menu.new{ name = "Country of terrestrial.xml", icon = "settings" }
	m:addItem{ type = "back" }
	m:addItem{ type = "separatorline" }
	m:addItem{ type = "forwarder", name = "Proposal (from the scan settings or the time zone)", action = "set_country", id = "auto" }
	local found = false
	for line in out:gmatch("[^\n]+") do
		local code = line:match("^(%S+)")
		if valid_code(code) then
			local action = "set_country"
			if line:find("parts", 1, true) then
				action = "choose_part"
			end
			m:addItem{ type = "forwarder", name = line, action = action, id = code }
			found = true
		end
	end
	if not found then
		show(out)
		return MENU_RETURN.REPAINT
	end
	m:exec()
	return MENU_RETURN.REPAINT
end

local m = menu.new{ name = TITLE, icon = "settings" }
m:addItem{ type = "back" }
m:addItem{ type = "separatorline" }
m:addItem{ type = "forwarder", name = "Update the lists now", action = "update_now", id = "update" }
m:addItem{ type = "forwarder", name = "Choose the country of terrestrial.xml", action = "choose_country", id = "country" }
m:addItem{ type = "forwarder", name = "Settings and installed lists", action = "show_status", id = "status" }
m:addItem{ type = "separatorline" }
m:addItem{ type = "forwarder", name = "Put the previous lists back", action = "restore_previous", id = "previous" }
m:addItem{ type = "forwarder", name = "Put the lists of the image back", action = "restore_original", id = "original" }
m:exec()
