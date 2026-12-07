local gc = require "grain_class"
local _M = {}
local function positive(v) return type(v) == "number" and v > 0 and v < math.huge end
function _M.compute(bitrate_bps, w, h, fps)
  if not (positive(bitrate_bps) and positive(w) and positive(h) and positive(fps)) then return nil end
  return bitrate_bps / (w * h * fps)
end
function _M.verdict(profile_id, bitrate_bps, w, h, fps)
  local class, spec = gc.of(profile_id)
  if not class then return "UNCLASSIFIED", nil, nil end
  local bpp = _M.compute(bitrate_bps, w, h, fps)
  if not bpp then return "NO_DATA", nil, spec.bpp_floor end
  if bpp < spec.bpp_floor then return "GRAIN_RISK", bpp, spec.bpp_floor end
  return "OK", bpp, spec.bpp_floor
end
return _M
