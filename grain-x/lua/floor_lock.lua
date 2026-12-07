local bl = require "bpp_gate"
local tl = require "telemetry"
local _M = {}
function _M.lock(profile_id, variants)
  local out = {}
  for _, v in ipairs(variants) do
    local verdict, bpp, floor = bl.verdict(profile_id, v.bandwidth, v.width, v.height, v.fps)
    tl.emit(profile_id, verdict, bpp, floor)
    if verdict ~= "GRAIN_RISK" then out[#out + 1] = v end
  end
  if #out == 0 then return variants end
  return out
end
return _M
