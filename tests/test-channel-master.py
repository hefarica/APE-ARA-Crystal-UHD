import json
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import channel_master as cm  # noqa: E402

CHANNEL = cm.Channel("ch-1", "principal", 1090736, "COL┃ TELE CARIBE FHD",
                     "COL┃ COLOMBIA", "https://logo.example/x.png", "principal-1090736")

MASTER = """#EXTM3U
#EXT-X-STREAM-INF:BANDWIDTH=8000000,RESOLUTION=3840x2160,CODECS="hvc1.2.4.L153",FRAME-RATE=60.000,VIDEO-RANGE=PQ
v4k.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=5200000,RESOLUTION=1920x1080,CODECS="avc1.640028",FRAME-RATE=60.000
v1080avc.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=4000000,RESOLUTION=1920x1080,CODECS="av01.0.08M.08",FRAME-RATE=60.000
v1080av1.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.4d401f",FRAME-RATE=30.000
v720.m3u8
#EXT-X-STREAM-INF:BANDWIDTH=9000000,RESOLUTION=7680x4320,CODECS="hvc1",FRAME-RATE=30.000
v8k.m3u8
"""

MEDIA = """#EXTM3U
#EXT-X-VERSION:3
#EXT-X-TARGETDURATION:6
#EXTINF:6.000,
seg0.ts
#EXTINF:6.000,
seg1.ts
"""

BASE = "https://provider.example/live/user/pass/1090736.m3u8"


class LabReference(unittest.TestCase):
    def test_lab_counts(self):
        lab = cm.load_lab()
        self.assertEqual(lab["schema"], "ape.lab.master/1")
        self.assertEqual(lab["counts"]["profiles"], 12)
        self.assertEqual(lab["counts"]["stage_variants"], 84)
        self.assertEqual(lab["counts"]["canvas_cells"], 60)
        self.assertEqual(lab["counts"]["norms"], 13)
        self.assertEqual(len(lab["sources"]), 3)
        self.assertEqual(lab["sources"][-1]["sha256"],
                         "4892103a2cbdd26cce8c1140def48e6690472f5a11496ca38bfb987c408f2aa8")
        self.assertEqual(lab["sources"][-1]["sheets"], 43)
        for source in lab["sources"]:
            self.assertRegex(source["sha256"], r"^[a-f0-9]{64}$")

    def test_twelve_profiles(self):
        profiles = cm.profiles()
        self.assertEqual(len(profiles), 12)
        self.assertEqual(tuple(profiles), cm.PROFILE_IDS)
        p0, p3 = profiles["P0"], profiles["P3"]
        self.assertEqual(p0.track, "7680x4320")
        self.assertEqual(p0.fps, 30)
        self.assertEqual(p0.threshold, 0.99)
        self.assertIn("HDR", p0.cls)
        self.assertEqual(len(p0.stages), 7)
        self.assertEqual(len(p0.canvas), 5)
        self.assertEqual(p3.track, "1920x1080")
        self.assertEqual(p3.fps, 60)
        self.assertEqual(p3.threshold, 0.98)
        self.assertIn("SDR", p3.cls)
        self.assertEqual(len(p3.stages), 7)

    def test_stage_variants_are_reference_only(self):
        profiles = cm.profiles()
        stages = sum(len(p.stages) for p in profiles.values())
        self.assertEqual(stages, 84)
        for profile in profiles.values():
            for stage in profile.stages:
                self.assertEqual(set(stage), {"stage", "role", "filter", "source"})
                self.assertTrue(stage["stage"].startswith("L"))


class Playlists(unittest.TestCase):
    def test_parse_master(self):
        parsed = cm.parse_master(MASTER, BASE)
        self.assertFalse(parsed.media_only)
        self.assertEqual(len(parsed.variants), 5)
        self.assertEqual(parsed.segments, 0)
        first = parsed.variants[0]
        self.assertEqual((first.width, first.height), (3840, 2160))
        self.assertEqual(first.bandwidth, 8000000)
        self.assertEqual(first.fps, 60.0)
        self.assertEqual(first.hdr, "PQ")
        self.assertEqual(first.uri, "https://provider.example/live/user/pass/v4k.m3u8")

    def test_parse_media_playlist(self):
        parsed = cm.parse_master(MEDIA, BASE)
        self.assertTrue(parsed.media_only)
        self.assertEqual(parsed.variants, ())
        self.assertEqual(parsed.segments, 2)

    def test_empty_playlist_is_failure(self):
        parsed = cm.parse_master("", BASE)
        self.assertTrue(parsed.media_only)
        self.assertEqual(parsed.segments, 0)
        recipe = cm.assemble(CHANNEL, cm.profiles()["P3"], parsed)
        self.assertEqual(recipe.status, "ASSEMBLED_FAIL")
        self.assertEqual(recipe.gates[0].id, "manifest")
        self.assertEqual(recipe.gates[0].status, "FAIL")


class Selection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profiles = cm.profiles()
        cls.parsed = cm.parse_master(MASTER, BASE)

    def test_best_variant_per_profile(self):
        cases = {"P0": (3840, 2160), "P1": (3840, 2160), "P2": (3840, 2160),
                 "P3": (1920, 1080), "P4": (1280, 720)}
        for pid, expected in cases.items():
            recipe = cm.assemble(CHANNEL, self.profiles[pid], self.parsed)
            self.assertEqual(recipe.status, "ASSEMBLED", pid)
            self.assertEqual((recipe.variant.width, recipe.variant.height), expected, pid)
            self.assertEqual(recipe.delivery_height, expected[1], pid)

    def test_profile_above_available_fails_closed(self):
        for pid in ("P5", "P5.5"):
            recipe = cm.assemble(CHANNEL, self.profiles[pid], self.parsed)
            self.assertEqual(recipe.status, "ASSEMBLED_FAIL", pid)
            self.assertIsNone(recipe.variant)
            self.assertEqual(recipe.gates[1].id, "variant")
            self.assertEqual(recipe.gates[1].status, "FAIL")

    def test_codec_preference_hevc_av1_avc(self):
        def build(codecs):
            lines = ["#EXTM3U"]
            for idx, codec in enumerate(codecs):
                lines.append(f'#EXT-X-STREAM-INF:BANDWIDTH={9000000 - idx},RESOLUTION=3840x2160,CODECS="{codec}"')
                lines.append(f"v{idx}.m3u8")
            return cm.parse_master("\n".join(lines), BASE)

        p1 = self.profiles["P1"]
        hevc = cm.assemble(CHANNEL, p1, build(["hvc1.2.4.L153", "av01.0.08M.08", "avc1.640028"]))
        self.assertEqual(hevc.variant.codec, "hvc1.2.4.L153")
        av1 = cm.assemble(CHANNEL, p1, build(["av01.0.08M.08", "avc1.640028"]))
        self.assertEqual(av1.variant.codec, "av01.0.08M.08")
        avc = cm.assemble(CHANNEL, p1, build(["avc1.640028"]))
        self.assertEqual(avc.variant.codec, "avc1.640028")

    def test_delivery_never_upscales(self):
        p5 = self.profiles["P5"]
        recipe = cm.assemble(CHANNEL, p5, self.parsed)
        self.assertIsNone(recipe.delivery_height)
        self.assertEqual(recipe.track, "854x480")
        self.assertEqual(recipe.player_cap, (3840, 2160))


class Veto(unittest.TestCase):
    def test_veto_is_strictly_above_and_never_self(self):
        self.assertEqual(cm.veto("1920x1080"),
                         "2560x1440,3840x2160,5760x3240,7680x4320")
        self.assertEqual(cm.veto("7680x4320"), "")
        p5 = cm.veto("854x480").split(",")
        self.assertEqual(p5, ["1280x720", "1920x1080", "2560x1440",
                              "3840x2160", "5760x3240", "7680x4320"])
        for track in ("854x480", "1280x720", "1920x1080", "3840x2160", "7680x4320"):
            self.assertNotIn(track, cm.veto(track).split(","))


class RecipeContract(unittest.TestCase):
    def test_filters_are_never_claimed(self):
        profile = cm.profiles()["P3"]
        parsed = cm.parse_master(MASTER, BASE)
        obj = cm.assemble(CHANNEL, profile, parsed, headers={"User-Agent": "OTT"},
                          buffer={"buffer_s": 8}, internal_url="https://x/ape/ch/token.m3u8").as_obj()
        self.assertEqual(obj["schema"], "ape.channel.recipe/1")
        self.assertEqual(obj["delivery"]["filters"], "not_applied")
        self.assertEqual(obj["profile"]["stages"], 7)
        self.assertEqual(obj["profile"]["canvas"], ["8K", "6K", "4K", "1440p", "1080p"])
        self.assertEqual(obj["delivery"]["player_cap"], "3840x2160")
        self.assertEqual(obj["delivery"]["track"], "1920x1080")
        self.assertEqual(obj["headers"], {"User-Agent": "OTT"})
        self.assertEqual(obj["buffer"], {"buffer_s": 8})
        self.assertIn("bl_video_track", obj["delivery"])
        self.assertEqual(obj["status"], "ASSEMBLED")
        for gate in obj["gates"]:
            self.assertIn(gate["status"], ("PASS", "FAIL", "N/D"))

    def test_media_playlist_recipe(self):
        profile = cm.profiles()["P3"]
        parsed = cm.parse_master(MEDIA, BASE)
        recipe = cm.assemble(CHANNEL, profile, parsed)
        obj = recipe.as_obj()
        self.assertEqual(recipe.source, "source_single")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertIsNone(obj["delivery"]["variant"])
        self.assertIsNone(obj["delivery"]["delivery_height"])
        self.assertEqual([g["status"] for g in obj["gates"] if g["id"] == "variant"], ["N/D"])

    def test_dead_media_chain_delivers_provider_ts(self):
        profile = cm.profiles()["P3"]
        recipe = cm.assemble(CHANNEL, profile, cm.parse_master(MEDIA, BASE),
                             headers={"User-Agent": "OTT"},
                             media_status=403, ts_status=200)
        obj = recipe.as_obj()
        self.assertEqual(recipe.source, "provider_ts")
        self.assertEqual(obj["status"], "ASSEMBLED")
        self.assertIsNone(obj["delivery"]["variant"])
        self.assertIsNone(obj["delivery"]["delivery_height"])
        self.assertEqual(obj["delivery"]["bl_video_track"], "")
        gates = {g["id"]: g["status"] for g in obj["gates"]}
        self.assertEqual(gates["hls"], "FAIL")
        self.assertEqual(gates["ts"], "PASS")
        self.assertEqual(gates["height"], "N/D")
        text = cm.fragment(recipe, "https://provider.example/live/u/p/2002.ts")
        self.assertEqual(text.count("#EXTINF"), 1)
        self.assertNotIn("video-track", text)
        self.assertNotIn("bl-video-track", text)
        self.assertIn("https://provider.example/live/u/p/2002.ts", text)

    def test_ts_native_recipe(self):
        profile = cm.profiles()["P3"]
        recipe = cm.assemble(CHANNEL, profile, cm.parse_master(""),
                             ts_native=True, ts_status=200)
        self.assertEqual(recipe.source, "provider_ts")
        self.assertEqual(recipe.status, "ASSEMBLED")
        self.assertIsNone(recipe.delivery_height)

    def test_dead_media_and_dead_ts_fail_closed(self):
        recipe = cm.assemble(CHANNEL, cm.profiles()["P3"],
                             cm.parse_master(MEDIA, BASE),
                             media_status=403, ts_status=403)
        self.assertEqual(recipe.status, "ASSEMBLED_FAIL")
        self.assertEqual(recipe.source, "none")
        gates = {g["id"]: g["status"] for g in recipe.as_obj()["gates"]}
        self.assertEqual(gates["segment"], "FAIL")
        self.assertEqual(gates["ts"], "FAIL")


class Fragments(unittest.TestCase):
    def setUp(self):
        profile = cm.profiles()["P3"]
        parsed = cm.parse_master(MASTER, BASE)
        self.recipe = cm.assemble(CHANNEL, profile, parsed,
                                  headers={"User-Agent": "OTT", "Referer": "https://p/"})

    def test_playlist_fragment_is_single_channel(self):
        text = cm.fragment(self.recipe, "https://provider.example/live/u/p/1090736.m3u8")
        self.assertEqual(text.count("#EXTM3U"), 1)
        self.assertEqual(text.count("#EXTINF"), 1)
        self.assertIn('video-track="1920x1080"', text)
        self.assertIn('bl-video-track="2560x1440,3840x2160,5760x3240,7680x4320"', text)
        self.assertIn("#EXTHTTP:", text)
        urls = [line for line in text.splitlines() if line.startswith("http")]
        self.assertEqual(len(urls), 1)

    def test_attribute_fragment_has_no_header(self):
        text = cm.fragment(self.recipe, "https://provider.example/live/u/p/1090736.m3u8",
                           header=False)
        self.assertEqual(text.count("#EXTM3U"), 0)
        self.assertEqual(text.count("#EXTINF"), 1)


class Tokens(unittest.TestCase):
    KEY = b"k" * 32

    def test_roundtrip(self):
        token = cm.mint_token(self.KEY, CHANNEL, "P3", ttl=300, now=1000)
        payload = cm.verify_token(self.KEY, token, now=1100)
        self.assertEqual(payload, {"v": 1, "a": "principal", "s": 1090736,
                                   "p": "P3", "e": 1300})

    def test_expired(self):
        token = cm.mint_token(self.KEY, CHANNEL, "P3", ttl=10, now=1000)
        with self.assertRaises(cm.MasterError):
            cm.verify_token(self.KEY, token, now=1011)

    def test_tampered_and_wrong_key(self):
        token = cm.mint_token(self.KEY, CHANNEL, "P3", ttl=300, now=1000)
        with self.assertRaises(cm.MasterError):
            cm.verify_token(self.KEY, token[:-2] + "AA", now=1000)
        with self.assertRaises(cm.MasterError):
            cm.verify_token(b"z" * 32, token, now=1000)
        with self.assertRaises(cm.MasterError):
            cm.verify_token(self.KEY, "not-a-token", now=1000)

    def test_invalid_profile_and_small_key(self):
        with self.assertRaises(cm.MasterError):
            cm.mint_token(self.KEY, CHANNEL, "P9", now=1000)
        with self.assertRaises(cm.MasterError):
            cm.mint_token(b"short", CHANNEL, "P3", now=1000)

    def test_token_has_no_credentials(self):
        token = cm.mint_token(self.KEY, CHANNEL, "P3", ttl=300, now=1000)
        self.assertNotIn("://", token)
        self.assertNotIn("/live/", token)


class Slots(unittest.TestCase):
    """Best slot for the tuned channel: wrapper ladder, premium rung, measured height."""

    def channel(self, name, group=""):
        return cm.Channel("ch", "principal", 1, name, group)

    def test_class_ladder(self):
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 8K"))["profile"], "P0")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 4K"))["profile"], "P1")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL UHD"))["profile"], "P1")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 2160"))["profile"], "P1")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL FHD"))["profile"], "P3")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 1080"))["profile"], "P3")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL HD"))["profile"], "P4")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 720"))["profile"], "P4")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL SD"))["profile"], "P5")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 480"))["profile"], "P5")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 360"))["profile"], "P5")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 240"))["profile"], "P5")

    def test_group_is_searched_and_precedence_holds(self):
        self.assertEqual(cm.resolve_profile(self.channel("CANAL", "ZONA FHD"))["profile"], "P3")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL", "Deportes HD"))["profile"], "P4")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 4K HD"))["profile"], "P1")
        self.assertEqual(cm.resolve_profile(self.channel("CANAL FHD HD"))["profile"], "P3")

    def test_default_when_no_token(self):
        slot = cm.resolve_profile(self.channel("CANAL", "General"))
        self.assertEqual(slot["profile"], "P3")
        self.assertTrue(slot["default"])
        self.assertIsNone(slot["rule"])
        self.assertEqual(slot["class"], "sin_coincidencia")

    def test_premium_moves_one_rung(self):
        self.assertEqual(cm.resolve_profile(self.channel("DAZN 1"))["profile"], "P2")
        self.assertEqual(cm.resolve_profile(self.channel("DAZN 4K"))["profile"], "P0")
        self.assertEqual(cm.resolve_profile(self.channel("HBO MAX"))["profile"], "P2")
        self.assertEqual(cm.resolve_profile(self.channel("NBA TV"))["profile"], "P2")
        self.assertEqual(cm.resolve_profile(self.channel("F1 TV"))["profile"], "P2")
        self.assertEqual(cm.resolve_profile(self.channel("NETFLIX"))["profile"], "P2")
        via_group = cm.resolve_profile(self.channel("CANAL", "DAZN"))
        self.assertEqual(via_group["profile"], "P2")
        self.assertTrue(via_group["escalated"])
        self.assertEqual(via_group["premium"], "DAZN")
        self.assertFalse(cm.resolve_profile(self.channel("MOVISTAR DEPORTES"))["escalated"])

    def test_measured_height_wins_over_the_name(self):
        slot = cm.resolve_profile(self.channel("CANAL HD"), measured_height=2160)
        self.assertEqual(slot["profile"], "P1")
        self.assertEqual(slot["rule"], "measured:2160p")
        self.assertFalse(slot["default"])
        self.assertEqual(cm.resolve_profile(self.channel("CANAL 8K"), measured_height=480)["profile"], "P5")
        premium = cm.resolve_profile(self.channel("DAZN HD"), measured_height=1080)
        self.assertEqual(premium["profile"], "P2")
        self.assertTrue(premium["escalated"])

    def test_half_profiles_are_never_auto(self):
        for name in ("CANAL 8K", "4K", "FHD", "HD", "SD", "DAZN 4K", "CANAL"):
            self.assertNotIn(".", cm.resolve_profile(self.channel(name))["profile"])

    def test_slot_is_deterministic(self):
        first = cm.resolve_profile(self.channel("DAZN 4K"))
        second = cm.resolve_profile(self.channel("DAZN 4K"))
        self.assertEqual(first, second)


class CodecCascade(unittest.TestCase):
    """The integrated master's cascade is the reference for codec capacity."""

    def test_codec_level_maps_to_tier(self):
        tier = cm.codec_tier("hvc1.2.4.L153.B0")
        self.assertEqual(tier["level"], 5.1)
        self.assertEqual(tier["tier"], 5)
        self.assertIn("4096x2160 @ 60fps", tier["capacity"])
        self.assertEqual(cm.codec_tier("hev1.2.4.L186.B0")["tier"], 1)
        self.assertEqual(cm.codec_tier("hvc1.2.4.L120.B0")["tier"], 9)
        self.assertIsNone(cm.codec_tier("avc1.640028"))
        self.assertIsNone(cm.codec_tier(""))

    def test_all_profiles_fit_the_cascade(self):
        profiles = cm.profiles()
        expected = {"P0": 3, "P0.5": 2, "P1": 5, "P1.5": 5, "P2": 6, "P2.5": 5,
                    "P3": 7, "P3.5": 7, "P4": 11, "P4.5": 10, "P5": 12, "P5.5": 10}
        for pid, tier in expected.items():
            check = cm.capacity_check(profiles[pid])
            self.assertTrue(check["fits"], pid)
            self.assertEqual(check["tier"], tier, pid)

    def test_capacity_uses_the_smallest_sufficient_tier(self):
        # 854x480@60 has no 480p tier; the 1280x720@60 tier covers it.
        check = cm.capacity_check(cm.profiles()["P5.5"])
        self.assertTrue(check["fits"])
        self.assertEqual(check["tier"], 10)
        self.assertIn("1280x720 @ 60fps", check["capacity"])

    def test_variant_carries_its_tier(self):
        parsed = cm.parse_master(MASTER, BASE)
        obj = cm.assemble(CHANNEL, cm.profiles()["P1"], parsed).as_obj()
        self.assertEqual(obj["delivery"]["variant"]["codec_tier"]["tier"], 5)


class Masking(unittest.TestCase):
    def test_mask_provider_url(self):
        masked = cm.mask_url("https://provider.example/live/USER/PASS/1090736.m3u8")
        self.assertEqual(masked, "https://provider.example/live/***/***/1090736.m3u8")
        self.assertNotIn("USER", masked)
        self.assertNotIn("PASS", masked)


if __name__ == "__main__":
    unittest.main(verbosity=2)
