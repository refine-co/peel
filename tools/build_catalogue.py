#!/usr/bin/env python3
"""Build the catalogue Peel's "More fun" screen reads.

Two files, same items.

**The floor** ships inside the APK and is what the screen shows the instant it opens — first
run, aeroplane mode, or a user who never pulls. Its thumbnails are asset paths.

**The overlay** is `catalogue.json` on the site, fetched only when someone pulls the grid down.
It carries the same items plus everything the app cannot already have: a thumbnail inlined as
base64 WebP, because fetching N thumbnails would be N sockets per screen and a log of who
opened what; and `needs`, the lowest versionCode that can open the item, so a file in a format
an older Peel cannot read is greyed with a reason instead of failing at import.

Fetched only on a pull, never at launch and never on a timer. That is what keeps the listing
sentence close to true: the request is a consequence of someone asking for it.

Everything here is read out of the archives themselves, exactly as `build_scenes.py` builds the
scene cards from the `.chill`. The catalogue therefore cannot describe something the file does
not contain, and the thumbnail in the grid is the file's own.

    python3 site/tools/build_catalogue.py

Writes catalogue.json and one thumbnail per item into the Android project's assets.
"""

import base64
import datetime
import hashlib
import io
import json
import os
import pathlib
import re
import zipfile

from PIL import Image

SITE = pathlib.Path(__file__).resolve().parent.parent
PACKS_DIR = SITE / "packs"

SCENES_DIR = SITE / "scenes"

# Ready-made Dayleaf pages. One .webp each, no archive and no manifest: a template is a
# picture, and the only thing the app does with it is copy it behind a new page.
#
# These are listed in the site overlay and NOT in the bundled floor. The twelve that ship
# inside the app live in the app's own assets/dayleaf-templates/ and are named in
# DayleafTemplates.kt; putting them in the floor as well would be a second list of the same
# pictures, able to disagree with the first.
TEMPLATES_DIR = SITE / "dayleaf"

# The Android project, which is a separate repo. Written into rather than read from, because the
# site is where the downloadable files live and so the site is where the truth is.
ASSETS = pathlib.Path(os.environ.get("PEEL_ASSETS") or (pathlib.Path.home() / "Projects/android-peel/app/src/main/assets"))
THUMBS = ASSETS / "catalogue"
PREVIEWS = ASSETS / "previews"
# The same tiles, published beside the pack so the app can show a sheet for a pack that did
# not exist when the installed release was built.
SITE_PREVIEWS = SITE / "packs" / "img"
PREVIEW_BASE = "https://peel.refineco.app/packs/img"

BASE = "https://peel.refineco.app"

# The lowest versionCode that can open each kind. Packs have been importable since the first
# release; `.chill` arrived with Peel 2.0.0, versionCode 15. This is per kind today because no
# file yet needs more than its kind's floor -- the day one does, it gets its own number here
# and every older install greys it out with a reason instead of downloading it and failing.
# Templates arrive with the release that can show them. 2.5.4 is versionCode 54 and is in
# review without the Dayleaf shelf, so the first build that can open a downloaded template is
# 55 — and an older phone must be told that rather than shown a tile that does nothing.
NEEDS = {"pack": 1, "scene": 15, "template": 55}

# One file that needs more than its kind's floor. A paid pack belongs here on the day it is
# published: FreeContent is compiled into the app, so a build released before the pack existed
# has never heard of its fingerprint and would hand it over for nothing. Naming the release
# that does know it means every older install greys the card out with "Update Peel to get
# this" instead -- which is the wrong-in-the-harmless-direction failure.
NEEDS_BY_ID: dict[str, int] = {
    "dead-honest": 23, "sir-crow": 23, "just-lurking": 25,
    # The Deepavali shelf needs Peel 2.5.0 (versionCode 50): that build carries their fingerprints
    # and the animated sheet previews and the price on the card that let them sell themselves.
    # Little Diya and Kolam Lights came off this list when they went free on 1 November 2026:
    # a free pack has no fingerprint to recognise, so an older build can have it.
    "lakshmi": 50, "divine-blessings": 50, "mayil": 50,
    "deepavali-doorstep": 50,
    # The Christmas paid packs, for the same reason as the Deepavali ones: 2.5.0 is the first build
    # that plays a locked pack's sheet and puts the price on its card.
    "cosy-windows": 50, "knitted-friends": 50, "velvet-tartan": 50, "sweet-season": 50,
    # Ho Ho Oops (9 November 2026), the sixth Christmas pack, for the same reason.
    "ho-ho-oops": 50,
    # Gleany the Naughty Coin (15 November 2026), paid, for the same reason as the Christmas packs.
    "gleany-naughty": 50,
    # Half of This (20 November 2026), paid, for the same reason as the Christmas packs.
    "half-of-this": 50,
    # Caught (22 November 2026), paid, for the same reason as the Christmas packs.
    "caught": 50,
    # The Christmas run (30 November 2026), paid, for the same reason as the Christmas packs.
    # 2.5.22 (versionCode 72) also carries their fingerprints, but needs stays 50: every 2.5.x
    # build reads `paid` from this list, and 72 would grey them out on every phone until it updates.
    "merry-everything": 50,
    "countdown": 50,
    "secret-santa": 50,
    "santa-off-duty": 50,
    "tropical-christmas": 50,
    "dear-santa": 50,
    "black-cat-christmas": 50,
    "christmas-pup": 50,
    "wrapping-fail": 50,
    "christmas-eve-mouse": 50,
    "thank-you-bear": 50,
    "sweater-weather": 50,
    "snowman-friends": 50,
    "cocoa-and-cookies": 50,
    "after-christmas": 50,
    # First Lamp is free, and 2.5.3 (versionCode 53) is the release that can tell: it is
    # the first build that reads a scene's price from this list instead of only from the
    # compiled one. An older build has never heard of the scene, and an unknown scene is
    # paid, so without this it would offer the thing and then refuse it. Greyed out with
    # "Update Peel to get this" is the right failure.
    "first-lamp": 53,
    # Christmas Eve is free, and for the same reason as First Lamp needs 2.5.3: older builds treat
    # an unknown scene as sold.
    "christmas-eve": 53,
    # The six paid Christmas scenes: 2.5.0 is the first build that puts a scene's price on its card.
    "christmas-market": 50,
    "aurora-cabin": 50,
    "santas-workshop": 50,
    "last-tram-home": 50,
    "gingerbread-kitchen": 50,
    "rooftop-sleigh": 50,
    # The nine paid Christmas scenes of 2 December 2026, for the same reason.
    "christmas-morning": 50,
    "snowy-lighthouse": 50,
    "cocoa-cafe": 50,
    "beach-christmas": 50,
    "toy-shop-after-hours": 50,
    "sledding-hill": 50,
    "reindeer-stable": 50,
    "tree-farm-at-dusk": 50,
    "north-pole-post-office": 50,
    # The general scenes, wave 1 (2 December 2026), for the same reason. 50 keeps them on the old
    # list for 2.5.0-2.5.21 (general scenes plan §6a, Yow #13).
    "dragons-library": 50,
    "cloud-whale-ferry": 50,
    "wizards-kitchen": 50,
    "capybara-hot-spring": 50,
    "moon-bakery": 50,
    "underwater-tea-party": 50,
    "mushroom-village": 50,
    "floating-island-harbour": 50,
    "treehouse-town": 50,
    "snail-caravan-market": 50,
    # Wave 2 (2 December 2026), for the same reason.
    "rainy-night-noodle-stall": 50,
    "bunny-burrow-dinner": 50,
    "night-train-through-the-stars": 50,
    "hedgehog-apple-harvest": 50,
    "frog-pond-orchestra": 50,
    "bee-honey-mill": 50,
    "starlight-observatory": 50,
    "cat-pirate-cove": 50,
    "giant-flower-greenhouse": 50,
    "paper-boat-canal-town": 50,
}

# Packs that are sold. Peel 2.4.1 (versionCode 25) reads `paid` from the fetched list, so a paid
# pack published from now on needs only an entry here and `needs` of 25 in NEEDS_BY_ID: no new
# release has to add its fingerprint. Builds before 2.4.1 ignore the flag, which is why the new
# pack's `needs` must be 25 -- those builds then grey the card instead of importing it free.
# Dead Honest and Sir Crow are also compiled into the app (FreeContent.PAID_PACKS) and stay so.
#
# Taking a pack off this list is not enough on its own, and that is the one thing to know here.
# The compiled list is consulted first and can only add to the price, never remove it: a build
# that carries a pack's fingerprint in FreeContent.PAID_PACKS locks it whatever this file says.
# So Little Diya and Kolam Lights were **reissued** on 1 November 2026 instead. Their manifests
# carry a `reissue` field, which moves the fingerprint, and an unrecognised pack is free by
# design -- so every install already out there hands them over for nothing as soon as it
# refreshes this list, with no release and no update. Their old fingerprints stay in
# FreeContent.PAID_PACKS, as that list is append-only: they now describe copies this site no
# longer serves.
PAID_IDS: set[str] = {
    "dead-honest", "sir-crow",
    "lakshmi", "divine-blessings", "mayil",
    "cosy-windows", "knitted-friends", "velvet-tartan", "sweet-season", "ho-ho-oops",
    # Gleany the Naughty Coin, Glean's mascot as an animated pack (Yow: "Paid", 14 Nov 2026).
    "gleany-naughty",
    # Half of This, two cats where every sticker is one half of something and the other half is
    # somebody else's (Yow: "Keep twelve", 20 Nov 2026).
    "half-of-this",
    # Caught, Oyen mid-crime in a Christmas house, twelve crimes (Yow: "Yes, publish it", 22 Nov
    # 2026). Built to answer a search with no supply: people type "animated christmas stickers"
    # and get still clipart.
    "caught",
    # The Christmas run, 15 animated packs of 12 (verifier #105, 30 Nov 2026). Paid, as every pack
    # is from that day (Yow: "no more free pack from now on").
    "merry-everything",
    "countdown",
    "secret-santa",
    "santa-off-duty",
    "tropical-christmas",
    "dear-santa",
    "black-cat-christmas",
    "christmas-pup",
    "wrapping-fail",
    "christmas-eve-mouse",
    "thank-you-bear",
    "sweater-weather",
    "snowman-friends",
    "cocoa-and-cookies",
    "after-christmas",
    # The two paid scenes. They were never listed here, because until 2.5.3 the app decided
    # a scene entirely from FreeContent.SCENES and an unknown scene was paid, so the flag
    # had nothing to do. 2.5.3 lets the catalogue say a scene is free -- which is what frees
    # a new scene without a release -- and the price of that is that a paid scene now has to
    # say so here. Leaving them out would hand them over.
    "knock-twice", "deepavali-doorstep",
    # Christmas 2026, six paid scenes (9 Nov). Named here and nowhere else: that is what sells a scene.
    "christmas-market", "aurora-cabin", "santas-workshop", "last-tram-home", "gingerbread-kitchen", "rooftop-sleigh",
    # Christmas 2026, nine more paid scenes (Yow: "Yes, upload all 9", 2 Dec 2026, festival thread #358).
    "christmas-morning", "snowy-lighthouse", "cocoa-cafe", "beach-christmas", "toy-shop-after-hours", "sledding-hill", "reindeer-stable", "tree-farm-at-dusk", "north-pole-post-office",
    # The general scenes, wave 1, ten paid year-round scenes (Yow: "Yes, deploy wave 1", general scenes #44).
    "dragons-library", "cloud-whale-ferry", "wizards-kitchen", "capybara-hot-spring", "moon-bakery", "underwater-tea-party", "mushroom-village", "floating-island-harbour", "treehouse-town", "snail-caravan-market",
    # The general scenes, wave 2, ten more paid year-round scenes (Yow: "Yes, deploy wave 2", general scenes #56).
    "rainy-night-noodle-stall", "bunny-burrow-dinner", "night-train-through-the-stars", "hedgehog-apple-harvest", "frog-pond-orchestra", "bee-honey-mill", "starlight-observatory", "cat-pirate-cove", "giant-flower-greenhouse", "paper-boat-canal-town",
}

# The packs and scenes that were free on 30 November 2026, and the only ones that may stay so.
# Yow, that day: "no more free pack from now on" -- every sticker pack and scene published
# after this ships paid, festival packs included; Dayleaf pages stay free ("Dayleaf stays
# free"). A pack is free here by leaving it out of PAID_IDS, so forgetting one line would give
# a new pack away. [free_but_new] makes the build refuse that instead. Never add to this set.
FREE_BEFORE_30_NOV_2026: frozenset[str] = frozenset({
    "christmas-eve", "merry-bright", "first-lamp", "happy-deepavali", "little-diya", "kolam-lights",
    "oyen-kampung", "just-lurking", "midnight-replies", "reactions", "say-it", "firefly-jar",
    "lantern-alley", "village-night", "low-light", "ghost-says", "moth-lights", "halloween",
    "halloween-night",
})


def free_but_new(items: list[dict]) -> list[str]:
    """Packs and scenes that would go out free without being on the 30 Nov 2026 list.

    Templates (Dayleaf pages) are not asked about: they stay free.
    """
    return sorted(
        e["id"] for e in items
        if e.get("kind") in ("pack", "scene")
        and e["id"] not in PAID_IDS
        and e["id"] not in FREE_BEFORE_30_NOV_2026
    )


# Categories. Peel groups packs by these on Home and in More fun. The list travels in the
# catalogue file, and each item names one by id, so adding a category or moving a pack between
# two needs no app release: an app that has no words for a category shows the name given here,
# and one that has never heard of the id shows the pack under "More". Ids are fixed once
# published -- the app keys the person's own filing on them. Peel 2.5.0 is the first to read
# them; older builds ignore the fields.
CATEGORIES = [
    {"id": "halloween", "en": "Halloween", "ms": "Halloween"},
    {"id": "cats", "en": "Cats", "ms": "Kucing"},
    {"id": "chat", "en": "Chat and reactions", "ms": "Sembang dan reaksi"},
    {"id": "cosy", "en": "Cosy nights", "ms": "Malam santai"},
    {"id": "festivals", "en": "Festivals", "ms": "Perayaan"},
]
CATEGORY_BY_ID: dict[str, str] = {
    "dead-honest": "halloween",
    "ghost-says": "halloween",
    "halloween-night": "halloween",
    "halloween": "halloween",
    "low-light": "halloween",
    "just-lurking": "cats",
    "midnight-replies": "cats",
    "oyen-kampung": "cats",
    "reactions": "chat",
    "say-it": "chat",
    "gleany-naughty": "chat",
    "sir-crow": "halloween",
    "moth-lights": "halloween",
    # Scenes carry one too, for later; More fun keeps its single Scenes ring for now.
    "firefly-jar": "cosy",
    "lantern-alley": "cosy",
    # The general scenes, wave 1 (2 December 2026), beside the other year-round scenes.
    "dragons-library": "cosy",
    "cloud-whale-ferry": "cosy",
    "wizards-kitchen": "cosy",
    "capybara-hot-spring": "cosy",
    "moon-bakery": "cosy",
    "underwater-tea-party": "cosy",
    "mushroom-village": "cosy",
    "floating-island-harbour": "cosy",
    "treehouse-town": "cosy",
    "snail-caravan-market": "cosy",
    # Wave 2 (2 December 2026).
    "rainy-night-noodle-stall": "cosy",
    "bunny-burrow-dinner": "cosy",
    "night-train-through-the-stars": "cosy",
    "hedgehog-apple-harvest": "cosy",
    "frog-pond-orchestra": "cosy",
    "bee-honey-mill": "cosy",
    "starlight-observatory": "cosy",
    "cat-pirate-cove": "cosy",
    "giant-flower-greenhouse": "cosy",
    "paper-boat-canal-town": "cosy",
    "village-night": "cosy",
    "knock-twice": "halloween",
    # The Deepavali shelf. Not published until 2.5.0 is live: these ids exist here so the day
    # the files go into site/packs and site/scenes they come out filed and priced correctly.
    "happy-deepavali": "festivals",
    "lakshmi": "festivals",
    "divine-blessings": "festivals",
    "little-diya": "festivals",
    "mayil": "festivals",
    "kolam-lights": "festivals",
    "deepavali-doorstep": "festivals",
    "first-lamp": "festivals",
    "christmas-eve": "festivals",
    "christmas-market": "festivals",
    "aurora-cabin": "festivals",
    "santas-workshop": "festivals",
    "last-tram-home": "festivals",
    "gingerbread-kitchen": "festivals",
    "rooftop-sleigh": "festivals",
    "christmas-morning": "festivals",
    "snowy-lighthouse": "festivals",
    "cocoa-cafe": "festivals",
    "beach-christmas": "festivals",
    "toy-shop-after-hours": "festivals",
    "sledding-hill": "festivals",
    "reindeer-stable": "festivals",
    "tree-farm-at-dusk": "festivals",
    "north-pole-post-office": "festivals",
    # Christmas 2026: one free greeting pack and four paid animated packs, 9 November 2026.
    "merry-bright": "festivals",
    # Half of This, 20 November 2026: Christmas by way of a cracker and a bedtime.
    "half-of-this": "festivals",
    "caught": "festivals",
    "cosy-windows": "festivals",
    "ho-ho-oops": "festivals",
    "knitted-friends": "festivals",
    "velvet-tartan": "festivals",
    "sweet-season": "festivals",
    # The Christmas run of 30 November 2026, in Festivals like the other Christmas items (Design #176).
    # Five of these ids are not built yet; an id with no file matches nothing.
    "merry-everything": "festivals",
    "merry-christmas-six-ways": "festivals",
    "countdown": "festivals",
    "group-chat-roles": "festivals",
    "tropical-christmas": "festivals",
    "black-cat-christmas": "festivals",
    "christmas-pup": "festivals",
    "santa-off-duty": "festivals",
    "sweater-weather": "festivals",
    "reindeer-moods": "festivals",
    "smart-cookie": "festivals",
    "snowman-friends": "festivals",
    "cocoa-and-cookies": "festivals",
    "dear-santa": "festivals",
    "secret-santa": "festivals",
    "wrapping-fail": "festivals",
    "christmas-eve-mouse": "festivals",
    "dinner-survival": "festivals",
    "thank-you-bear": "festivals",
    "after-christmas": "festivals",
}

# What leads More fun. The list's own order is the page's order: the app shows categories in the
# order it first meets them and cards in the order they are listed, so a shelf takes the top by
# being named first here and gives it back by moving down, with no release either way.
# Deepavali leads from 1 November 2026: Halloween is behind us, the festival is a week out, and
# the shelf now has two free sheets in it rather than one. Halloween keeps second place rather
# than going to the back, because its packs are the ones the listing screenshots show, and the
# cats follow. Categories left out of this list follow, in the order the packs happen to be in.
# Inside Deepavali the scene leads, then the paid hero, and the free greeting sits fourth, where
# the person who came for a free greeting still finds it without the first card being a free one.
# CATEGORY_ORDER is worked out further down, from the date, by the same rule as the shelves:
# see `occasion_order`. It used to be hand-written, and moving Halloween to the back of it on
# 9 November 2026 was a hand edit somebody had to remember to make. Nobody has to make it again.
# What is in season, and therefore what leads "More fun".
#
# This used to be one hand-written running order, which is why Deepavali still sat above the
# year-round packs a fortnight after Deepavali had been and gone, and why Halloween sat below
# Deepavali for no reason anyone could state. The running order is now worked out from the date:
# a festival that is in season leads, the year-round packs sit in the middle, and a festival that
# has passed sinks below them until its next one comes round.
#
# IT IS WORKED OUT WHEN THE SITE IS BUILT, NOT WHEN IT IS READ. Both the app and the page get a
# fixed order baked into catalogue.json and packs.html, so the shelf only moves when somebody
# rebuilds. Rebuild at the turn of a season or the Christmas shelf will still be leading in
# February. Making it move on its own would mean the app sorting by date at run time, which is an
# app release, not a site build.
#
# Within an occasion the order stays hand-written, because it carries a judgement a date cannot:
# the free greeting goes first so the shelf opens with something to take, then the paid packs.
RUNS: dict[str, list[str]] = {
    "christmas": [
        # The nine scenes of 2 December 2026 follow Christmas Eve, new before live (Design's
        # _runs_christmas_order, design-xmas9-table.json).
        "christmas-eve", "christmas-morning", "snowy-lighthouse", "cocoa-cafe", "beach-christmas",
        "toy-shop-after-hours", "sledding-hill", "reindeer-stable", "tree-farm-at-dusk",
        "north-pole-post-office",
        "christmas-market", "aurora-cabin", "santas-workshop",
        "last-tram-home", "gingerbread-kitchen", "rooftop-sleigh",
        # Merry & Bright stays the first pack: it carries the shelf heading. Then the 20 packs of
        # 30 November 2026 (Design #176): greetings, then everyday December moods and characters,
        # then the packs tied to one moment, in the order the moment comes. New before live, so
        # someone who has looked since 9 November sees something new at the top.
        "merry-bright",
        "merry-everything", "merry-christmas-six-ways", "countdown", "group-chat-roles",
        "tropical-christmas", "black-cat-christmas", "christmas-pup", "santa-off-duty",
        "sweater-weather", "reindeer-moods", "smart-cookie", "snowman-friends",
        "cocoa-and-cookies", "dear-santa", "secret-santa", "wrapping-fail",
        "christmas-eve-mouse", "dinner-survival", "thank-you-bear", "after-christmas",
        "caught", "half-of-this", "ho-ho-oops", "cosy-windows",
        "knitted-friends", "velvet-tartan", "sweet-season",
    ],
    "year-round": [
        "reactions", "say-it", "gleany-naughty", "oyen-kampung",
        "firefly-jar",
        # The general scenes, wave 1, in Design's year-round order (design-g20-table.json).
        "dragons-library", "cloud-whale-ferry", "wizards-kitchen", "capybara-hot-spring", "moon-bakery",
        "underwater-tea-party", "mushroom-village", "floating-island-harbour", "treehouse-town", "snail-caravan-market",
        # Wave 2 follows wave 1, in Design's order.
        "rainy-night-noodle-stall", "bunny-burrow-dinner", "night-train-through-the-stars", "hedgehog-apple-harvest", "frog-pond-orchestra",
        "bee-honey-mill", "starlight-observatory", "cat-pirate-cove", "giant-flower-greenhouse", "paper-boat-canal-town",
        "lantern-alley", "village-night",
    ],
    "halloween": [
        "just-lurking", "low-light", "ghost-says", "moth-lights", "dead-honest", "sir-crow",
        "halloween", "halloween-night", "midnight-replies", "knock-twice",
    ],
    "deepavali": [
        "first-lamp", "deepavali-doorstep", "divine-blessings", "lakshmi",
        "happy-deepavali", "little-diya", "mayil", "kolam-lights",
    ],
    # New Year 2027 (1 January). Empty until the first pack is built: add each id here, in the
    # order the shelf should show them, in the same change that publishes it. Its items also need
    # CATEGORY_BY_ID "festivals". Merry & Bright already carries "Happy New Year" stickers but
    # stays on the Christmas run.
    "new-year": [],
}

# The day each festival falls on, and how long its shelf is worth leading. The lead is when the
# shelf starts being useful, the tail is how long people are still sending it afterwards.
# Christmas gets a long lead because the packs are bought to be used through December.
OCCASION_DAYS: dict[str, tuple[int, int]] = {
    "christmas": (12, 25),
    "halloween": (10, 31),
    "new-year": (1, 1),
}
OCCASION_WINDOW: dict[str, tuple[int, int]] = {
    "christmas": (55, 8),
    "halloween": (31, 2),
    "deepavali": (14, 2),
    # A week of lead, because the whole year's interest in New Year is the week of 25 Dec to
    # 1 Jan (Pinterest Trends, US, read 29 Nov 2026), and three days after for the late replies.
    "new-year": (7, 3),
}
# Deepavali moves every year, so it cannot be a month and a day. Only years somebody has actually
# looked up go in here; an unknown year falls back to the most recent known date and SAYS SO in
# the build output, rather than quietly ordering the shelf by a guess.
#
# These are Malaysia's dates, read 22 November 2026 from publicholidays.com.my/deepavali (national
# except Sarawak). India's differ by a day in 2027 — publicholidays.in gives 29 October where
# Malaysia gives the 28th — and agree in 2026 and 2028. The earlier of the two is used, so the
# shelf is never late for either; the two-day tail below carries it past India's day as well.
# This is RefineCo's own shelf and India is its biggest market, so the difference is worth
# knowing before anyone "corrects" one of these by a day.
DEEPAVALI_BY_YEAR: dict[int, tuple[int, int]] = {
    2026: (11, 8),     # Sunday. Both countries agree.
    2027: (10, 28),    # Thursday in Malaysia; India observes the 29th.
    2028: (10, 17),    # Tuesday. Both countries agree.
}


def _occasion_day(name: str, year: int) -> tuple[datetime.date, bool]:
    """(the date this occasion falls on in [year], whether that date is actually known)."""
    if name in OCCASION_DAYS:
        month, day = OCCASION_DAYS[name]
        return datetime.date(year, month, day), True
    known = DEEPAVALI_BY_YEAR.get(year)
    if known:
        return datetime.date(year, *known), True
    latest = DEEPAVALI_BY_YEAR[max(DEEPAVALI_BY_YEAR)]
    return datetime.date(year, *latest), False


# How many days after its date a festival still counts as "now" against one that is coming.
PAST_GRACE_DAYS = 1

_WARNED: set[str] = set()          # so the note above is said once a build, not once a call


def occasion_order(today=None) -> list[str]:          # a datetime.date, or today's
    """The occasions of RUNS, in the order their shelves should appear today.

    In season first. Among those, a festival still to come (or at most a day past, so Boxing Day
    is still Christmas) ranks ahead of one more than a day past its date, soonest first in each
    group. That is what lets New Year lead from 27 Dec while Christmas, whose tail runs to 2 Jan,
    is still in season; under plain "soonest first" a past day counts as negative and Christmas
    would hold the top until it left season. Then the year-round shelf. Then the festivals that
    have been and gone, the one coming round soonest at the top of them."""
    today = today or datetime.date.today()
    ranked, guessed = [], []
    for name in RUNS:
        if name == "year-round":
            continue
        lead, tail = OCCASION_WINDOW[name]
        in_season, days_away = False, None
        for year in (today.year - 1, today.year, today.year + 1):
            day, known = _occasion_day(name, year)
            if not known and year >= today.year:
                guessed.append(name)
            if -tail <= (day - today).days <= lead:
                in_season, days_away = True, (day - today).days
                break
            if (day - today).days > 0 and days_away is None:
                days_away = (day - today).days
        stale = in_season and days_away < -PAST_GRACE_DAYS
        ranked.append((0 if in_season else 1, 1 if stale else 0,
                       days_away if days_away is not None else 9999, name))
    ranked.sort()
    order = [name for rank, _, _, name in ranked if rank == 0]
    order.append("year-round")
    order += [name for rank, _, _, name in ranked if rank == 1]
    for name in sorted(set(guessed) - _WARNED):
        _WARNED.add(name)
        print(f"  NOTE  {name}'s next date is not in DEEPAVALI_BY_YEAR; "
              f"ordered against the last known one. Add the real date.")
    return order


# Which shelves an occasion owns. "More fun" groups by category before it reads the running
# order, so the categories have to move with the seasons too, or a Halloween shelf sits above
# the year-round ones all through December however the packs inside it are sorted.
CATEGORIES_OF: dict[str, list[str]] = {
    "christmas": ["festivals"],
    "deepavali": ["festivals"],
    "halloween": ["halloween"],
    "new-year": ["festivals"],
    "year-round": ["cats", "chat", "cosy"],
}


def category_order(today=None) -> list[str]:
    """The categories, in the order their shelves should appear today.

    Christmas and Deepavali share the single `festivals` category, so this cannot sink Deepavali
    below the year-round shelves while Christmas is leading -- the category goes where its
    earliest occasion puts it, and the two festivals can only be separated from each other by
    the running order within that one shelf. Splitting them would mean a new category id, which
    an install that has not refreshed would file under More."""
    order: list[str] = []
    for occasion in occasion_order(today):
        for category in CATEGORIES_OF[occasion]:
            if category not in order:
                order.append(category)
    for category in (c["id"] for c in CATEGORIES):
        if category not in order:
            order.append(category)
    return order


CATEGORY_ORDER = category_order()
SHELF_ORDER = [pack_id for occasion in occasion_order() for pack_id in RUNS[occasion]]


# Seasonal sticker packs put away until their season comes round (Yow, 26 December 2026: "temporary
# remove those outdated season stickers pack for now, we can post it again next year"). Packs only;
# scenes and Dayleaf pages stay. Each group is left out of More fun and packs.html on every build
# before its date, and the first build ON OR AFTER that date puts it back. Nothing is deleted: the
# files, their pictures and their paid paths stay where they are.
#
# A date is the festival's own lead (OCCASION_WINDOW) before its next day. As with the running
# order, nothing moves until somebody builds. When a season ends, move its date on a year.
#
# The seasonal packs not named here stay out all year, because they work in any chat.
#
# On the day a group comes back or goes away, also change what is written by hand: the counts and
# pictures in packs.html (title, description, hero), index.html and ios.html. catalogue.json then
# needs a free slot for each free pack returning (8 in all): name more in OLD_LIST_LEAVE_OUT if full.
RESTING: dict[str, tuple[datetime.date, list[str]]] = {
    "halloween": (datetime.date(2027, 9, 30), [
        "low-light", "ghost-says", "halloween", "halloween-night",
    ]),
    "deepavali": (datetime.date(2027, 10, 14), [
        "divine-blessings", "lakshmi", "happy-deepavali", "little-diya", "mayil", "kolam-lights",
    ]),
    "christmas": (datetime.date(2027, 10, 31), [
        "merry-bright", "merry-everything", "countdown", "tropical-christmas",
        "black-cat-christmas", "christmas-pup", "santa-off-duty", "dear-santa", "secret-santa",
        "wrapping-fail", "christmas-eve-mouse", "thank-you-bear", "caught", "ho-ho-oops",
        "cosy-windows", "knitted-friends", "velvet-tartan", "sweet-season",
    ]),
}

# The paid seasonal packs whose fingerprints are compiled into Peel 2.5.22 (versionCode 72) and
# every later build (FreeContent.PAID_PACKS, checked at each tag from v2.5.22 to v2.5.27). Those
# builds keep such a pack locked with no entry in the list. A paid pack that is NOT compiled in is
# free to import once its entry goes, so only these may rest. Rebuilding a pack changes its
# fingerprint, so the build compares it with the one here and stops if they differ.
PAID_IN_EVERY_BUILD_FROM_72: dict[str, str] = {
    "merry-everything": "53afffb9ec35bdf3201278f4d9d0dccdfbdc1d1a16bf67622a3f46b0125ab911",
    "countdown": "0a0931e88798cfbd2191450f91858e9762877bd1c79ac91e1c81edca2d89ef04",
    "tropical-christmas": "095dc75b4b3a61908277192cda8acdd13cdb77ee54d5ea7beaae3588fa067073",
    "black-cat-christmas": "c903e3b473aa172e38d247be452843f8504e86b738444ec8d3e322d59311618c",
    "christmas-pup": "60a88d7187e2eb3131099da3f1057a5982c5bf610936deb2abbeba08380709a3",
    "santa-off-duty": "b80bf9f8ac754e8fe7407e754237797058d826910296df37e9f637345675e02d",
    "sweater-weather": "3cfd0e04baf4502ada5c05b25482ad694c51bf750cc9c40e1dd5c05f81bb95ee",
    "snowman-friends": "0d4559eb1e0697d7e467582b130e769307d1f91dc420ad1ef2aa98b6820195dc",
    "cocoa-and-cookies": "04dc5c0c5d9c1a29337f79142811a0dae49b9b5cf8669260f680b2f7e8f52dc4",
    "dear-santa": "28822d9b7c53ae181a5b7f02433b99de9c749ca67d07f4e0118517747a141b63",
    "secret-santa": "748a435bca894170db23aa7e28353a5de9b85c52413df086c7ea7b7d2c2bfcce",
    "wrapping-fail": "559053fac8b6d1560ae886dbdc3f4dba7d9370fc183cf087c80ddc6e54be19d9",
    "christmas-eve-mouse": "706f669e690751c7232485398d23b9175e6be01a9fc25a6cffff4dc3dee90b2a",
    "thank-you-bear": "87d1cab1487ee016801304c9c757c4fd4cf5f83b53b238f7b9df99fadd20fe1a",
    "after-christmas": "1ac6c4638dbcd098e6d78469d16df7713239f7a08221f6eadc0dbcbe7522c4a0",
    "caught": "493e4b216777da87aa8734cbf00219c4fa45959d628e178f85f98eefc1c4a625",
    "half-of-this": "e321b70c852205bd7d263caf53c96202390905a20ff993d13a6743837fa0dada",
    "ho-ho-oops": "550c21a4277fffb27a1b9bd396050ff4191c8bb1d1515d33bf3bb0ccc6dd3e6d",
    "cosy-windows": "8bea1779e1d764aff1037ab2488957a2fe1aba1aa74f691098d8f320bf15297f",
    "knitted-friends": "9ef851ecd9c7574c2dc6285909f441fffd9252f2d175695d368bc05402fa53bd",
    "velvet-tartan": "4c58afe0f46631cc365defe7ea7edcdecb5ebc70c1be4cfde671b396f7370f74",
    "sweet-season": "ed53611b0986b5742516fecc2551e11bbe60077df0e1e8cdb3efa11cfff32294",
    "divine-blessings": "674412ccc8607b9536a66de17d5e3bb97e186806d6e4298c59e2f834dae784de",
    "lakshmi": "86065792594043dc01c221db1b5c29ef5c8ae9d2bffa0c895398a92459df56cc",
    "mayil": "7566d448be4c8cfc36f58c8b2534ab34782e4ce97088b2a3f9725c3a3da3b3bd",
    "dead-honest": "4a11834a59585f0c0f6b9c5e51c60a80872e8a8b0466d92f32c4cb4f146f86ae",
    "sir-crow": "8f17a87b106cb3ef71fd5226d6a3b5774986921561d9cf1dcc0bea3dc4638126",
}


def resting(today=None) -> set[str]:          # a datetime.date, or today's
    """The pack ids put away today."""
    today = today or datetime.date.today()
    return {pack_id for back, ids in RESTING.values() if today < back for pack_id in ids}


def put_away(items: list[dict], rest: set[str], *, old_list: bool) -> list[dict]:
    """[items] without the packs in [rest].

    [old_list] is catalogue.json, for Peel 2.5.21 and older, and it keeps the paid ones: those
    builds learn that a pack is paid only from this list (see first_list)."""
    by_id = {i["id"]: i for i in items}
    for pack_id in sorted(rest):
        if not any(pack_id in run for run in RUNS.values()):
            raise SystemExit(f"RESTING names {pack_id}, which is on no shelf in RUNS")
        item = by_id.get(pack_id)
        if item is None:
            continue
        if item["kind"] != "pack":
            raise SystemExit(f"RESTING names {pack_id}, which is a {item['kind']}, not a pack")
        if item.get("paid") and PAID_IN_EVERY_BUILD_FROM_72.get(pack_id) != item.get("manifestSha256", ""):
            raise SystemExit(f"RESTING names the paid pack {pack_id}, which Peel 2.5.22 does not know "
                             "is paid: without its entry it would import free.")
    return [i for i in items if i["id"] not in rest or (old_list and i.get("paid"))]


# A paid pack's file does not sit at packs/<id>.peel, where anybody can type it. It sits in a
# directory nobody can guess, and no page on the site links to it -- the only place the path is
# published is this catalogue, which is what the app reads. That is as far as a static host can
# go: GitHub Pages serves a GET to the app and to a browser identically, so a real gate would
# need a host that can check something, and the gate that does hold is in Peel, at import,
# against the unlock on the phone. This only stops the file being one click or one guess away.
# A token here is permanent: change one and every install with the old list 404s on that pack
# until it refreshes. Which is also why a pack that stops being sold keeps its directory rather
# than moving back to packs/<id>.peel: Just Lurking, Little Diya and Kolam Lights are all free
# and all still in here. Nothing is gained by moving the file and a stale list would 404.
VAULT: dict[str, str] = {
    "dead-honest": "k7qf3xd92m",
    "sir-crow": "b4htz8rn51",
    "just-lurking": "w9vmc26pdj",
    # The Deepavali shelf (2.5.0). Permanent once published, like the three above.
    "lakshmi": "4czrg7tcz5",
    "divine-blessings": "lmmj3f1dbk",
    "little-diya": "mxacof091w",
    "mayil": "0sxrvxrdjl",
    "kolam-lights": "lvt40sbtfy",
    # Christmas 2026. Permanent once published.
    "cosy-windows": "qx85gxsztu",
    "knitted-friends": "itxy9f7tsw",
    "velvet-tartan": "3kw1ftjsvc",
    "sweet-season": "md7udw71bs",
    "ho-ho-oops": "o8pn3ip0sl",
    # Gleany the Naughty Coin, 15 November 2026. Permanent once published.
    "gleany-naughty": "y33wtg7h54",
    # Half of This, 20 November 2026. Permanent once published.
    "half-of-this": "ybpnez5zv9",
    # Caught, 22 November 2026. Permanent once published.
    "caught": "p5w2fde3j3",
    # The Christmas run, 15 packs passed 30 November 2026 (#105). Permanent once published.
    "merry-everything": "2hrcaa1dv3",
    "countdown": "x8fj2nccyh",
    "secret-santa": "qrc1mgtkrc",
    "santa-off-duty": "9kqgm2xdnl",
    "tropical-christmas": "4plo7q1e04",
    "dear-santa": "v3e7rm38wi",
    "black-cat-christmas": "eh4ie55f6o",
    "christmas-pup": "zofd9hqxou",
    "wrapping-fail": "sb4lqk6989",
    "christmas-eve-mouse": "ock2ug3j9d",
    "thank-you-bear": "vzk4xgat03",
    "sweater-weather": "uimrdt3mvo",
    "snowman-friends": "ioaehyovzz",
    "cocoa-and-cookies": "ctqem5j33c",
    "after-christmas": "xv7u6l0cmm",
}

# The inline thumbnail. 192 px because a grid cell is 500-560 px on a 3x display and 96 would
# be a five-fold upscale; WebP with alpha because pack trays are cut-outs and a white box
# behind a sticker is the failure this is meant to avoid.
INLINE_MAX = 192
INLINE_QUALITY = 72

# What every installed Peel will read of a list, compiled in (Catalogue.MAX_ITEMS and
# PackDownloader.MAX_CATALOGUE_BYTES at 2.5.21). Past the item count the app silently drops the
# tail; past the byte count it refuses the whole file and nothing new shows on any phone. A build
# that would cross either stops here instead of publishing it. Neither moves for phones that do not
# update, so raising these numbers is never the fix for catalogue.json.
MAX_ITEMS = 120
MAX_BYTES = 512 * 1024

# The second list, catalogue-2.json, read by Peel 2.5.22 (versionCode 72) and later with larger
# limits (CatalogueStore.MAX_ITEMS and PackDownloader.MAX_CATALOGUE_BYTES in that build). It
# carries every item. catalogue.json stays for the installs that cannot read it: only what such
# a build can open, cut from the end until it fits the limits above.
MAX_ITEMS_2 = 300
MAX_BYTES_2 = 2 * 1024 * 1024
LAST_FIRST_LIST_BUILD = 71           # 2.5.21, the newest versionCode that reads catalogue.json


def within_limits(name: str, text: str, max_items: int = MAX_ITEMS, max_bytes: int = MAX_BYTES) -> str:
    """[text] unchanged if a Peel with these limits reads all of it; otherwise the build stops.

    Counts what the app counts: the items array, and the UTF-8 bytes it receives decoded."""
    count = len(json.loads(text)["items"])
    size = len(text.encode("utf-8"))
    if count > max_items:
        raise SystemExit(f"{name}: {count} items is over the {max_items} the app reads; "
                         f"Peel would drop the last {count - max_items}. Nothing written.")
    if size > max_bytes:
        raise SystemExit(f"{name}: {size:,} bytes is over the {max_bytes:,} the app accepts; "
                         f"Peel would refuse the whole list. Nothing written.")
    return text


# What catalogue.json leaves out on purpose, by name, so phones on 2.5.21 and older see everything
# else (Yow, general scenes #13, #22). Nothing is cut silently any more: a list over 120 items or
# 512 KiB stops the build, and the fix is a name here. The order is Design's (general scenes #24):
# Dayleaf pages, least wanted through December and January first. After wave 2 of the general
# scenes the first four go (autumn, spring, cake-slice, bus); each paid New Year pack after that
# takes the next one. Every id here stays in catalogue-2.json.
# Wave 2 (Yow #56): the first four.
OLD_LIST_LEAVE_OUT: list[str] = ["autumn", "spring", "cake-slice", "bus"]


def first_list(items: list[dict], dump, leave_out=None) -> tuple[list[dict], list[dict]]:
    """(what catalogue.json keeps, what it leaves out), for builds up to 2.5.21.

    Left out: an item those builds cannot open (they would only grey it), and the ids named in
    [leave_out] (OLD_LIST_LEAVE_OUT by default). Everything else is kept, or the build stops.

    A paid pack is never left out. 2.5.21 knows the Christmas-run packs only from this list, and a
    pack it has no `paid` entry for is free to import from the website. A scene left out stays
    locked (an unknown scene is paid) and a Dayleaf page is free anyway, so either may go.

    [dump] turns a list of items into the file's text, so the bytes are measured as written."""
    leave_out = OLD_LIST_LEAVE_OUT if leave_out is None else leave_out
    by_id = {i["id"]: i for i in items}
    twice = sorted({x for x in leave_out if leave_out.count(x) > 1})
    if twice:
        raise SystemExit(f"OLD_LIST_LEAVE_OUT names {', '.join(twice)} twice")
    unknown = [x for x in leave_out if x not in by_id]
    if unknown:
        raise SystemExit(f"OLD_LIST_LEAVE_OUT names {', '.join(unknown)}, which is not in the list")
    paid = [x for x in leave_out if by_id[x]["kind"] == "pack" and by_id[x].get("paid")]
    if paid:
        raise SystemExit(f"OLD_LIST_LEAVE_OUT names the paid pack {', '.join(paid)}: Peel 2.5.21 "
                         "would import it free from the website. Leave out a Dayleaf page instead.")
    # The other way off the old list: `needs` above what 2.5.21 reads (verifier, general scenes
    # #42). A paid pack would leave it just the same, and 2.5.21 would import it free.
    too_new = [i["id"] for i in items
               if i["kind"] == "pack" and i.get("paid") and i["needs"] > LAST_FIRST_LIST_BUILD]
    if too_new:
        raise SystemExit(f"{', '.join(too_new)}: a paid pack with needs above {LAST_FIRST_LIST_BUILD} "
                         "leaves catalogue.json, and Peel 2.5.21 would import it free from the website. "
                         "Give it needs 50 (2.5.0 reads `paid` from the list).")
    named = set(leave_out)
    kept = [i for i in items if i["needs"] <= LAST_FIRST_LIST_BUILD and i["id"] not in named]
    dropped = [i for i in items if i["needs"] > LAST_FIRST_LIST_BUILD or i["id"] in named]
    if len(kept) > MAX_ITEMS:
        raise SystemExit(f"catalogue.json: {len(kept)} items is over the {MAX_ITEMS} Peel 2.5.21 "
                         f"reads. Name {len(kept) - MAX_ITEMS} more in OLD_LIST_LEAVE_OUT (Design's "
                         "order, general scenes #24). Nothing written.")
    size = len(dump(kept).encode("utf-8"))
    if size > MAX_BYTES:
        raise SystemExit(f"catalogue.json: {size:,} bytes is over the {MAX_BYTES:,} Peel 2.5.21 "
                         "accepts. Nothing written.")
    return kept, dropped


# The ids in Peel 2.5.21's own bundled list (assets/catalogue.json at tag v2.5.21, ae495c6, vc71):
# 13 scenes and 27 packs. For these the app draws its bundled picture and ignores the list's
# thumb (Catalogue.merge), so catalogue.json gives them a small one. Builds older than 2.5.21 that
# lack one of these ids do draw it (general scenes #19: up to 32 ids). Fixed: 2.5.21 is shipped.
FLOOR_2_5_21 = frozenset({
    "aurora-cabin", "christmas-eve", "christmas-market", "deepavali-doorstep", "firefly-jar",
    "first-lamp", "gingerbread-kitchen", "knock-twice", "lantern-alley", "last-tram-home",
    "rooftop-sleigh", "santas-workshop", "village-night",
    "caught", "cosy-windows", "dead-honest", "divine-blessings", "ghost-says", "gleany-naughty",
    "half-of-this", "halloween", "halloween-night", "happy-deepavali", "ho-ho-oops",
    "just-lurking", "knitted-friends", "kolam-lights", "lakshmi", "little-diya", "low-light",
    "mayil", "merry-bright", "midnight-replies", "moth-lights", "oyen-kampung", "reactions",
    "say-it", "sir-crow", "sweet-season", "velvet-tartan",
})

# The old list's pictures, by tier (general scenes plan §6a). catalogue.json only:
# catalogue-2.json and every phone on 2.5.22 or later keep the pictures they have.
OLD_FLOOR_THUMB = (64, 40)        # an id in FLOOR_2_5_21: 2.5.21 never draws it
OLD_PACK_THUMB = (INLINE_MAX, 60)  # a pack card shows its own sticker; this is the fallback
OLD_TEMPLATE_THUMB = (112, 60)    # a Dayleaf tile, a third of the sheet wide
# A scene outside FLOOR_2_5_21 keeps INLINE_MAX at INLINE_QUALITY: it is the card 2.5.21 draws.
OLD_LIST_TIERS = True


def old_tier(item: dict):
    """(longest side, WebP quality) of [item]'s picture in catalogue.json, or None to keep the
    picture catalogue-2.json's build gave it."""
    if not OLD_LIST_TIERS:
        return None
    if item["id"] in FLOOR_2_5_21:
        return OLD_FLOOR_THUMB
    return {"pack": OLD_PACK_THUMB, "template": OLD_TEMPLATE_THUMB}.get(item["kind"])


# A mirror of Peel 2.5.21's reader (Catalogue.parse() and item(), PackDownloader.nameOf() and
# MAX_CATALOGUE_BYTES at v2.5.21), run over the built catalogue.json before it is written. Only
# the rules that keep or drop an item are copied; it is as strict as the app or stricter.
_PEEL_HOSTS = {"peel.refineco.app"}
_KIND_EXT = {"pack": ".peel", "scene": ".chill", "template": ".webp"}
_CATALOGUE_TYPES = (".peel", ".chill", ".webp")
_DIRS = ("/packs/", "/scenes/", "/dayleaf/")
_APP_MAX_THUMB_CHARS = 64 * 1024   # Catalogue.MAX_THUMB_CHARS at 2.5.21; over it, dropped


def _clean(raw, limit: int):
    """Catalogue.clean: controls and bidi marks out, trimmed, cut to [limit], None if empty."""
    if not isinstance(raw, str):
        return None
    text = "".join(c for c in raw if not (
        ord(c) <= 0x1F or 0x7F <= ord(c) <= 0x9F or 0x200E <= ord(c) <= 0x200F
        or 0x202A <= ord(c) <= 0x202E or 0x2066 <= ord(c) <= 0x2069)).strip()
    return text[:limit] or None


def _name_of(link: str):
    """PackDownloader.nameOf with the catalogue's types."""
    from urllib.parse import urlsplit
    try:
        u = urlsplit(link)
        port = u.port
    except ValueError:
        return None
    if u.scheme.lower() != "https" or (u.hostname or "").lower() not in _PEEL_HOSTS:
        return None
    if u.username is not None or u.password is not None or port is not None:
        return None
    name = u.path.rsplit("/", 1)[-1]
    if not name or len(name) > 64:
        return None
    if any(not (c.isalnum() or c in "._-") for c in name) or name.startswith(".") or ".." in name:
        return None
    return name if name.endswith(_CATALOGUE_TYPES) else None


def _item_2_5_21(o):
    """Catalogue.item: the id, or None where 2.5.21 drops the entry."""
    if not isinstance(o, dict):
        return None
    for key in ("id", "kind", "file", "title", "size"):   # getString: missing throws
        if not isinstance(o.get(key), str):
            return None
    item_id = o["id"].strip()
    if not item_id or len(item_id) > 200 or o["kind"] not in _KIND_EXT:
        return None
    file = o["file"]
    if _name_of(file) is None or not any(d in file for d in _DIRS):
        return None
    if not file.endswith(_KIND_EXT[o["kind"]]):
        return None
    thumb = o.get("thumb", "")
    if not isinstance(thumb, str) or len(thumb) > _APP_MAX_THUMB_CHARS:
        return None
    if _clean(o["title"], 80) is None or _clean(o["size"], 200) is None:
        return None
    return item_id


def parse_2_5_21(text: str):
    """The ids Peel 2.5.21 keeps from [text], in order, or None where it refuses the whole file."""
    if len(text.encode("utf-8")) > MAX_BYTES:
        return None
    try:
        root = json.loads(text)
        if root.get("v", 1) > 1:
            return None
        array = root["items"]
        if not isinstance(array, list):
            return None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    out, seen = [], set()
    for o in array[:MAX_ITEMS]:
        item_id = _item_2_5_21(o)
        if item_id is not None and item_id not in seen:
            seen.add(item_id)
            out.append(item_id)
    return out


def read_as_2_5_21(text: str, intended: list[str]) -> str:
    """[text] unchanged if Peel 2.5.21 keeps exactly [intended], in order; otherwise refuse."""
    got = parse_2_5_21(text)
    if got is None:
        raise SystemExit("catalogue.json: Peel 2.5.21 would refuse the whole list. Nothing written.")
    if got != intended:
        lost = [i for i in intended if i not in got]
        raise SystemExit(f"catalogue.json: Peel 2.5.21 would drop {', '.join(lost) or 'none'} "
                         f"(keeps {len(got)} of {len(intended)}). Nothing written.")
    return text


# Bumped only when the shape changes in a way an older Peel could not read. A build in the wild
# reads whatever it shipped with, so this is really a note to the next person.
VERSION = 1


def human(n: int) -> str:
    """The same size the web page shows, so the two never disagree in front of a user."""
    kb = n / 1024
    return f"{kb/1024:.1f} MB" if kb >= 1024 else f"{kb:.0f} KB"


def inline_thumb(path: pathlib.Path, inner: str, alpha: bool, size: int = INLINE_MAX,
                 quality: int = INLINE_QUALITY) -> str:
    """The item's own picture, small enough to travel inside the list."""
    with zipfile.ZipFile(path) as z:
        im = Image.open(io.BytesIO(z.read(inner)))
        im.thumbnail((size, size), Image.LANCZOS)
        buf = io.BytesIO()
        im.convert("RGBA" if alpha else "RGB").save(
            buf, "WEBP", quality=quality, method=6)
    return base64.b64encode(buf.getvalue()).decode("ascii")


# A More fun card is drawn half a phone wide and tall, and the bundled floor gives the older
# scenes a 236x420 picture for it. A scene known only from the list came in at INLINE_MAX and
# looked blurry beside them (Yow, festival #362), so catalogue-2.json, read by 2.5.22 and later,
# carries scene pictures at this size. catalogue.json stays at INLINE_MAX: it has 512 KB to fit.
SCENE_INLINE_MAX_2 = 420

# Catalogue.MAX_THUMB_CHARS in 2.5.22: an item whose thumb string is longer than this is
# dropped from the list whole. The app measures base64 characters, so this does too.
MAX_THUMB_CHARS = 64 * 1024


def thumb_fits(item_id: str, thumb: str) -> str:
    """[thumb] unchanged, or refuse the build: the app would silently drop the item. Refused
    at the limit itself as well as past it, so nothing ships with no room at all."""
    if len(thumb) >= MAX_THUMB_CHARS:
        raise SystemExit(f"{item_id}: thumb is {len(thumb)} base64 characters; Peel drops any "
                         f"item over {MAX_THUMB_CHARS}")
    return thumb


# A template tile is a third of the sheet's width, not half a phone like a More fun card, so
# it needs less picture than INLINE_MAX. Forty of them at 192 px put the list at 441 KB
# against the 512 KB the app accepts, which is too little room for the next pack; at 132 px
# they are legible at the size they are actually drawn and the list has somewhere to grow.
TEMPLATE_INLINE_MAX = 132


def inline_picture(path: pathlib.Path, size: int = TEMPLATE_INLINE_MAX,
                   quality: int = INLINE_QUALITY) -> str:
    """Like [inline_thumb], for a picture that is a file rather than an archive member."""
    im = Image.open(path)
    im.thumbnail((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "WEBP", quality=quality, method=6)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def pack_entry(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as z:
        raw = z.read("manifest.json")
        manifest = json.loads(raw)
    return {
        "id": path.stem,
        "kind": "pack",
        "title": manifest["name"],
        "pieces": len(manifest.get("stickers", [])),
        "animated": bool(manifest.get("animated", False)),
        "bytes": path.stat().st_size,
        "size": human(path.stat().st_size),
        "file": f"{BASE}/{path.relative_to(SITE).as_posix()}",
        "thumb": f"catalogue/{path.stem}.png",
        # Packs carry a fingerprint for the same reason scenes do, now that a pack can be sold:
        # the grid has to be able to say the price before the download rather than after it.
        # The app decides free or paid from this through FreeContent, never from what this file
        # claims — and a pack whose entry carries no fingerprint says nothing about price at
        # all, which is why this is not optional for a pack that is published.
        "manifestSha256": hashlib.sha256(raw).hexdigest(),
    }


def scene_entry(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as z:
        raw = z.read("scene.json")
        scene = json.loads(raw)
    return {
        "id": scene["id"],
        "kind": "scene",
        "title": scene["name"],
        "pieces": len(scene.get("stickers", [])),
        "animated": False,
        "bytes": path.stat().st_size,
        "size": human(path.stat().st_size),
        "file": f"{BASE}/scenes/{path.name}",
        "thumb": f"catalogue/{scene['id']}.jpg",
        # The app decides free from this, through FreeContent.sceneIsFree, rather than the
        # catalogue asserting it. One source of truth, and the gate still fails closed: a scene
        # this file calls free that FreeContent does not know is simply paid.
        "manifestSha256": hashlib.sha256(raw).hexdigest(),
    }


# What each ready-made page is called in the app.
#
# Written here rather than derived from the file name, because the file name is an id and a
# title is English somebody reads: "cat-donut-bed" is not a name for anything. These are not
# translated — the same is true of every pack title the catalogue carries, since the list is
# one file served to every language. The twelve bundled templates DO have translated names,
# because those are string resources in the app.
#
# A template with no title here stops the build rather than shipping as its own slug.
TEMPLATE_TITLES = {
    "alarm-clock": "Busy day",
    "autumn": "Autumn",
    "beach": "Beach",
    "books-lamp": "Reading",
    "bubble-tea": "Bubble tea",
    "burger": "Something good",
    "bus": "On the way",
    "cake-slice": "Cake",
    "camper-van": "Road trip",
    "cat-donut-bed": "Nap",
    "chocolate-box": "Date night",
    "christmas-fairy-lights": "Fairy lights",
    "christmas-gingerbread": "Gingerbread house",
    "christmas-santa": "Father Christmas",
    "christmas-tropical": "Christmas in the heat",
    "cupcake": "Baking day",
    "durian": "Fruit season",
    "family-day": "Family day",
    "graduation": "Graduation",
    "hills-trails": "Hills and trails",
    "laptop": "At the desk",
    "lazy-weekend": "Lazy weekend",
    "love-notes": "Love notes",
    "making-things": "Making things",
    "music": "Music",
    "new-baby": "New baby",
    "new-home": "New home",
    "new-year": "New year",
    "night-market": "Night market",
    "noodle-bowl": "Dinner at home",
    "open-house": "Open house",
    "raincoat-duck": "Monsoon",
    "shiba": "Dog day",
    "spring": "Spring",
    "tea-time": "Tea time",
    "thank-you": "Thank you",
    "travel": "Travel",
    "two-bears": "Friends",
    "wedding": "Wedding",
    "winged-envelope": "Miss you",
}

def template_entry(path: pathlib.Path) -> dict:
    """One ready-made Dayleaf page. No fingerprint: the app reads a template as free."""
    name = path.stem
    title = TEMPLATE_TITLES.get(name)
    if title is None:
        raise SystemExit(f"{name}: add a title to TEMPLATE_TITLES before publishing it")
    size = path.stat().st_size
    # The app fetches a template through PackDownloader.fetchImage, which refuses anything
    # over MAX_IMAGE_BYTES. Caught here, where it is a re-encode, rather than on a phone,
    # where it is a tap that does nothing.
    if size > 256 * 1024:
        raise SystemExit(f"{name}: {size // 1024} KB is over the 256 KB the app will fetch")
    return {
        "id": name,
        "kind": "template",
        "title": title,
        "pieces": 0,
        "animated": False,
        "bytes": size,
        "size": human(size),
        "file": f"{BASE}/dayleaf/{path.name}",
    }


# Moving parts for a downloadable template, written by export_site_fixtures.py in the
# peel-stickers repo. `file` stays the whole picture, because that is what every older build
# fetches; `plate` is the same picture with the moving pieces painted out, and the app reads it
# only together with the layers that fill those holes. Builds before moving pieces ignore both
# fields, so this needs no `needs` bump.
TEMPLATE_FX_DIR = TEMPLATES_DIR / "fx"
# PackDownloader.nameOf: at most 64 characters of letters, digits, '.', '_' and '-', no '..'.
# RemoteTemplateFixtures.SAFE_ID: the app keys a template's saved layers by its id.
TEMPLATE_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
FIXTURE_NAME = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,58}\.webp")
FIXTURE_KEYS = ("pivotX", "pivotY", "sway", "bob", "breathe", "drift", "flicker", "additive")


def template_motion(name: str) -> dict:
    d = TEMPLATE_FX_DIR / name
    spec_file = d / "fixtures.json"
    if not spec_file.is_file():
        return {}
    spec = json.loads(spec_file.read_text())
    files = [spec["plate"]] + [f["file"] for f in spec["fixtures"]]
    # The app takes these all or nothing (Catalogue.motionOf): one name or number it refuses
    # and the whole template is offered still. So the build refuses first, here, loudly.
    if not TEMPLATE_ID.fullmatch(name):
        raise SystemExit(f"{name}: a moving template's id must match {TEMPLATE_ID.pattern}")
    for f in files:
        if not FIXTURE_NAME.fullmatch(f) or ".." in f:
            raise SystemExit(f"{name}/{f}: the app only fetches names like {FIXTURE_NAME.pattern}")
    for f in spec["fixtures"]:
        for k in ("pivotX", "pivotY", "sway", "bob", "breathe", "drift", "flicker"):
            v = f.get(k, 0)
            if not (isinstance(v, (int, float)) and 0 <= v <= 1):
                raise SystemExit(f"{name}/{f['file']}: {k}={v!r} is outside 0..1, which the app clamps")
    for f in files:
        size = (d / f).stat().st_size
        if size > 256 * 1024:
            raise SystemExit(f"{name}/{f}: {size // 1024} KB is over the 256 KB the app will fetch")
    lights = sum(1 for f in spec["fixtures"] if f.get("additive"))
    if lights > 3 or len(spec["fixtures"]) - lights > 3:
        raise SystemExit(f"{name}: the app reads at most three lights and three pieces")
    url = f"{BASE}/dayleaf/fx/{name}"
    return {
        "plate": f"{url}/{spec['plate']}",
        "fixtures": [
            {"file": f"{url}/{f['file']}", **{k: f[k] for k in FIXTURE_KEYS if k in f}}
            for f in spec["fixtures"]
        ],
    }


# A grid cell is never wider than half a phone, so anything past this is bytes in the APK that
# nobody can see. The scene thumbnails inside the archives are full board pictures — one was
# 105 KB on its own.
THUMB_MAX = 420

# One picture per sticker, for the sheet that opens under a pack's card in the app. 128 px
# because a sheet tile is about 48 dp, which is 144 px on a 3x display, and the sheet shows every
# sticker at once: at 128 px the whole catalogue is under a megabyte of APK, and at 256 px it
# would be four times that for a tile nobody can look at closely.
#
# Not on the site and not in catalogue.json. The app derives the paths from the directory
# (CatalogueStore.previews), so a pack published after a release simply has no pictures in that
# release and its card offers the download instead -- rather than this travelling in the fetched
# list, where the merge would drop it and the parser would have to cap it.
PREVIEW_MAX = 128
PREVIEW_QUALITY = 80


# An animated pack's first tiles move in the sheet, so its preview is an animated WebP rather than
# frame 0: a locked pack is judged from this sheet and nothing else, and a row of still pictures
# sold motion as something less than it is. Every second frame is kept (a 20-frame sticker plays as
# 10 at 5 fps), which is what keeps a tile near 30 KB at 128 px; the full-rate frames would be double
# for a movement nobody studies at 48 dp. Raise PREVIEW_FRAME_STEP's cost deliberately: the tiles
# ship in the APK and on the site, once per animated pack.
#
# PLAY_TILES mirrors MAX_PLAYING in StickerSheet.kt: the app plays only the first twelve tiles of a
# sheet, so a longer pack's later tiles are written still. Keep the two numbers equal.
PLAY_TILES = 12
PREVIEW_FRAME_STEP = 2
PREVIEW_ANIM_QUALITIES = (40, 32, 26, 20)
PREVIEW_ANIM_MAX_BYTES = 40 * 1024


def animated_preview(im: Image.Image, target: pathlib.Path) -> bool:
    """Write [im] as an animated tile; False when it is a single frame, so the caller writes a still."""
    frames = getattr(im, "n_frames", 1)
    if frames < 2:
        return False
    ms = (im.info.get("duration") or 100) * PREVIEW_FRAME_STEP
    tiles = []
    for i in range(0, frames, PREVIEW_FRAME_STEP):
        im.seek(i)
        f = im.convert("RGBA")
        f.thumbnail((PREVIEW_MAX, PREVIEW_MAX), Image.LANCZOS)
        tiles.append(f)
    data = b""
    for q in PREVIEW_ANIM_QUALITIES:
        buf = io.BytesIO()
        tiles[0].save(buf, "WEBP", save_all=True, append_images=tiles[1:], duration=ms, loop=0,
                      background=(255, 255, 255, 255), quality=q, alpha_quality=q, method=6)
        data = buf.getvalue()
        if len(data) <= PREVIEW_ANIM_MAX_BYTES:
            break
    target.write_bytes(data)
    return True


def previews_of(path: pathlib.Path, files: list[str], out: pathlib.Path) -> int:
    """Every sticker in the archive, scaled to a sheet tile. Returns the bytes written."""
    out.mkdir(parents=True, exist_ok=True)
    for stale in out.glob("*.webp"):
        stale.unlink()
    written = 0
    with zipfile.ZipFile(path) as z:
        for n, inner in enumerate(files, start=1):
            im = Image.open(io.BytesIO(z.read(inner)))
            target = out / f"{n:02d}.webp"
            # The tiles that play are animated files. Every other tile is frame 0, the frame
            # WhatsApp rests on and the one the app shows when it is not playing (reduced motion,
            # API < 28), so a still pack and the tail of a long animated one are unchanged.
            if n > PLAY_TILES or not animated_preview(im, target):
                im.seek(0)
                im = im.convert("RGBA")
                im.thumbnail((PREVIEW_MAX, PREVIEW_MAX), Image.LANCZOS)
                im.save(target, "WEBP", quality=PREVIEW_QUALITY, method=6)
            written += target.stat().st_size
    return written


def thumb_of(path: pathlib.Path, inner: str, out: pathlib.Path) -> None:
    """The item's own picture, taken straight out of its archive and scaled to the grid."""
    with zipfile.ZipFile(path) as z, z.open(inner) as src:
        im = Image.open(io.BytesIO(src.read()))
        im.thumbnail((THUMB_MAX, THUMB_MAX), Image.LANCZOS)
        if out.suffix == ".jpg":
            im.convert("RGB").save(out, "JPEG", quality=82, optimize=True)
        else:
            # Trays are cut-outs; flattening one would put a white box behind the sticker.
            im.save(out, "PNG", optimize=True)


def main() -> None:
    THUMBS.mkdir(parents=True, exist_ok=True)
    items = []

    preview_bytes = 0
    # Free packs sit in packs/; a paid one sits in its VAULT directory under it. Sorted by id so
    # the order is the one sorting packs/<name> gave before, so moving a pack cannot reorder the grid.
    pack_files = sorted(
        list(PACKS_DIR.glob("*.peel")) + list(PACKS_DIR.glob("*/*.peel")),
        key=lambda f: f.name,
    )
    sources = {f.stem: f for f in pack_files}
    # The one check that keeps a paid pack off the guessable path. Without it, rebuilding a paid
    # pack straight into packs/ would quietly publish it at packs/<id>.peel again.
    for pack_id, token in VAULT.items():
        found = sources.get(pack_id)
        if found is not None and found.parent.name != token:
            raise SystemExit(
                f"{pack_id} is a paid pack: move it to packs/{token}/ before publishing")
    # Packs only. A scene is sold by being named in PAID_IDS and nothing else: the .chill files
    # sit in scenes/ under their own names, there is no unguessable directory for them, and the
    # gate that holds for a scene is in Peel at import.
    for pack_id in (PAID_IDS & set(sources)) - set(VAULT):
        raise SystemExit(f"{pack_id} is sold but has no VAULT directory")
    for p in pack_files:
        entry = pack_entry(p)
        thumb_of(p, "tray.png", THUMBS / f"{entry['id']}.png")
        with zipfile.ZipFile(p) as z:
            stickers = [s["file"] for s in json.loads(z.read("manifest.json")).get("stickers", [])]
        preview_bytes += previews_of(p, stickers, PREVIEWS / entry["id"])
        # Published as well as bundled. Named from the archive, like the bundled ones, so the
        # two sets cannot drift apart.
        site_dir = SITE_PREVIEWS / entry["id"] / "previews"
        preview_bytes += previews_of(p, stickers, site_dir)
        entry["previews"] = [
            f"{PREVIEW_BASE}/{entry['id']}/previews/{f.name}" for f in sorted(site_dir.glob("*.webp"))
        ]
        items.append(entry)

    for p in sorted(SCENES_DIR.glob("*.chill")):
        entry = scene_entry(p)
        with zipfile.ZipFile(p) as z:
            inner = json.loads(z.read("scene.json")).get("thumbnail", "thumb.jpg")
        thumb_of(p, inner, THUMBS / f"{entry['id']}.jpg")
        items.append(entry)

    # Written into the bundled floor as well as the overlay, since 2.5.3: the floor is what
    # the grid shows on first run and when the fetch fails, and a scene with no `paid` on it is
    # now read as free. Older builds read the field and already agree with it.
    for entry in items:
        if entry["id"] in PAID_IDS:
            entry["paid"] = True

    # Before anything is written: a new pack or scene missing from PAID_IDS would go out free.
    given_away = free_but_new(items)
    if given_away:
        raise SystemExit("Not in PAID_IDS, and no new pack or scene is free since 30 Nov 2026 "
                         "(Yow: \"no more free pack from now on\"): " + ", ".join(given_away))

    for entry in items:
        category = CATEGORY_BY_ID.get(entry["id"])
        if category:
            entry["category"] = category
        else:
            print(f"  note: {entry['id']} has no category, so Peel shows it under More")

    items.sort(key=lambda e: (
        CATEGORY_ORDER.index(e["category"]) if e.get("category") in CATEGORY_ORDER
        else len(CATEGORY_ORDER),
        SHELF_ORDER.index(e["id"]) if e["id"] in SHELF_ORDER else len(SHELF_ORDER),
    ))

    out = ASSETS / "catalogue.json"
    # The floor is parsed by the same reader, so it meets the same item count. It ships in the
    # APK rather than over the network, so the byte wall does not apply to it.
    floor_text = within_limits(out.name + " (bundled)", json.dumps(
        {"v": VERSION, "categories": CATEGORIES, "items": items}, indent=2, ensure_ascii=False) + "\n",
        max_items=MAX_ITEMS_2, max_bytes=1 << 62)
    print(f"{out}  ({len(items)} items)")
    for i in items:
        print(f"  {i['kind']:5} {i['id']:18} {i['pieces']:3} pieces  {i['size']:>8}")
    print(f"{PREVIEWS}  ({preview_bytes / 1024:.0f} KB of sheet pictures)")

    # The overlay. Same items, plus what the app cannot already have.
    overlay = []
    sharper = {}  # scene id -> its SCENE_INLINE_MAX_2 picture, for catalogue-2.json only
    older = {}    # id -> its tiered picture (old_tier), for catalogue.json only
    for entry in items:
        src = (sources[entry["id"]] if entry["kind"] == "pack"
               else SCENES_DIR / pathlib.Path(entry["file"]).name)
        inner = "tray.png" if entry["kind"] == "pack" else (
            json.loads(zipfile.ZipFile(src).read("scene.json")).get("thumbnail", "thumb.jpg"))
        item = {k: v for k, v in entry.items() if k != "thumb"}
        item["needs"] = NEEDS_BY_ID.get(entry["id"], NEEDS[entry["kind"]])
        if entry["id"] in PAID_IDS:
            item["paid"] = True
        item["thumb"] = thumb_fits(entry["id"], inline_thumb(src, inner, alpha=entry["kind"] == "pack"))
        overlay.append(item)
        if entry["kind"] == "scene":
            sharper[entry["id"]] = thumb_fits(
                entry["id"], inline_thumb(src, inner, alpha=False, size=SCENE_INLINE_MAX_2))
        tier = old_tier(item)
        if tier:
            older[entry["id"]] = thumb_fits(entry["id"], inline_thumb(
                src, inner, alpha=entry["kind"] == "pack", size=tier[0], quality=tier[1]))

    # Templates, overlay only. They carry their own picture inline like everything else here,
    # because fetching forty thumbnails one at a time would be forty sockets and would tell the
    # host who opened the Dayleaf shelf and how often. The twelve bundled ones are deliberately
    # absent: the app already has those and listing them would make it download a copy.
    bundled_templates = {
        "birthday", "good-night", "rainy-day", "sunny-day", "garden", "study",
        "latte", "cat", "kopitiam", "sprout", "lantern", "christmas-tree",
    }
    templates = 0
    for p in sorted(TEMPLATES_DIR.glob("*.webp")):
        if p.stem in bundled_templates:
            raise SystemExit(f"{p.stem} ships inside the app; remove site/dayleaf/{p.name}")
        entry = template_entry(p)
        entry["needs"] = NEEDS["template"]
        entry["thumb"] = thumb_fits(p.stem, inline_picture(p))
        entry.update(template_motion(p.stem))
        overlay.append(entry)
        tier = old_tier(entry)
        if tier:
            older[p.stem] = thumb_fits(p.stem, inline_picture(p, size=tier[0], quality=tier[1]))
        templates += 1
    if templates:
        print(f"  {templates} dayleaf templates")

    def dump(listed: list[dict]) -> str:
        return json.dumps({"v": VERSION, "categories": CATEGORIES, "items": listed}, ensure_ascii=False) + "\n"

    site_out = SITE / "catalogue.json"
    site_out_2 = SITE / "catalogue-2.json"
    # Copies, never the overlay's own dicts: catalogue-2.json is built from `overlay` below and
    # must come out byte for byte as it would with no old-list tiers at all.
    old_overlay = [dict(i, thumb=older[i["id"]]) if i["id"] in older else i for i in overlay]
    rest = resting()
    first, left_out = first_list(put_away(old_overlay, rest, old_list=True), dump)
    # Checked before any file is written, so a list that is too big leaves all three as they were.
    site_text = read_as_2_5_21(within_limits(site_out.name, dump(first)), [i["id"] for i in first])
    overlay_2 = [dict(i, thumb=sharper[i["id"]]) if i["id"] in sharper else i for i in overlay]
    overlay_2 = put_away(overlay_2, rest, old_list=False)
    site_text_2 = within_limits(site_out_2.name, dump(overlay_2), MAX_ITEMS_2, MAX_BYTES_2)

    out.write_text(floor_text)
    site_out.write_text(site_text)
    site_out_2.write_text(site_text_2)
    for path, listed, cap in ((site_out_2, overlay_2, MAX_BYTES_2), (site_out, first, MAX_BYTES)):
        size = path.stat().st_size
        print(f"\n{path}  ({len(listed)} items, {size / 1024:.0f} KB of {cap // 1024})")
    if rest:
        print(f"  {len(rest)} seasonal packs are resting (RESTING): " + ", ".join(sorted(rest)))
    if left_out:
        print(f"  catalogue.json leaves out {len(left_out)} for Peel 2.5.21 and older: "
              + ", ".join(i["id"] for i in left_out))


if __name__ == "__main__":
    main()
