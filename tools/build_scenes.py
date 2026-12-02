#!/usr/bin/env python3
"""Build the scene cards on scenes.html.

A scene is not a sheet. A sheet is stickers you peel off and send to someone; a scene is a
picture with its own stickers taken out of it, and the point is putting them back. So the card
does not borrow the peel interaction — it shows the empty board and lets you drop the pieces in.

Everything on the card comes out of the .chill itself: the board is the scene's own background,
the pieces are its own sticker files, and each piece is positioned from the `home` x/y/scale the
app would place it at. That is the same guarantee the sheets have — the page cannot show
something the file does not contain — and it is also a check, because a wrong home would be
visible on the page.

    python3 site/tools/build_scenes.py

No Chrome and no PNG render: the board picture is already in the archive.
"""

import html
import json
import pathlib
import re
import zipfile

from PIL import Image
from urllib.parse import quote

from build_sheets import in_peel_foot  # noqa: E402

SITE = pathlib.Path(__file__).resolve().parent.parent
SCENES_DIR = SITE / "scenes"

# Where the .chill files are authored. Copied in rather than read in place, so the site repo
# holds everything it serves.
SOURCE = pathlib.Path.home() / "Documents/refineco/projects/sticker-app/scenes"
# The nine Christmas scenes of 2 Dec 2026 were built into a staging folder, outside scenes/<id>/,
# and checked there (festival thread #339-#357). They are copied from it.
STAGED = pathlib.Path.home() / "Documents/refineco/projects/sticker-app/scenes-staging/xmas9"
STAGED_IDS = {
    "snowy-lighthouse", "cocoa-cafe", "toy-shop-after-hours", "north-pole-post-office", "christmas-morning",
    "beach-christmas", "sledding-hill", "reindeer-stable", "tree-farm-at-dusk",
}
# The general scenes, wave 1 (2 Dec 2026), built and checked in their own staging folder
# (general scenes thread #40, #42; Yow's yes #44).
STAGED_G20 = pathlib.Path.home() / "Documents/refineco/projects/sticker-app/scenes-staging/g20"
STAGED_G20_IDS = {
    "dragons-library",
    "cloud-whale-ferry",
    "wizards-kitchen",
    "capybara-hot-spring",
    "moon-bakery",
    "underwater-tea-party",
    "mushroom-village",
    "floating-island-harbour",
    "treehouse-town",
    "snail-caravan-market",
    # Wave 2 (general scenes thread #51, #53; Yow's yes #56).
    "rainy-night-noodle-stall",
    "bunny-burrow-dinner",
    "night-train-through-the-stars",
    "hedgehog-apple-harvest",
    "frog-pond-orchestra",
    "bee-honey-mill",
    "starlight-observatory",
    "cat-pirate-cove",
    "giant-flower-greenhouse",
    "paper-boat-canal-town",
}

# Flipped True on 14 Oct 2026, the day Peel 2.0.0 (versionCode 15) went live on Play with Chill
# and the URL importer. Before that the shipped Peel had no .chill type, so a download ended in
# a rejection toast and the cards went up without one. Someone still on 1.7.1 will see that old
# toast until they update, which full rollout shrinks by the day.
DOWNLOADS_LIVE = True

# Same deep link the sheets use, and since Peel 2.0.0 it carries the file's own URL so Peel
# fetches the scene itself instead of opening a file picker. See build_sheets.peel_import_link
# for the whole story; this is the same function, kept local because these two scripts share
# nothing else.
SITE_URL = "https://peel.refineco.app"


def peel_import_link(path):
    """The intent link that hands Peel the file at `path` on this site."""
    url = quote(f"{SITE_URL}/{path}", safe="")
    return (
        f"intent://import?url={url}#Intent;scheme=peel;package=my.refineco.peel;"
        "S.browser_fallback_url=https%3A%2F%2Fplay.google.com%2Fstore%2Fapps%2Fdetails"
        "%3Fid%3Dmy.refineco.peel;end"
    )

SCENES = [
    {
        "slug": "christmas-eve",
        "c1": "#7a1f1f", "c2": "#e8b13d",
        "sub": "13 pieces \u00b7 a Malaysian living room on Christmas Eve, waiting for its tree",
        "blurb": "The tree first, then the wreath and the stockings, then the presents, the "
                 "poinsettia and the cookies, then the cat in a Santa hat, and the lights last: "
                 "three candles, the paper star in the window and the star on top of the tree. "
                 "In Peel the lights glow, crickets sing outside and a music box plays.",
    },
    # Christmas 2026, six paid scenes (9 Nov): one living moment each, cut out of one picture.
    {
        "slug": "christmas-market",
        "c1": "#1d2b5c", "c2": "#f2b544",
        "sub": "17 pieces · a snowy market square at night, cocoa, chestnuts and a snowman half built",
        "blurb": "The houses and the big tree first, then the stalls and the carousel, then the people, and the robin, the lantern and the sleeping cat last. In Peel the tree and the lantern glow, the crowd murmurs and sleigh bells pass.",
        "paid": True,
    },
    {
        "slug": "aurora-cabin",
        "c1": "#0e2a3d", "c2": "#7be0b0",
        "sub": "20 pieces · a log cabin under the northern lights, and everyone looking up",
        "blurb": "The cabin first, then the family on the porch and in the snow, then the reindeer, the husky and the snowman, and the fox and the rabbits last. In Peel the wind blows soft and a fire crackles inside.",
        "paid": True,
    },
    {
        "slug": "santas-workshop",
        "c1": "#6b1f1f", "c2": "#f0c05a",
        "sub": "19 pieces · Santa's workshop on Christmas Eve, every elf at work",
        "blurb": "The wreath and the reindeer at the window first, then Santa and Mrs Claus, then the elves and the rocking horse, and the toys on the floor last. In Peel the fire crackles and a music box plays Jingle Bells.",
        "paid": True,
    },
    {
        "slug": "last-tram-home",
        "c1": "#1a2747", "c2": "#f0a35a",
        "sub": "20 pieces · an old street on Christmas Eve, the last tram and everyone going home",
        "blurb": "The windows and the wreaths first, then the tram and the shoppers, then the dog, the bicycle and the carol singers, and the couple under the umbrella last. In Peel the street is quiet and the tram bell rings.",
        "paid": True,
    },
    {
        "slug": "gingerbread-kitchen",
        "c1": "#7a2a1e", "c2": "#f2c27a",
        "sub": "20 pieces · a farmhouse kitchen, the whole family baking",
        "blurb": "The shelves and the kettle first, then grandma at the oven and dad with the dough, then the children and the cake, and the cat and the begging dog last. In Peel the kettle simmers and a music box plays.",
        "paid": True,
    },
    {
        "slug": "rooftop-sleigh",
        "c1": "#123a6b", "c2": "#f4d27a",
        "sub": "19 pieces · snowy rooftops under a full moon, the night Santa lands",
        "blurb": "The sleigh, the elf and the owl first, then Santa in the chimney and the reindeer, then the cat and the snowman, and the boy at the window and the presents last. In Peel the wind blows and sleigh bells ring.",
        "paid": True,
    },
    # Christmas 2026, nine more paid scenes (2 Dec, Yow #358).
    {"slug": "christmas-morning", "c1": "#51261b", "c2": "#c77d44",
     "sub": "17 pieces · a living room on Christmas morning, the presents half open",
     "blurb": "The tree, the stockings and the lamp first, then the bears and their gifts, then the puppy, the kitten and grandpa rabbit, and the tea and the yarn last. In Peel the tree and the lamp glow, the fire crackles and strings play We Wish You a Merry Christmas.",
     "paid": True},
    {"slug": "snowy-lighthouse", "c1": "#554252", "c2": "#eab3b1",
     "sub": "23 pieces · a lighthouse on a snowy shore at dusk, with a fox ringing its bell",
     "blurb": "The cat, the wreath, the puffins and the fox first, then the bell and the gift they hold, then the badger, and the snowman and the kettle last. In Peel the lantern glows, the waves roll in and a music box plays.",
     "paid": True},
    {"slug": "cocoa-cafe", "c1": "#43251d", "c2": "#c28349",
     "sub": "20 pieces · a café on a snowy night, where the bear is pouring cocoa",
     "blurb": "The bear behind the counter and the lanterns first, then the owl, the gramophone and the rabbit waiter, then the fox, the mice and the cat, and the cakes last. In Peel the lanterns and the tree glow while a piano plays over the fire.",
     "paid": True},
    {"slug": "beach-christmas", "c1": "#8e5b40", "c2": "#fdcd7a",
     "sub": "15 pieces · Christmas on the beach at sunset",
     "blurb": "The crab, the surfing dog and the monkey's umbrella first, then the buckets, the cat and the sandcastle, and the picnic and the sand snowman last. In Peel the lantern glows, gulls call over the waves and a ukulele plays.",
     "paid": True},
    {"slug": "toy-shop-after-hours", "c1": "#3d252b", "c2": "#aa6c42",
     "sub": "23 pieces · a toy shop after closing time, when the toys wake up",
     "blurb": "The kite, the lamps and the shelf bears first, then the jack-in-the-box and the nutcracker, then the train, and the bunny, the ballerina and the robot last. In Peel the lamps glow, a wind-up toy whirs and a music box plays.",
     "paid": True},
    {"slug": "sledding-hill", "c1": "#756b75", "c2": "#f9d3a6",
     "sub": "17 pieces · a snowy hill at sunset, with everyone on a sled",
     "blurb": "The sleds first, then the snowball and the reindeer, then the hedgehog and the mole, and the snowman and the campfire last. In Peel the lamppost and the campfire glow, footsteps crunch in the snow and a ukulele plays.",
     "paid": True},
    {"slug": "reindeer-stable", "c1": "#42271e", "c2": "#cd924f",
     "sub": "15 pieces · a barn on Christmas Eve, getting the sleigh ready",
     "blurb": "The lanterns, the fox and the eating reindeer first, then the hay, the cat and the rabbit, and the squirrels painting the sleigh last. In Peel the lanterns glow, the wind blows at the door and a piano plays.",
     "paid": True},
    {"slug": "tree-farm-at-dusk", "c1": "#444e55", "c2": "#f2dabe",
     "sub": "16 pieces · a tree farm at dusk, where a bear family carries their tree home",
     "blurb": "The cabin and the bench first, then the cocoa stand and the mice, then the bear family, and the fox, the badger and the rabbit last. In Peel the lamppost and the cabin windows glow, and strings play We Wish You a Merry Christmas over footsteps in the snow.",
     "paid": True},
    {"slug": "north-pole-post-office", "c1": "#451a16", "c2": "#b96b3b",
     "sub": "21 pieces · the post office at the North Pole, sorting every letter",
     "blurb": "The clock, the lamps and the owl first, then the polar bear stamping parcels, then the seal and the stove, and the sacks of post last. In Peel the lamps and the stove glow, sleigh bells pass and a piano plays.",
     "paid": True},
    # The general scenes, wave 1: ten paid year-round scenes (2 Dec, Yow, general scenes #44).
    {"slug": "dragons-library", "c1": "#1f2347", "c2": "#e7a64a",
     "sub": "23 pieces · a round library at night, where a dragon fetches books from the high shelves",
     "blurb": "The dragon, the owl and the teapot first, then the candles and the mouse with her book, then the fox and the sleepy cat, and the coloured lanterns last. In Peel the lanterns sway and glow, the fire crackles and a music box plays Chopin.",
     "paid": True},
    {"slug": "cloud-whale-ferry", "c1": "#e9b7b0", "c2": "#7aa6c8",
     "sub": "18 pieces · a cottage riding on a whale through the clouds",
     "blurb": "The rabbits on the balcony, the fox in his cap and the travellers first, then the bear's picnic and the otter fishing, and the birds and the balloon last. In Peel the lighthouse blinks, the fish swings on its line, the wind blows and a piano plays Satie.",
     "paid": True},
    {"slug": "wizards-kitchen", "c1": "#3a2f2a", "c2": "#e59a3b",
     "sub": "21 pieces · a stone kitchen at night, where an owl in a wizard's hat stirs the soup",
     "blurb": "The owl at the cauldron, the cat and the raccoon at the sink first, then the pots and the frog on his stool, and the teapot and the drying herbs last. In Peel the cauldron fire flickers, a kettle bubbles and strings play Tchaikovsky's At the Fireside.",
     "paid": True},
    {"slug": "capybara-hot-spring", "c1": "#9fb6c4", "c2": "#e48a3a",
     "sub": "19 pieces · a hot spring in the snow, where two capybaras soak",
     "blurb": "The capybaras, the monkey and the fox with his book first, then the rabbit with her tea and the duck, and the paper lanterns last. In Peel the lanterns sway and glow, the stream runs and a koto plays.",
     "paid": True},
    {"slug": "moon-bakery", "c1": "#1d2a52", "c2": "#f1d27a",
     "sub": "22 pieces · a bakery on the crescent moon, baking above the clouds",
     "blurb": "The rabbit at the oven, the bear and the fox on the ladder first, then the cat rolling dough and the sheep with its cookies, and the stars last. In Peel the stars twinkle on their strings, the oven crackles and a music box plays Clair de Lune.",
     "paid": True},
    {"slug": "underwater-tea-party", "c1": "#2b6f7a", "c2": "#f2c98a",
     "sub": "22 pieces · a tea party on the sea floor, poured by an octopus",
     "blurb": "The turtle with the cake, the starfish and the treasure first, then the octopus pouring tea, and the jellyfish and the whale last. In Peel the jellyfish bob and glow, the anglerfish's light blinks and Saint-Saëns' Aquarium plays under the water.",
     "paid": True},
    {"slug": "mushroom-village", "c1": "#3b2a5a", "c2": "#e0c24a",
     "sub": "18 pieces · a mushroom village out under the fireflies, with a frog selling berries",
     "blurb": "The frog's stall, the dancing rabbits and the hedgehog first, then the baker mouse and the beetle's cart, and the bee and the path lanterns last. In Peel fireflies drift, crickets sing and a music box plays Debussy.",
     "paid": True},
    {"slug": "floating-island-harbour", "c1": "#e9a7a0", "c2": "#f2c46b",
     "sub": "16 pieces · a harbour in the clouds at sunset, loading up for the sky islands",
     "blurb": "The fox and the bear with their crate first, then the rabbit at the wheel and the lanterns, then the airship and the cat in the rigging, and the pelican, the birds and the kite last. In Peel the airship floats, waves wash under the dock and strings play a barcarolle.",
     "paid": True},
    {"slug": "treehouse-town", "c1": "#4a3424", "c2": "#f0a848",
     "sub": "20 pieces · a town of treehouses at autumn dusk, as everyone comes home",
     "blurb": "The bear in his hammock, the bunnies on the swing and the fox first, then the squirrel and the washing line, and the mouse with her lantern last. In Peel the lanterns sway and glow, the village hums in the evening and a piano plays Autumn Song.",
     "paid": True},
    {"slug": "snail-caravan-market", "c1": "#2d3b25", "c2": "#e9b04c",
     "sub": "18 pieces · a forest market carried on the backs of two giant snails",
     "blurb": "The two snails, the hat stall and the tea table first, then the fox with his bread and the frog, then the cricket with his violin, and the lanterns and the bell last. In Peel fireflies drift, crickets sing and a music box plays old guitar pieces by Coste.",
     "paid": True},
    # The general scenes, wave 2: ten more paid year-round scenes (2 Dec, Yow, general scenes #56).
    {"slug": "rainy-night-noodle-stall", "c1": "#2b3550", "c2": "#f0b35a",
     "sub": "19 pieces · a noodle stall in the rain, where a tiger cooks for the whole street",
     "blurb": "The tiger at the wok, the cat and the dog with his noodles first, then the owl, the mice and the soup, then the bicycle and the duck in the puddle, and the paper lanterns last. In Peel rain falls, the lanterns sway and glow, and a piano plays Chopin's Raindrop Prelude.",
     "paid": True},
    {"slug": "bunny-burrow-dinner", "c1": "#4a2e1e", "c2": "#f2b45c",
     "sub": "20 pieces · a rabbit family's dinner in their burrow, three generations at one table",
     "blurb": "Grandpa, the parents and the little ones first, then the bunnies with the eggs and the carrots, then the candles and the jug, and the sleeping cat last. In Peel the candles flicker, the fire crackles and a piano plays Pachelbel's Canon.",
     "paid": True},
    {"slug": "night-train-through-the-stars", "c1": "#1b2a5e", "c2": "#f2c86a",
     "sub": "18 pieces · a steam train running through the stars, with passengers on the roof",
     "blurb": "The bear in the cab, the coal and the sleepy sheep first, then the fox with his suitcase and the cat on the roof, and the planets last. In Peel the planets float, the train rattles along and a piano plays Mozart's variations on Twinkle, Twinkle.",
     "paid": True},
    {"slug": "hedgehog-apple-harvest", "c1": "#5a3a1c", "c2": "#f0a24a",
     "sub": "17 pieces · an apple orchard at sunset, picking, pressing and baking",
     "blurb": "The mouse in the wheelbarrow, the hedgehog on the ladder and the squirrel first, then the fox and the badger at the cider press, and the apple pie and the lanterns last. In Peel the lanterns sway and glow, and strings play August from The Seasons.",
     "paid": True},
    {"slug": "frog-pond-orchestra", "c1": "#1d3550", "c2": "#e8d27a",
     "sub": "23 pieces · a frog band playing on the lily pads under the full moon",
     "blurb": "The conductor and his band first, then the turtle, the duck and the boats, then the four mice on the log, and the lanterns last. In Peel fireflies drift, the pond chirps and strings play Mozart's Eine kleine Nachtmusik.",
     "paid": True},
    {"slug": "bee-honey-mill", "c1": "#6b4a22", "c2": "#f3c24f",
     "sub": "20 pieces · a mill by a stream on a golden afternoon, bottling honey",
     "blurb": "The bear and the rabbit on the deck and the jars first, then the honey pot, the beehive and the squirrel, then the badger at the honey pot, and the bees and the lanterns last. In Peel the bees hover, the stream runs and strings play Song of the Lark.",
     "paid": True},
    {"slug": "starlight-observatory", "c1": "#1a2348", "c2": "#f2cf7a",
     "sub": "15 pieces · an observatory on a snowy peak, everyone looking up at the stars",
     "blurb": "The owl at the telescope, the raccoon and the cat, the fox and the bear first, then the globe, the orrery and the lantern, and the kite and the robin last. In Peel the globe and the lantern glow, the wind blows and a music box plays Bach's Air.",
     "paid": True},
    {"slug": "cat-pirate-cove", "c1": "#d9905a", "c2": "#3f8f9a",
     "sub": "16 pieces · a cove at sunset where pirate cats have found the treasure",
     "blurb": "The captain with his chest, the cats with the barrel and the dog in the boat first, then the ship and the lookout in the crow's nest, and the cannon and the lanterns last. In Peel the ship rocks, waves break, gulls call and piano and strings play Spanish Ladies.",
     "paid": True},
    {"slug": "giant-flower-greenhouse", "c1": "#1f3a40", "c2": "#f0a0b0",
     "sub": "23 pieces · a greenhouse at night, full of flowers taller than the gardeners",
     "blurb": "The frog, the mouse with the watering can and the mole first, then the rabbit, the hoses and the seed tub, then the giant flowers, and the little lanterns last. In Peel the lanterns glow, crickets sing and strings play April from The Seasons.",
     "paid": True},
    {"slug": "paper-boat-canal-town", "c1": "#7a6a8a", "c2": "#f2c07a",
     "sub": "22 pieces · a canal town at dusk, where everyone gets about by boat",
     "blurb": "The gondola, the otters and the frog in his paper boat first, then the duck, the swan and the flower boat, then the fox on the path, and the washing, the dog and the bell last. In Peel the swan bobs, the town hums and a gentle folk waltz plays.",
     "paid": True},
    {
        "slug": "first-lamp",
        "c1": "#5d7a4a", "c2": "#e8a33d",
        "sub": "26 pieces \u00b7 a family hall at dusk on Deepavali, swept and waiting for its lamps",
        "blurb": "The floor and the furniture first, then the walls, then what hangs over the "
                 "door, then the open-house spread, and the lamps last of all. In Peel the "
                 "flames glow and breathe, the kandil swings, and the room lights up as the "
                 "last chapter goes down.",
    },
    {
        "slug": "deepavali-doorstep",
        "c1": "#0f4c5c", "c2": "#ffb703",
        "sub": "28 pieces \u00b7 a doorstep on the night of Deepavali, from the wall garlands to the lamps and the kolam",
        "blurb": "The wall first \u2014 the garlands, the lanterns and the paintings \u2014 then the "
                 "lamps and flowers on the steps, then the kolam on the ground, and the fireworks "
                 "and the moon last. In Peel the lamps glow and a temple bell rings.",
        "paid": True,
    },
    {
        "slug": "village-night",
        "c1": "#2b2d6e", "c2": "#f0a868",
        "sub": "37 pieces · a valley after dark, seven cottages and a stream",
        "blurb": "The furthest things first — the clouds, the mountains, the forest — then the "
                 "village, then the stones, then the flowers and the butterflies. The picture "
                 "comes back in the order it was painted.",
    },
    {
        "slug": "lantern-alley",
        "c1": "#5b2c6f", "c2": "#ffb347",
        "sub": "20 pieces · a wet alley, paper lanterns and the light on the ground",
        "blurb": "Five chapters, far to near: the end of the alley, then the walls, then what "
                 "hangs over the street, then what stands on it, and the sleeping cat last. "
                 "Rain falls while you work, and the puddles catch whatever you have lit.",
        "after": "Also built into Peel. This file is for sharing it with someone who has not "
                 "installed the app yet.",
    },
    {
        "slug": "knock-twice",
        "c1": "#1b2340", "c2": "#f5a623",
        "sub": "40 pieces · a dark cottage, and everything you hang on it",
        "blurb": "The only scene that is not about putting something back. The house is "
                 "painted undressed and stays that way for eleven months of the year; "
                 "Halloween is what you build on it. Forty pieces, from the pumpkins on the "
                 "path to the witch crossing the moon.",
        # The first scene behind the unlock. The card has to say so before the download
        # button, not after it: a file that downloads and then will not open is the worst
        # possible way to learn the price.
        "paid": True,
    },
    {
        "slug": "firefly-jar",
        "c1": "#1f4037", "c2": "#4fc9a0",
        "sub": "14 pieces · a jar on a porch rail and the garden it lights",
        "blurb": "The smallest of the three, and the one to start with. Every firefly you put "
                 "back starts drifting on its own.",
    },
]

# From 9 November 2026 the page opens on Christmas Eve (free), then the year-round scenes; the
# Halloween and Deepavali scenes, both behind us, go last.
# From 2 Dec 2026 the nine new Christmas scenes follow Christmas Eve, in Design's Christmas order.
SCENE_ORDER = ["christmas-eve", "christmas-morning", "snowy-lighthouse", "cocoa-cafe", "beach-christmas",
               "toy-shop-after-hours", "sledding-hill", "reindeer-stable", "tree-farm-at-dusk",
               "north-pole-post-office", "christmas-market", "aurora-cabin", "santas-workshop", "last-tram-home",
               "gingerbread-kitchen", "rooftop-sleigh",
               # From 2 Dec 2026 the general scenes, wave 1, follow the Christmas scenes in Design's
               # year-round order (general scenes plan §6).
               "dragons-library", "cloud-whale-ferry", "wizards-kitchen", "capybara-hot-spring", "moon-bakery",
               "underwater-tea-party", "mushroom-village", "floating-island-harbour", "treehouse-town", "snail-caravan-market",
               # Wave 2 follows, in Design's order.
               "rainy-night-noodle-stall", "bunny-burrow-dinner", "night-train-through-the-stars", "hedgehog-apple-harvest", "frog-pond-orchestra",
               "bee-honey-mill", "starlight-observatory", "cat-pirate-cove", "giant-flower-greenhouse", "paper-boat-canal-town",
               "village-night", "lantern-alley", "firefly-jar", "knock-twice",
               "first-lamp", "deepavali-doorstep"]
SCENES.sort(key=lambda s: SCENE_ORDER.index(s["slug"]) if s["slug"] in SCENE_ORDER else len(SCENE_ORDER))

SECTION_INTRO = "Tap a piece to put it back, or press <strong>Fill it in</strong>."

# A scene whose stickers carry no `home` is not a puzzle: nothing has a place to go back to, so
# the card shows the picture and the stickers and says so, rather than faking a fill.
def is_puzzle(manifest):
    return all(s.get("home") for s in manifest["stickers"])


def read_scene(slug):
    """Copy the .chill into the site, unpack what the page needs, return its manifest."""
    folder = (STAGED if slug in STAGED_IDS else STAGED_G20 if slug in STAGED_G20_IDS else SOURCE) / slug
    src = folder / f"{slug}.chill"
    dest = SCENES_DIR / f"{slug}.chill"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src.read_bytes())

    img = SCENES_DIR / "img" / slug
    (img / "stickers").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest) as z:
        manifest = json.loads(z.read("scene.json"))
        (img / "board.jpg").write_bytes(z.read(manifest["background"]))
        for s in manifest["stickers"]:
            (img / "stickers" / pathlib.Path(s["file"]).name).write_bytes(z.read(s["file"]))
    return manifest, dest.stat().st_size


def piece_html(slug, sticker, i, puzzle=True):
    """One sticker in the tray.

    In a puzzle it is a button carrying the position it belongs at: the home is the centre of
    the piece and the scale is its longest side as a fraction of the board's width, which is
    exactly what the square sticker file is letterboxed to — so the ghost is placed by centring
    that square on the home at that width, same as the app. In a free scene it is just the
    sticker, because there is nowhere in particular for it to go.
    """
    name = pathlib.Path(sticker["file"]).name
    alt = html.escape(sticker.get("accessibilityText", ""))
    img = (f'        <img src="scenes/img/{slug}/stickers/{name}" alt="{"" if puzzle else alt}" '
           f'loading="lazy" decoding="async">')
    if not puzzle:
        return f'      <div class="piece still">\n{img}\n      </div>'
    home = sticker["home"]
    return (
        f'      <button class="piece reveal" type="button" data-i="{i}"\n'
        f'              style="--x:{home["x"]};--y:{home["y"]};--s:{home["scale"]}"\n'
        f'              aria-label="Put this in place: {alt}">\n'
        f'{img}\n'
        f'      </button>'
    )


def ghost_html(slug, sticker, i):
    name = pathlib.Path(sticker["file"]).name
    return (
        f'      <img class="ghost" data-i="{i}" src="scenes/img/{slug}/stickers/{name}"\n'
        f'           style="--x:{sticker["home"]["x"]};--y:{sticker["home"]["y"]};'
        f'--s:{sticker["home"]["scale"]}" alt="" loading="lazy" decoding="async">'
    )


def scene_html(scene, manifest, size):
    slug = scene["slug"]
    stickers = manifest["stickers"]
    puzzle = is_puzzle(manifest)

    # The board's real pixel size, written onto the <img>. A closed scene has never loaded its
    # board, so without this the board is zero-height at the moment it opens and the page jumps
    # when a 300-500 KB JPEG lands on it.
    with Image.open(SITE / f"scenes/img/{slug}/board.jpg") as plate:
        bw, bh = plate.size

    # The authored order is the order the picture is built in, back to front. Keep it: it is
    # what makes the fill read as depth rather than as a shuffle.
    pieces = "\n".join(piece_html(slug, s, i, puzzle) for i, s in enumerate(stickers))
    ghosts = ("\n".join(ghost_html(slug, s, i) for i, s in enumerate(stickers))
              if puzzle else "")

    size_txt = f"{size / 1024 / 1024:.1f} MB" if size > 1024 * 1024 else f"{size // 1024} KB"
    # Scenes written before the completion line existed fall back to Peel's own.
    done = html.escape(manifest.get("completion", {}).get("en", "")
                       or "Everything is where it belongs.")

    tools = (
        f'    <div class="scene-tools">\n'
        f'      <button class="btn small fill" type="button">Fill it in</button>\n'
        f'      <button class="btn small ghost clear" type="button" hidden>Empty it</button>\n'
        f'      <span class="done" role="status" aria-live="polite" hidden>{done}</span>\n'
        f'    </div>\n'
    ) if puzzle else ""

    badge = (' <span class="chip paid">Needs the unlock</span>'
             if scene.get("paid") else "")

    # Where to find it in the app and what it costs, in place of the download buttons. Peel
    # fetches the scene from Chill's More scenes itself; see build_sheets.in_peel_foot.
    foot = in_peel_foot("scene", "Chill scenes", bool(scene.get("paid")))

    # Yow, 9 Nov 2026: "less words, more picture". The back-to-front building order stays in
    # the data (it documents how each scene was cut) but the page shows only what Peel adds to
    # the picture, its sound and light, which is the one thing a still board cannot show.
    sound = scene["blurb"][scene["blurb"].find("In Peel"):] if "In Peel" in scene["blurb"] else ""
    blurb = f'    <p class="scene-blurb">{sound}</p>\n' if sound else ""

    return f"""<section class="scene" id="{slug}" style="--c1:{scene['c1']};--c2:{scene['c2']}">
  <div class="sheet-head">
    <h3 class="sheet-title">{html.escape(manifest['name'])}{badge}</h3>
    <p class="sheet-sub">{scene['sub']}</p>
  </div>
  <div class="scene-body">
{tools}    <div class="board" aria-hidden="true">
      <img class="plate" src="scenes/img/{slug}/board.jpg" alt="" width="{bw}" height="{bh}" loading="lazy" decoding="async">
{ghosts}
    </div>
{blurb}    <div class="tray">
{pieces}
    </div>
  </div>
{foot}
</section>"""


def main():
    cards = []
    for scene in SCENES:
        manifest, size = read_scene(scene["slug"])
        cards.append(scene_html(scene, manifest, size))
        kind = "puzzle" if is_puzzle(manifest) else "free placement"
        print(f"{scene['slug']}: {len(manifest['stickers'])} stickers, {size // 1024} KB, {kind}")

    # The scenes rail sits between the note and the first scene. build_deck.py fills the markers,
    # so they have to be written here: this block is rewritten whole on every run, and a rail
    # put inside it by hand would be gone the next time a scene is added.
    body = (
        '<h2 id="scenes">Scenes</h2>\n'
        f'<p class="note">{SECTION_INTRO}</p>\n\n'
        '<!-- scenedeck:start -->\n<!-- scenedeck:end -->\n\n' + "\n\n".join(cards)
    )

    # scenes.html, not packs.html. The scenes moved to a page of their own on 6 Nov 2026:
    # packs.html was 395 KB of markup before the dayleaf pages were drawn, and three different
    # products on one scroll meant the newest one was always at the bottom.
    page = SITE / "scenes.html"
    src = page.read_text()
    if "<!-- scenes:start -->" not in src:
        raise SystemExit("scenes.html has no <!-- scenes:start --> marker")
    src = re.sub(
        r"<!-- scenes:start -->.*?<!-- scenes:end -->",
        lambda _: "<!-- scenes:start -->\n" + body + "\n<!-- scenes:end -->",
        src, flags=re.S,
    )
    # The hero chip counts them, so it cannot be left behind when a scene is added. It lives
    # on this page's own hero now; packs.html no longer mentions scenes at all.
    src = re.sub(
        r'(<span class="chip"><a href="#scenes">)\d+ scenes(</a></span>)',
        lambda m: f"{m.group(1)}{len(cards)} scenes{m.group(2)}",
        src,
    )

    page.write_text(src)
    # packs.html keeps a "N scenes" chip in its hero that links here; keep it on the real count.
    packs = SITE / "packs.html"
    packs.write_text(re.sub(
        r'(<span class="chip"><a href="scenes\.html">)\d+ scenes(</a></span>)',
        lambda m: f"{m.group(1)}{len(cards)} scenes{m.group(2)}",
        packs.read_text(),
    ))
    total = sum(c.count('class="piece') for c in cards)
    print(f"\nscenes.html: {len(cards)} scenes, {total} pieces"
          f"{'' if DOWNLOADS_LIVE else ', downloads held back'}")


if __name__ == "__main__":
    main()
