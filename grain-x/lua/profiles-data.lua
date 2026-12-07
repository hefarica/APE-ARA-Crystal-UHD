-- Generated from grain_contract.json and profiles.json; do not edit.
return { classes = {
  ["G0_clean"] = { bpp_floor = 0.045, temporal = false, cas = 0.25 },
  ["G1_light"] = { bpp_floor = 0.06, temporal = false, cas = 0.45 },
  ["G2_heavy"] = { bpp_floor = 0.07, temporal = false, cas = 0.3 },
  ["G3_upscale"] = { bpp_floor = 0.075, temporal = true, cas = 0.2 },
}, profiles = {
  ["P0"] = "G2_heavy",
  ["P0.5"] = "G1_light",
  ["P1"] = "G3_upscale",
  ["P1.5"] = "G3_upscale",
  ["P2"] = "G2_heavy",
  ["P2.5"] = "G1_light",
  ["P3"] = "G1_light",
  ["P3.5"] = "G1_light",
  ["P4"] = "G3_upscale",
  ["P4.5"] = "G3_upscale",
  ["P5"] = "G3_upscale",
  ["P5.5"] = "G3_upscale",
} }
