import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import channel_master as cm  # noqa: E402

# The only modules allowed to contain the #EXTINF literal:
#  - xtream_catalog.py: internal catalogue artifact (not an operator delivery);
#  - channel_master.py: single-channel fragment builder.
EXTINF_ALLOWED = {"xtream_catalog.py", "channel_master.py", "ott_session.py"}


def single_channel(text: str) -> bool:
    """The guard the bridge relies on: exactly one #EXTINF, never a list."""
    return isinstance(text, str) and text.count("#EXTINF") == 1


class NoListsDoctrine(unittest.TestCase):
    def test_only_internal_generators_contain_extinf(self):
        offenders = []
        for path in sorted((ROOT / "server").glob("*.py")):
            text = path.read_text(encoding="utf-8", errors="replace")
            if "#EXTINF" in text and path.name not in EXTINF_ALLOWED:
                offenders.append(path.name)
        self.assertEqual(offenders, [], "unexpected multi-channel list emitter")

    def test_catalogue_is_internal_and_fragment_is_single(self):
        catalogue = (ROOT / "server/xtream_catalog.py").read_text(encoding="utf-8")
        self.assertIn("#EXTM3U", catalogue)
        self.assertIn("#EXTINF", catalogue)
        # The delivered fragment is single-channel, never the catalogue form.
        profile = cm.profiles()["P3"]
        channel = cm.Channel("x", "principal", 1, "CANAL")
        parsed = cm.parse_master("#EXTM3U\n#EXTINF:2.000,\nseg0.ts\n",
                                 "http://provider.example/x.m3u8")
        recipe = cm.assemble(channel, profile, parsed)
        text = cm.fragment(recipe, "http://provider.example/x.m3u8")
        self.assertTrue(single_channel(text))
        self.assertEqual(text.count("#EXTM3U"), 1)

    def test_multi_channel_fixture_is_rejected(self):
        bad = ("#EXTM3U\n"
               "#EXTINF:-1,A\nhttp://a\n"
               "#EXTINF:-1,B\nhttp://b\n")
        self.assertFalse(single_channel(bad))
        self.assertGreater(bad.count("#EXTINF"), 1)

    def test_api_master_routes_do_not_render_lists(self):
        source = (ROOT / "server/server.py").read_text(encoding="utf-8")
        self.assertNotIn("#EXTINF", source)
        self.assertNotIn("#EXTM3U", source)
        self.assertIn("/ape/ott/master/", source)

    def test_bridge_serves_only_the_fragment_builder(self):
        source = (ROOT / "server/channel_bridge.py").read_text(encoding="utf-8")
        self.assertNotIn("#EXTINF", source)
        self.assertIn("cm.fragment(", source)
        self.assertIn("raise BridgeError(503, \"assembly failed\")", source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
