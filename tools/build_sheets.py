#!/usr/bin/env python3
"""Build the sticker sheets on packs.html, and render each one to a PNG.

The stickers come out of the .peel archives themselves, so the page and the
picture can never show something the pack does not contain. Run from anywhere:

    python3 site/tools/build_sheets.py

Needs Google Chrome for the PNG render; pass --no-png to skip it.
"""

import colorsys
import datetime
import html
import io
import json
import pathlib
import re
import subprocess
import sys
import zipfile
from urllib.parse import quote

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import build_catalogue as _catalogue  # noqa: E402  (a sibling tool, for the running order)

SITE = pathlib.Path(__file__).resolve().parent.parent
SPECS = pathlib.Path.home() / "Projects/android-peel/tools/packs/site"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

# "Open in Peel", which since Peel 2.0.0 means what it says: the link carries the file's own
# URL and Peel fetches it (PackDownloader — HTTPS, this host only, downloads only). Before
# 2.0.0 Peel had no network permission, so the same link could only open its file picker and
# hope the person found what the browser had just downloaded, which felt as bad as it sounds.
#
# Older installs ignore the query and still get the picker, so this is safe to publish ahead of
# 2.0.0 reaching Play. What is NOT safe yet is promoting this to the primary button and
# dropping the "download first" line — do that once 2.0.0 is live, or people on 1.7.1 get the
# picker with no instructions.
#
# The package is pinned to the release application id, so a debug build can never receive it,
# and browser_fallback_url sends anyone without Peel to the listing.
SITE_URL = "https://peel.refineco.app"
OTHER_SHELF = "Other packs"


def shelf_of(slug):
    """Where the app lists this pack, and whether it is sold, read from catalogue.json.

    The website no longer hands out the files: Peel downloads them itself from More fun, so a
    sheet says where to find its pack in the app instead. The catalogue is the file the app
    reads, so the page cannot send anyone to a shelf the app does not have.
    """
    # catalogue-2.json, the full list: catalogue.json is cut to what Peel 2.5.21 and older can
    # read, so a pack can be on sale and missing from it.
    file = SITE / "catalogue-2.json"
    data = json.loads(file.read_text()) if file.exists() else {}
    names = {c["id"]: c.get("en", c["id"]) for c in data.get("categories", [])}
    for item in data.get("items", []):
        if item["id"] == slug:
            key = item.get("category")
            return (names.get(key) if key else None) or OTHER_SHELF, bool(item.get("paid"))
    return OTHER_SHELF, False

PLAY_URL = "https://play.google.com/store/apps/details?id=my.refineco.peel"


def pack_file(slug):
    """Where a pack's archive actually is.

    A free pack sits at packs/<slug>.peel. A paid one sits in the directory build_catalogue.py
    keeps it in, so the file is not one guessed URL away from anybody on the web. Both are read
    the same way here: this page is built from the archives, whatever their path.
    """
    direct = SITE / "packs" / f"{slug}.peel"
    if direct.exists():
        return direct
    found = sorted((SITE / "packs").glob(f"*/{slug}.peel"))
    if not found:
        raise SystemExit(f"no archive for {slug} under packs/")
    return found[0]


def peel_import_link(path):
    """The intent link that hands Peel the file at `path` on this site."""
    url = quote(f"{SITE_URL}/{path}", safe="")
    return (
        f"intent://import?url={url}#Intent;scheme=peel;package=my.refineco.peel;"
        "S.browser_fallback_url=https%3A%2F%2Fplay.google.com%2Fstore%2Fapps%2Fdetails"
        "%3Fid%3Dmy.refineco.peel;end"
    )


# What a paid pack's page says in place of the "download first" line. Same promise as a paid
# scene (build_scenes.py): one purchase, once, and the file downloads either way.
UNLOCK_NOTE = ("This one needs Peel unlocked \u2014 a single purchase, once, that opens every paid "
               "pack and scene. Open Peel and tap More fun: the sheet downloads onto the phone "
               "that owns the unlock, and is not handed out from this page.")

PACKS = [
    # Christmas 2026 leads from 9 November: one free greeting pack, then four paid animated packs.
    # Every sticker moves -- the light, the snow and the steam inside the picture -- which is the
    # thing no still Christmas sticker set on Pinterest has.
    {
        "slug": "merry-bright",
        "title": "Merry & Bright",
        "spec": None,
        "c1": "#7a1222", "c2": "#f2c14e",
        "sub": "16 animated stickers \u00b7 greetings whose bulbs twinkle and letters shine: Merry Christmas, Sending hugs, Cheers to 2027!",
        "new_until": "2026-12-26",
        "section": "Christmas",
    },
    # The Christmas run of 30 November 2026: 15 paid animated packs of 12 (verifier #105, cards
    # #199, checked #201). Every caption quoted is on its sticker; every motion named is in it.
    {
        "slug": "merry-everything",
        "title": "Merry Everything",
        "spec": None,
        # c1 the cub's red scarf, c2 the cub's cream fur
        "c1": "#981125", "c2": "#f1d7c0",
        # steam: stickers 4, 5. twinkle: 12. Captions: 2, 5, 12.
        "sub": "12 animated stickers · a polar bear cub in a Santa hat sending greetings, the cocoa steaming and the tree lights twinkling: Happy holidays, Warm wishes, Have a cosy Christmas",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "countdown",
        "title": "Countdown",
        "spec": None,
        # c1 the penguin's dark body, c2 its cream scarf
        "c1": "#3f3d4c", "c2": "#d9b68e",
        # twinkle: 5. snow: 7, 8, 10. Captions: 1, 10, 12.
        "sub": "12 animated stickers · a penguin counting down the last twelve sleeps, the fairy lights twinkling and the snow falling: 12 sleeps to go, 3 sleeps to go, 1 sleep to go!",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "tropical-christmas",
        "title": "Tropical Christmas",
        "spec": None,
        # c1 the deep red of the hat and scarf, c2 the pool water (sticker 10)
        "c1": "#711721", "c2": "#85b1c9",
        # spin: 4 (the fan). bubbles: 10, 11. Captions: 1, 2, 12.
        "sub": "12 animated stickers · a snowman stuck in a hot Christmas, the fan spinning, the pool and the iced drink bubbling: It's 33 degrees, Melting, Merry and sweaty",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "black-cat-christmas",
        "title": "Black Cat Christmas",
        "spec": None,
        # c1 the cat's blue-black fur, c2 its amber eyes
        "c1": "#393642", "c2": "#f0c070",
        # flicker: 6 (the fireplace). snow: 2, 7. Captions: 2, 8, 6.
        # Captions with a comma in them (Merry, I guess / Fine, one photo) are left out on purpose:
        # in a comma list they read as two captions.
        "sub": "12 animated stickers · a round black cat who puts up with Christmas, the fire flickering and the snow falling: Unimpressed, Judging you, Warm spot found",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "christmas-pup",
        "title": "Christmas Pup",
        "spec": None,
        # c1 the dark red of the sweater, c2 the pup's cream fur
        "c1": "#6d1719", "c2": "#f6dbb9",
        # hearts: 5, 9, 10. snow: 3, 12. Captions: 1, 7, 10.
        "sub": "12 animated stickers · a cream puppy in a red sweater, hearts floating up and snow falling on the walk: Is that for me?, Sock thief, Belly rubs?",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "santa-off-duty",
        "title": "Santa Off Duty",
        "spec": None,
        # c1 the burgundy of the suit, c2 the cream fur trim
        "c1": "#631826", "c2": "#e8d2c0",
        # zzz: 4, 5, 8. steam: 11. Captions: 2, 5, 12.
        "sub": "12 animated stickers · Santa when nobody needs him, the Zzz rising as he naps and the cocoa steaming: Running late, Out of office, Done for the year",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "sweater-weather",
        "title": "Sweater Weather",
        "spec": None,
        # c1 the red of the chunky sweater, c2 the alpaca's fleece
        "c1": "#90202e", "c2": "#e5b997",
        # flicker: 7 (the campfire). glow: 11 (the lamp). steam: 4. Captions: 1, 3, 10.
        "sub": "12 animated stickers · an alpaca bundled up against the cold, the fire flickering and the cocoa steaming: Cosy mode, Blanket burrito, Hood up",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "snowman-friends",
        "title": "Snowman Friends",
        "spec": None,
        # c1 the knitted hat's dark red, c2 the snowman's warm cream body
        "c1": "#6c101c", "c2": "#ebca91",
        # snow: 1, 3, 6, 7, 10. steam: 2. Captions: 1, 3, 9.
        "sub": "12 animated stickers · a snowman in a red knitted hat, the snow falling and the cocoa steaming: Snowed in, Brr, Melting for you",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "cocoa-and-cookies",
        "title": "Cocoa & Cookies",
        "spec": None,
        # c1 the raccoon's dark cocoa-brown markings, c2 a baked cookie
        "c1": "#67250f", "c2": "#e3b283",
        # steam: 2, 3, 4, 12. bubbles: 5 (the dunked cookie). Captions: 1, 5, 6.
        "sub": "12 animated stickers · a raccoon baker in a red apron, the cocoa steaming and the dunked cookie bubbling: Cookie time, Dunk it, One more cookie",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "dear-santa",
        "title": "Dear Santa",
        "spec": None,
        # c1 the dark red of the hat and stripes, c2 the elf's peach skin and letter paper
        "c1": "#7b121f", "c2": "#edc9bd",
        # hearts: 3, 12. confetti: 11. Captions: 1, 2, 5.
        "sub": "12 animated stickers · a little elf writing to Santa and posting the letter, with confetti when the wish comes true: Dear Santa, I was good (mostly), Very long list",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "secret-santa",
        "title": "Secret Santa",
        "spec": None,
        # c1 the darkest brown-red of the jumper, c2 the fox's orange fur
        "c1": "#481b1d", "c2": "#d7874e",
        # sheen: 7, 9, 12 (the gift boxes). confetti: 10, 11. Captions: 2, 4, 8.
        "sub": "12 animated stickers · a fox in a Santa hat at the gift swap, the boxes catching the light and confetti flying as the paper comes off: Is it socks?, Receipt please, Budget is how much?",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "wrapping-fail",
        "title": "Wrapping Fail",
        "spec": None,
        # c1 the dark red of the bunny's jacket, c2 the gold wrapping paper
        "c1": "#541d1e", "c2": "#d4a658",
        # sheen: 2, 4 (the tape), 6. glitter: 7 (the ribbon). Captions: 2, 7, 8.
        "sub": "12 animated stickers · a white bunny losing to the wrapping, the tape shining and the ribbon glittering: Tape everywhere, Ribbon chaos, Perfect (almost)",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "christmas-eve-mouse",
        # The pack's own name. The free scene christmas-eve is also "Christmas Eve": see thread
        # #199. The sub starts with the mouse so the two cards differ in their first words.
        "title": "Christmas Eve",
        "spec": None,
        # c1 the dark red of the pyjamas, c2 the candle and lamp light
        "c1": "#61141a", "c2": "#e7ba5f",
        # glow: 6 (the lamp). flicker: 10 (the candle). zzz: 9. Captions: 2, 4, 12.
        "sub": "12 animated stickers · a mouse in pyjamas who can't sleep before Christmas, the Zzz rising and the candle flickering: Can't sleep, Listening for bells, He came!",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "thank-you-bear",
        "title": "Thank You!",
        "spec": None,
        # c1 the red sweater, c2 the bear's light muzzle
        "c1": "#b61f33", "c2": "#f4d8a5",
        # hearts: 1, 5, 6. snow: 12. Captions: 1, 9, 8.
        "sub": "12 animated stickers · a bear cub in a red sweater saying thank you for a present, hearts floating up and snow falling: Love it!, You remembered!, I'll treasure it",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "after-christmas",
        "title": "After Christmas",
        "spec": None,
        # c1 the dark red of the striped pyjamas, c2 the koala's grey fur
        "c1": "#542b29", "c2": "#b2b0b5",
        # zzz: 3, 5. snow: 11. Captions: 2, 4, 3.
        "sub": "12 animated stickers · a koala in striped pyjamas in the slow days after Christmas, the Zzz rising and the snow falling: Leftovers again, What day is it?, Still in pyjamas",
        # Later than the rest: these stickers are for 26 Dec to New Year. 2 Jan is the last day
        # before a rebuild sends Christmas to the end of Festivals (#176).
        "new_until": "2027-01-02",
        "section": None,
    },
    {
        "slug": "caught",
        "title": "Caught",
        "spec": None,
        "c1": "#6b1d1a", "c2": "#f7e08a",
        "sub": "12 animated stickers \u00b7 a cat caught mid-crime in a Christmas house, the lights still pulsing and the bauble still falling: Help., Gravity., Someone did that.",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "half-of-this",
        "title": "Half of This",
        "spec": None,
        "c1": "#7a1f1a", "c2": "#e9c08a",
        "sub": "12 animated stickers \u00b7 two cats, and every sticker is half of something somebody else has to finish: Ready? / Not ready., Pull. / I won., Night. / Wake up.",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "ho-ho-oops",
        "title": "Ho Ho Oops",
        "spec": None,
        "c1": "#8a1c24", "c2": "#d9944a",
        "sub": "18 animated stickers \u00b7 Santa and his gingerbread buddy Ginger, from a stuck chimney to the New Year countdown: Little help?, Food coma, Hello 2027!",
        "new_until": "2027-01-10",
        "section": None,
    },
    {
        "slug": "cosy-windows",
        "title": "Cosy Windows",
        "spec": None,
        "c1": "#5a1420", "c2": "#ffcf6e",
        "sub": "16 animated stickers \u00b7 a lit window and a little animal inside: the fire flickers, the cocoa steams, the snow falls",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "knitted-friends",
        "title": "Knitted Friends",
        "spec": None,
        "c1": "#8e2433", "c2": "#e9d8b8",
        "sub": "16 animated stickers \u00b7 crochet animals in Christmas jumpers, squishy and bouncing: All lit up, Cocoa time, Brrr",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "velvet-tartan",
        "title": "Velvet & Tartan",
        "spec": None,
        "c1": "#3b0f1a", "c2": "#c9a14a",
        "sub": "16 animated stickers \u00b7 a classic Christmas in tartan, velvet and brass: the bells swing, the candle flickers",
        "new_until": "2026-12-26",
        "section": None,
    },
    {
        "slug": "sweet-season",
        "title": "Sweet Season",
        "spec": None,
        "c1": "#b3263e", "c2": "#ffd6de",
        "sub": "16 animated stickers \u00b7 gingerbread, peppermint and cocoa: the windows glow, the lollipop spins, the train puffs",
        "new_until": "2026-12-26",
        "section": None,
    },
    # The Deepavali shelf. It led from 1 November; since 9 November it sits at the back of the page.
    {
        "slug": "divine-blessings",
        "title": "Divine Blessings",
        "spec": None,
        "c1": "#4a1d6e", "c2": "#ffb347",
        "sub": "12 animated stickers \u00b7 twelve deities, each in a glow of its own colour, with a blessing to send",
        "section": "Deepavali",
    },
    {
        "slug": "lakshmi",
        "title": "Lakshmi",
        "spec": None,
        "c1": "#7a1f3d", "c2": "#ffc857",
        "sub": "19 animated stickers \u00b7 Lakshmi on her lotus, with coins, elephants and lamps, for good wishes",
        "section": None,
    },
    {
        "slug": "happy-deepavali",
        "title": "Happy Deepavali",
        "spec": None,
        "c1": "#8a3b12", "c2": "#ffd166",
        "sub": "16 stickers \u00b7 greetings in English and Tamil: Happy Deepavali, Sending love, Welcome home",
        "section": None,
    },
    {
        "slug": "little-diya",
        "title": "Little Diya",
        "spec": None,
        "c1": "#5a2a0c", "c2": "#ff9f1c",
        "sub": "12 animated stickers \u00b7 a clay lamp whose flame is its mood: Happy Deepavali, Ring the bell, So shy",
        "section": None,
    },
    {
        "slug": "mayil",
        "title": "Mayil",
        "spec": None,
        "c1": "#0b4f6c", "c2": "#2ec4b6",
        "sub": "12 animated stickers \u00b7 a peacock whose tail opens and feather eyes light up: Welcome, Dance with me, Hooray!",
        "section": None,
    },
    {
        "slug": "kolam-lights",
        "title": "Kolam Lights",
        "spec": None,
        "c1": "#1b1f4a", "c2": "#f7b32b",
        "sub": "8 animated stickers \u00b7 kolam drawn in light, dot by dot: Light it up, Deepavali glow, Sparkle ring",
        "section": None,
    },
    {
        "slug": "halloween",
        "title": "Peel Halloween",
        "spec": "halloween-captions.json",
        "c1": "#7b5ea7", "c2": "#ff6b35",
        "sub": "20 stickers · a ghost, a black cat, a bat, a pumpkin and a one-eyed monster",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "halloween-night",
        "title": "Halloween Night",
        "spec": "halloween-night.json",
        "c1": "#3f3d7a", "c2": "#c084fc",
        "sub": "20 stickers \u00b7 a mummy, a skeleton, a spider, a werewolf pup and a potion cauldron",
        "after": 'Download first \u2014 <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "midnight-replies",
        "title": "Midnight Replies",
        "spec": "midnight-replies.json",
        "c1": "#2b1b4a", "c2": "#ff8a3d",
        "sub": "18 stickers · a black witch cat for the moments only a chat has: Seen, Typing, Still waiting",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "ghost-says",
        "title": "Ghost Says",
        "spec": "ghost-says.json",
        "c1": "#8b7bd8", "c2": "#f4a6c8",
        "sub": "12 animated stickers · one small ghost, from Boo! to Haunting you",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "moth-lights",
        "title": "Moth Lights",
        "spec": "moth-lights.json",
        "c1": "#1f3b3a", "c2": "#7dffb0",
        "sub": "12 animated stickers · a moth whose wings glow, for the late-night messages: Thinking of you, Can't sleep, Goodnight",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "dead-honest",
        "title": "Dead Honest",
        "spec": "dead-honest.json",
        "c1": "#3a2a2a", "c2": "#ff4d5e",
        "sub": "12 animated stickers · a deadpan skeleton for the dry replies: Dead tired, Bored to death, I'm fine",
        "after": UNLOCK_NOTE,
        "section": None,
    },
    {
        "slug": "sir-crow",
        "title": "Sir Crow",
        "spec": "sir-crow.json",
        "c1": "#2a2f45", "c2": "#a9c4ff",
        "sub": "12 animated stickers · a top-hatted crow for the polite replies: Good evening, Much obliged, How dare you",
        "after": UNLOCK_NOTE,
        "section": None,
    },
    {
        "slug": "low-light",
        "title": "Low Light",
        "c1": "#3a2410", "c2": "#ffb13d",
        "sub": "12 animated stickers · a jack-o'-lantern lit from inside, whose candle is its mood: Fully charged, Running on empty, Lights out",
        "story": "There is a candle inside him and some days it is barely there. He is not sad about it. He slumps, he flickers, he goes out altogether and sits in the dark with a wisp of smoke — and then something small works, and he is blazing again.",
        "new_until": "2026-12-01",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": None,
    },
    {
        "slug": "just-lurking",
        "title": "Just Lurking",
        "c1": "#15151c", "c2": "#c6f24a",
        "sub": "12 animated stickers · a black cat who is never more than two glowing eyes in the dark: I'm watching, I saw that, No comment",
        "story": "She has read every message. She has replied to none of them. All you ever see is two eyes in the dark, and they are definitely still open.",
        "new_until": "2026-12-01",
        "after": UNLOCK_NOTE,
        "section": "Halloween",
    },
    {
        "slug": "reactions",
        "title": "Reactions",
        "spec": "humans-captions.json",
        "c1": "#ff4d8d", "c2": "#38bdf8",
        "sub": "10 animated stickers · the faces people actually pull, moving",
        "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
        "section": "From the makers",
    },
    {
        "slug": "say-it",
        "title": "Say it",
        "spec": "say-it.json",
        "c1": "#2ec4b6", "c2": "#ffc93c",
        "sub": "30 stickers · the words people actually send, from LOL to Good night",
        "after": "Also built into Peel. This file is for sharing it with someone who has not installed the app yet.",
        "section": None,
    },
    {
        "slug": "gleany-naughty",
        "title": "Gleany the Naughty Coin",
        "spec": None,
        "c1": "#2f8f6f", "c2": "#f2c14e",
        "sub": "12 animated stickers \u00b7 Gleany, the coin from Glean, up to no good with your money: Wasn't me, Broke again, Where did it go?",
        "new_until": "2027-01-15",
        "after": UNLOCK_NOTE,
        "section": None,
    },
]

# the sheet looks printed, not laid out: every sticker sits at its own slight angle
TILTS = (-2.6, 1.8, -1.1, 2.4, -3.0, 0.9, -1.9, 2.8, -0.6, 1.4, -2.2, 3.0)


def captions_of(pack):
    """The captions for one pack, from its spec file or, failing that, from its own manifest.

    Peel's own packs are written as a spec in the Android repo and the archive is built from
    it, so the spec is the source. A pack somebody sent in has no spec and never will — but
    its manifest carries the same three things, because `accessibilityText` and `emojis` are
    what the app writes into every pack it exports. So the sheet is built from the archive,
    which also means the page cannot show a caption the pack does not contain.
    """
    if pack.get("spec"):
        return captions(SPECS / pack["spec"])
    with zipfile.ZipFile(pack_file(pack["slug"])) as z:
        return captions_from(json.loads(z.read("manifest.json")))


def captions(spec_path):
    return captions_from(json.load(open(spec_path)))


def captions_from(data):
    items = data["stickers"] if isinstance(data, dict) else data
    out = []
    for s in items:
        cap = s.get("caption")
        if not cap:
            text = s.get("accessibilityText", "")
            # "text that reads "Boo!"" for most packs; "with text "Ganesha's grace"" and
            # "the Tamil call Vetrivel" for the Deepavali ones. A sticker whose words are Tamil
            # script and described only as "the Tamil word for blessing" gets no caption: the
            # picture carries the word, and a made-up English label under it would be wrong.
            m = (re.search(r'reads "([^"]+)"', text)
                 or re.search(r'with text "([^"]+)"', text)
                 or re.search(r'Tamil (?:call|mantra) ([^.]+)\.$', text))
            cap = m.group(1) if m else ""
        out.append((cap, s.get("accessibilityText", ""), "".join(s.get("emojis", []))))
    return out


def shades(slug, files):
    """Two colours for the sheet's banner, taken from the pack's own stickers.

    A pack somebody sent in brings no palette with it, and picking one by hand does not scale.
    The hue comes from the stickers themselves so the sheet looks like what is in it; the
    lightness does not, because the banner carries white text over the gradient and a colour
    sampled straight out of a drawing is as likely to be pale yellow as it is navy. Fixing the
    two lightnesses is what keeps every sent-in sheet readable without anybody checking.
    """
    from PIL import Image

    hues, weights = [], []
    for name in files[:6]:
        im = Image.open(SITE / "packs" / "img" / slug / "stickers" / name).convert("RGBA")
        im.thumbnail((48, 48))
        for r, g, b, a in im.getdata():
            if a < 128:
                continue
            h, l, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
            # Grey pixels have a meaningless hue, and an outline is mostly grey.
            if sat < 0.25 or l < 0.12 or l > 0.93:
                continue
            hues.append(h)
            weights.append(sat)

    if not hues:
        return "#2b2440", "#8b7bd8"          # Peel's own purple, for a pack with no colour in it

    # Hue is an angle, so the mean has to go round the circle rather than along a line —
    # averaging 0.02 and 0.98 the ordinary way gives cyan out of two reds.
    import math
    x = sum(w * math.cos(2 * math.pi * h) for h, w in zip(hues, weights))
    y = sum(w * math.sin(2 * math.pi * h) for h, w in zip(hues, weights))
    hue = (math.atan2(y, x) / (2 * math.pi)) % 1.0

    def hex_at(lightness, saturation):
        r, g, b = colorsys.hls_to_rgb(hue, lightness, saturation)
        return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))

    return hex_at(0.22, 0.42), hex_at(0.58, 0.72)


def unlisted():
    """Every pack in site/packs/ that PACKS above does not name, described well enough to render.

    PACKS is hand-written and build_deck.py walks the same list, so a pack missing from it is
    missing from both the rail and the sheets. Deriving an entry from the archive closes that
    by construction: no pack can reach the app and not the site.
    """
    known = {p["slug"] for p in PACKS}
    out = []
    for path in sorted(
        list((SITE / "packs").glob("*.peel")) + list((SITE / "packs").glob("*/*.peel")),
        key=lambda f: f.name,
    ):
        if path.stem in known:
            continue
        with zipfile.ZipFile(path) as z:
            manifest = json.loads(z.read("manifest.json"))
            files = sorted(
                pathlib.Path(n).name for n in z.namelist() if n.startswith("stickers/")
            )
        kind = "animated stickers" if manifest.get("animated") else "stickers"
        title = manifest.get("name") or path.stem
        # The credit, when it says something the title has not. A pack of ours carries its own
        # name here, and "Oyen Kampung · by Oyen Kampung" helps nobody.
        credit = (manifest.get("publisher") or "").strip()
        byline = f" · by {html.escape(credit)}" if credit and credit != title else ""
        out.append({
            "slug": path.stem,
            "title": title,
            "spec": None,
            "sub": f"{len(files)} {kind}{byline}",
            "after": 'Download first — <strong>Open in Peel</strong> then picks it up from your Downloads folder.',
            "section": None,
            "files": files,
        })
    return out


# Animated stickers go on the page smaller than they ship: the pack's 512 px files run 300-400 KB
# each, and a twelve-sticker sheet of them is the heaviest thing on the site. 256 px is what the
# sheet draws them at (twice that on a dense screen), and every second frame is dropped with its
# time added to the one before, so the motion keeps its pace at about a quarter of the weight.
SLIM_SIDE = 256
SLIM_QUALITY = 70
CARD_SIDE = 128
CARD_QUALITY = 60


def slim_animated(raw, side=SLIM_SIDE, quality=SLIM_QUALITY, step=2):
    """An animated WebP at `side` px, or None when the file is a single frame."""
    from PIL import Image, ImageSequence

    im = Image.open(io.BytesIO(raw))
    if getattr(im, "n_frames", 1) < 2:
        return None
    frames, times = [], []
    for k, frame in enumerate(ImageSequence.Iterator(im)):
        ms = frame.info.get("duration", 40)
        if k % step:
            times[-1] += ms
            continue
        f = frame.convert("RGBA")
        f.thumbnail((side, side), Image.LANCZOS)
        frames.append(f.copy())
        times.append(ms)
    out = io.BytesIO()
    frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:], duration=times,
                   loop=0, quality=quality, method=4)
    return out.getvalue()


def still_of(raw, side=SLIM_SIDE):
    from PIL import Image

    im = Image.open(io.BytesIO(raw))
    im.seek(0)
    f = im.convert("RGBA")
    f.thumbnail((side, side), Image.LANCZOS)
    out = io.BytesIO()
    f.save(out, "WEBP", quality=72, method=4)
    return out.getvalue()


def extract(slug):
    """Unpack the .peel into the site so the page serves the real stickers.

    An animated pack's stickers are written slimmed, with a still of each beside them in
    `stills/` for visitors who ask their device for less motion, and one small animated
    `card.webp` for the rail. Still packs are written exactly as they ship.
    """
    dest = SITE / "packs" / "img" / slug / "stickers"
    dest.mkdir(parents=True, exist_ok=True)
    stills = dest.parent / "stills"
    with zipfile.ZipFile(pack_file(slug)) as z:
        names = sorted(n for n in z.namelist() if n.startswith("stickers/"))
        animated = bool(json.loads(z.read("manifest.json")).get("animated"))
        for i, n in enumerate(names):
            raw = z.read(n)
            base = pathlib.Path(n).name
            slim = slim_animated(raw) if animated else None
            if slim is None:
                (dest / base).write_bytes(raw)
                continue
            (dest / base).write_bytes(slim)
            stills.mkdir(exist_ok=True)
            (stills / base).write_bytes(still_of(raw))
            if i == 0:
                card = slim_animated(raw, CARD_SIDE, CARD_QUALITY, step=3)
                if card:
                    (dest.parent / "card.webp").write_bytes(card)
    return [pathlib.Path(n).name for n in names]


def is_animated_pack(slug):
    return (SITE / "packs" / "img" / slug / "stills").is_dir()


def sticker(slug, base, cap, alt, emo, i, lazy=True):
    src = f"packs/img/{slug}/stickers/{base}"
    load = ' loading="lazy"' if lazy else ""

    def face(cls, hidden=""):
        img = f'<img class="{cls}" src="{src}" alt=""{hidden}{load} decoding="async">'
        if not is_animated_pack(slug):
            return img
        # A visitor who asks for less motion gets the first frame: a WebP cannot be paused, so
        # the still is a different file chosen by the same media query the rest of the page uses.
        return (f'<picture><source media="(prefers-reduced-motion: reduce)" '
                f'srcset="packs/img/{slug}/stills/{base}">{img}</picture>')

    return (
        f'      <div class="peel reveal" style="--tilt:{TILTS[i % len(TILTS)]}deg" tabindex="0" '
        f'role="img" aria-label="{html.escape(alt)}">\n'
        f'        {face("ghost", " aria-hidden=" + chr(34) + "true" + chr(34))}\n'
        f'        {face("face")}\n'
        f'        <span class="curl"></span>\n'
        f'        <span class="label">{html.escape(cap)} {emo}</span>\n'
        f'      </div>'
    )


# A pack published recently gets its own billing above the wheel, with a few words about who
# the character is rather than what the pack contains. `new_until` is a date and not a flag,
# so the block empties itself: a "new" that has to be cleared by hand is how a page ends up
# announcing something that shipped a month ago.
NEW_START = "<!-- new:start -->"
NEW_END = "<!-- new:end -->"


def just_landed(packs, today):
    """The billing block for packs still inside their `new_until` date, newest first."""
    cards = []
    for pack in sorted((p for p in packs if p.get("story") and p.get("new_until", "") >= today),
                       key=lambda p: p["new_until"], reverse=True):
        slug = pack["slug"]
        shots = sorted((SITE / "packs" / "img" / slug / "stickers").glob("*.webp"))[:4]
        tiles = "".join(
            f'<img src="packs/img/{slug}/stickers/{f.name}" alt="" width="120" height="120" loading="lazy">'
            for f in shots)
        kind = pack["sub"].split("\u00b7")[0].strip()
        cards.append(
            f'<section class="sheet" style="--c1:{pack["c1"]};--c2:{pack["c2"]}">\n'
            f'  <div class="sheet-head">\n'
            f'    <h3 class="sheet-title">{html.escape(pack["title"])}</h3>\n'
            f'    <p class="sheet-sub">{kind}</p>\n'
            f'  </div>\n'
            f'  <div class="sheet-body">\n'
            f'    <p class="scene-blurb" style="margin-bottom:.9rem">{html.escape(pack["story"])}</p>\n'
            f'    <div class="sheet-grid">{tiles}</div>\n'
            f'  </div>\n'
            f'  <div class="sheet-foot">\n'
            f'    <a class="btn" href="#{slug}">See all twelve</a>\n'
            f'  </div>\n'
            f'</section>')
    if not cards:
        return ""
    return ('<section class="rail-section" id="just-landed" aria-labelledby="just-landed-h">\n'
            '<h2 id="just-landed-h">Just landed</h2>\n' + "\n".join(cards) + '\n</section>')


def sheet_html(pack, files, caps, size_kb):
    slug = pack["slug"]
    cells = "\n".join(
        sticker(slug, f, c, a, e, i) for i, (f, (c, a, e)) in enumerate(zip(files, caps))
    )
    head = ""
    if pack["section"] and slug != FIRST_SHELF:
        # Halloween, Deepavali, From the makers: a heading and a wheel of that group's packs,
        # directly above the sheets the wheel turns through. Written as an empty region and
        # filled by build_deck.py, the only file that knows how to draw a rail. Every pack sheet
        # has to belong to exactly one wheel: a sheet no wheel owns is never collapsed, and the
        # page grows back the 30,000 px the rail exists to remove.
        head = (
            f'<section class="rail-section" id="shelf-{slug}" aria-labelledby="{slug}-h">\n'
            f'<h2 id="{slug}-h">{pack["section"]}</h2>\n'
            f'<!-- rail-{slug}:start -->\n<!-- rail-{slug}:end -->\n'
            '</section>\n'
        )
    shelf, paid = shelf_of(slug)
    return f"""{head}<section class="sheet" id="{slug}" style="--c1:{pack['c1']};--c2:{pack['c2']}">
  <div class="sheet-head">
    <h3 class="sheet-title">{html.escape(pack['title'])}</h3>
    <p class="sheet-sub">{pack['sub']}</p>
  </div>
  <div class="sheet-body">
    <div class="sheet-grid">
{cells}
    </div>
  </div>
{in_peel_foot("pack", shelf, paid)}
</section>"""


def in_peel_foot(kind, shelf, paid):
    """The footer of a sheet or scene: where to find it in the app, and what it costs.

    No download button. Peel fetches these files itself from More fun, so a button here only
    sent people through a file picker to do by hand what the app does in one tap. The files
    still sit at their addresses for the app to fetch.
    """
    mark = ('<span class="mark paid">Needs the unlock</span>' if paid
            else '<span class="mark free">Free</span>')
    where = "More fun"
    # The unlock is explained once, at the top of packs.html and scenes.html, rather than under
    # every paid card: the "Needs the unlock" mark already says which ones it covers.
    return (
        '  <div class="sheet-foot in-peel">\n'
        f'    <p class="path"><span class="where">In Peel</span> {where} &rarr; {html.escape(shelf)} {mark}</p>\n'
        '  </div>'
    )


def standalone(pack, files, caps):
    """A self-contained page for the PNG render: no peel, no lazy loading, fixed width."""
    slug = pack["slug"]
    cells = "\n".join(
        f'      <div class="cell"><img src="stickers/{f}" alt=""></div>'
        for f in files
    )
    return f"""<!doctype html>
<html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@600;700&family=Nunito:wght@600&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing: border-box; margin: 0; }}
  /* magenta is a sentinel: Chrome only screenshots the window, so we shoot tall and crop it off */
  body {{ width: 1000px; background: #f0f; font-family: Nunito, sans-serif; }}
  .sheet {{ background: #fffdf8; }}
  .head {{ padding: 42px 48px 36px; color: #fff;
           background: linear-gradient(120deg, {pack['c1']}, {pack['c2']}); position: relative; }}
  .head h1 {{ font-family: Fredoka, sans-serif; font-size: 58px; line-height: 1.04; }}
  .head p {{ font-size: 22px; opacity: .93; margin-top: 10px; }}
  .head::after {{ content: ""; position: absolute; left: 0; right: 0; bottom: -16px; height: 32px;
                  background: radial-gradient(circle at 16px 16px, #fffdf8 13px, transparent 13.5px);
                  background-size: 40px 32px; }}
  .body {{ padding: 54px 40px 46px; display: grid;
           grid-template-columns: repeat({5 if len(files) > 12 else 4}, 1fr); gap: 10px; }}
  .cell {{ aspect-ratio: 1; border: 2px dashed rgba(90,70,120,.3); border-radius: 18px;
           padding: 8px; display: grid; place-items: center; }}
  .cell img {{ width: 100%; height: 100%; object-fit: contain; }}
  .foot {{ padding: 0 48px 42px; display: flex; justify-content: space-between;
           align-items: baseline; font-size: 22px; color: #6f6480; }}
  .foot b {{ font-family: Fredoka, sans-serif; color: #221a2e; font-size: 26px; }}
</style></head>
<body><div class="sheet">
  <div class="head"><h1>{html.escape(pack['title'])}</h1><p>{pack['sub']}</p></div>
  <div class="body">
{cells}
  </div>
  <div class="foot"><span><b>Peel</b> · free sticker sheets</span><span>refine-co.github.io/peel</span></div>
</div></body></html>"""


def render_png(src_html, out_png, width=1000, tall=3400):
    """Headless Chrome screenshots the window, not the document, so shoot tall
    on a magenta page and cut the leftover off."""
    out_png.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--hide-scrollbars",
         f"--screenshot={out_png}", f"--window-size={width},{tall}",
         "--force-device-scale-factor=1", "--virtual-time-budget=8000",
         src_html.as_uri()],
        check=True, capture_output=True,
    )

    from PIL import Image, ImageChops
    img = Image.open(out_png).convert("RGB")
    sentinel = Image.new("RGB", img.size, (255, 0, 255))
    box = ImageChops.difference(img, sentinel).getbbox()
    if box is None:
        raise SystemExit(f"{out_png.name}: nothing rendered")
    img.crop(box).save(out_png, optimize=True)


def main():
    want_png = "--no-png" not in sys.argv
    sections, strip = [], []

    for pack in PACKS:
        files = extract(pack["slug"])
        caps = captions_of(pack)
        assert len(files) == len(caps), f"{pack['slug']}: {len(files)} files, {len(caps)} captions"

        size = pack_file(pack["slug"]).stat().st_size
        size_kb = f"{size / 1024 / 1024:.1f} MB" if size > 1024 * 1024 else f"{size // 1024} KB"
        sections.append(sheet_html(pack, files, caps, size_kb))

        # a few from each pack for the marquee
        for f in files[::4][:5]:
            where = "stills" if is_animated_pack(pack["slug"]) else "stickers"
            strip.append(f'<img src="packs/img/{pack["slug"]}/{where}/{f}" alt="" loading="lazy">')

        if want_png:
            page = SITE / "packs" / "img" / pack["slug"] / "_sheet.html"
            page.write_text(standalone(pack, files, caps))
            out = SITE / "packs" / "img" / pack["slug"] / "sheet.png"
            render_png(page, out)
            page.unlink()
            print(f"{pack['slug']}: {len(files)} stickers, sheet.png {out.stat().st_size // 1024} KB")
        else:
            print(f"{pack['slug']}: {len(files)} stickers")

    page = SITE / "packs.html"
    src = page.read_text()
    body = "\n\n".join(sections)
    today = datetime.date.today().isoformat()
    src = re.sub(
        re.escape(NEW_START) + r".*?" + re.escape(NEW_END),
        NEW_START + "\n" + just_landed(PACKS, today) + "\n" + NEW_END,
        src, flags=re.S,
    )
    src = re.sub(
        r"<!-- sheets:start -->.*?<!-- sheets:end -->",
        "<!-- sheets:start -->\n" + body + "\n<!-- sheets:end -->",
        src, flags=re.S,
    )
    # the marquee needs the list twice so the loop has no seam
    src = re.sub(
        r'(<div class="track" id="marquee">).*?(</div>)',
        r"\1" + "".join(strip) * 2 + r"\2",
        src, flags=re.S,
    )
    page.write_text(src)
    total = src.count('class="peel')
    print("packs.html: %d peelable stickers" % total)

    # The hero counts are prose — "Ten full sticker sheets", "two of them behind the unlock" —
    # so they are written by hand and cannot be regenerated without flattening them. They can
    # still be checked. Publishing a pack used to leave them saying nine sheets and 146
    # stickers while the page carried ten and 158, which is the kind of wrong a reader spots
    # before we do.
    chip = re.search(r'<span class="chip">(\d+) stickers</span>', src)
    if chip and int(chip.group(1)) != total:
        print(f"  CHECK  packs.html hero chip says {chip.group(1)} stickers, the page has {total}")
    print(f"  (hero copy is hand-written: {len(PACKS)} sheets, {total} stickers. index.html "
          f"spells both out in words and is not checked — read it when either changes.)")


# The order the page shows the packs in, which is not the catalogue's order. Halloween and
# Deepavali are two sections rather than one "Festive" shelf, and since 1 November 2026 Deepavali
# is first: Halloween is over and the festival is a week out. The app's More fun is ordered by
# build_catalogue.py (CATEGORY_ORDER) and is a separate decision, moved the same day for the same
# reason. Inside each section the animated packs come first: a sticker that moves is
# the thing a first-time reader did not expect from a free app, and it only does its work if it
# is on screen before the scrolling stops. The still sheets follow, and they are the larger ones,
# so nothing is hidden by being second. Anything not listed, such as a pack somebody sent in,
# goes after these in the order it was found. Sorted in place: build_deck already holds this
# list.
# The running order of the shelves is not written here any more: build_catalogue works it out
# from today's date, so whatever festival is in season leads and a festival that has gone sinks
# below the year-round packs. Only the order WITHIN a shelf is a judgement, and that lives in
# build_catalogue.RUNS beside the dates. See the long note there, including the part about this
# being decided when the site is built and not when it is read.
# RUNS holds scenes as well as packs, because the app's shelf carries both, and the scene ids
# are simply left in: they match no pack and sort against nothing. They must NOT be filtered out
# against PACKS here -- PACKS is still being filled when this runs, and a slug added later (as
# oyen-kampung is) would be dropped from the running order and fall to the end of the page.
#
# Each shelf's heading is carried by its first pack, so the order within a RUN is not free to
# rearrange: move the first pack and the heading travels with it.
PAGE_ORDER = [
    pack_id
    for occasion in _catalogue.occasion_order()
    for pack_id in _catalogue.RUNS[occasion]
]


# At import, not inside main(), because build_deck.py imports PACKS and builds the rail from
# it — an unlisted pack has to be in the list before either script walks it. extend() rather
# than a rebind so the list build_deck already holds is the one that grows.
for _entry in unlisted():
    extract(_entry["slug"])                       # shades() reads the unpacked stickers
    _entry["c1"], _entry["c2"] = shades(_entry["slug"], _entry.pop("files"))
    PACKS.append(_entry)
PACKS.sort(key=lambda p: PAGE_ORDER.index(p["slug"]) if p["slug"] in PAGE_ORDER else len(PAGE_ORDER))

# Seasonal packs put away until next year (build_catalogue.RESTING) are not on the page either. A
# shelf's heading is carried by its first pack, so it is handed on to the first one still out; a
# shelf with none left loses its heading with them. In place, for build_deck, like the sort above.
_resting, _heading, _shown = _catalogue.resting(), None, None
for _entry in list(PACKS):
    _heading = _entry["section"] or _heading
    if _entry["slug"] in _resting:
        PACKS.remove(_entry)
        continue
    _entry["section"], _shown = (None if _heading == _shown else _heading), _heading

# The pack that opens the first shelf. Its heading and wheel are the ones at the top of the
# page, inside the deck markers, so sheet_html() writes no region of its own for it.
FIRST_SHELF = next((p["slug"] for p in PACKS if p["section"]), None)


if __name__ == "__main__":
    main()
