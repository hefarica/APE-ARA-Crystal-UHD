local gc = require "grain_class"
local fl = require "floor_lock"
local tl = require "telemetry"
local _M = {}
function _M.run(profile_id, variants)
  local class = gc.of(profile_id)
  if not class then return variants end
  local locked = fl.lock(profile_id, variants)
  tl.emit(profile_id, #locked < #variants and "LOCKED" or "PASS", nil, nil)
  return locked
end
return _M
