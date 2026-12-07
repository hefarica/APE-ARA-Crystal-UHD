local root = arg[0]:match("^(.*[/\\])") or "./"
package.path = root.."?.lua;"..package.path
local gate = require "bpp_gate"
local log = require "telemetry"
local verdict,bpp,floor = gate.verdict(arg[1],tonumber(arg[2]),tonumber(arg[3]),tonumber(arg[4]),tonumber(arg[5]))
log.emit(arg[1],verdict,bpp,floor)
io.write(verdict.."\t"..tostring(bpp or "NA").."\t"..tostring(floor or "NA").."\n")
