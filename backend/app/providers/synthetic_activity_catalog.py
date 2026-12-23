"""Authored fictional fixtures, independent of destination and map providers."""

from dataclasses import dataclass

from app.schemas.trips import Interest


@dataclass(frozen=True, slots=True)
class SyntheticActivity:
    key: str
    label: str
    interest: Interest
    duration_minutes: int


# Interleave interests for diversity within each priority tier. Keys are explicit
# identities, not row positions: preserve them when editing or adding fixtures.
SYNTHETIC_ACTIVITIES = (
    SyntheticActivity("copperbake", "Copper Finch Bakehouse", "food", 45),
    SyntheticActivity("amberarch", "Amber Ribbon Arch", "sightseeing", 45),
    SyntheticActivity("pinemarsh", "Pineglass Marsh Boardwalk", "outdoors", 75),
    SyntheticActivity("violetroom", "Violet Lantern Listening Room", "nightlife", 90),
    SyntheticActivity("paperstall", "Paper Kite Market", "shopping", 60),
    SyntheticActivity("loomhouse", "Cloudloom Textile Hall", "culture", 75),
    SyntheticActivity("brassclimb", "Brass Sparrow Climbing Hall", "adventure", 90),
    SyntheticActivity("mossgarden", "Mossbell Quiet Garden", "relaxation", 45),
    SyntheticActivity("pearnook", "Pearwheel Tasting Nook", "food", 60),
    SyntheticActivity("opalsteps", "Opal Compass Steps", "sightseeing", 45),
    SyntheticActivity("reedsloop", "Reedwhistle Meadow Loop", "outdoors", 90),
    SyntheticActivity("inkstage", "Inkberry Cabaret Stage", "nightlife", 90),
    SyntheticActivity("beadbazaar", "Bright Bead Bazaar", "shopping", 60),
    SyntheticActivity("clockward", "Clockward Miniature Museum", "culture", 60),
    SyntheticActivity("ravenrope", "Raven Ribbon Rope Course", "adventure", 120),
    SyntheticActivity("willowrest", "Willow Hush Courtyard", "relaxation", 45),
    SyntheticActivity("kettleyard", "Kettlebeam Tea Yard", "food", 45),
    SyntheticActivity("tinlookout", "Tinsail Lookout", "sightseeing", 60),
    SyntheticActivity("fernhollow", "Fernhook Hollow Trail", "outdoors", 120),
    SyntheticActivity("cinderjazz", "Cinder Wren Jazz Room", "nightlife", 75),
    SyntheticActivity("velvetlane", "Velvet Button Lane", "shopping", 60),
    SyntheticActivity("glazevault", "Glazefox Ceramic Vault", "culture", 60),
    SyntheticActivity("windsprint", "Windspool Obstacle Track", "adventure", 90),
    SyntheticActivity("linenbloom", "Linen Bloom Conservatory", "relaxation", 60),
    SyntheticActivity("plumtable", "Plum Lantern Lunch Counter", "food", 60),
    SyntheticActivity("silverspan", "Silver Acorn Footbridge", "sightseeing", 45),
    SyntheticActivity("starlingloop", "Starling Reed Pond Trail", "outdoors", 75),
    SyntheticActivity("plutostage", "Pluto Pocket Comedy Stage", "nightlife", 90),
    SyntheticActivity("tinselarcade", "Tinsel Fern Craft Arcade", "shopping", 60),
    SyntheticActivity("quillarchive", "Quillspire Print Archive", "culture", 60),
    SyntheticActivity("thistleazer", "Thistle Maze Challenge", "adventure", 75),
    SyntheticActivity("silentsill", "Silent Sill Reading Loft", "relaxation", 60),
    SyntheticActivity("honeyspoon", "Honeyspoon Noodle Counter", "food", 60),
    SyntheticActivity("marblepine", "Marble Pine Gate", "sightseeing", 45),
    SyntheticActivity("hazelcrest", "Hazelcrest Ridge Path", "outdoors", 120),
    SyntheticActivity("pulsecellar", "Pulse Thimble Music Cellar", "nightlife", 90),
    SyntheticActivity("bramblebook", "Bramble Parcel Book Exchange", "shopping", 60),
    SyntheticActivity("glassleaf", "Glassleaf Story Gallery", "culture", 75),
    SyntheticActivity(
        "capstonewall", "Capstone Finch Bouldering Yard", "adventure", 90
    ),
    SyntheticActivity("softcedar", "Soft Cedar Rest Pavilion", "relaxation", 45),
    SyntheticActivity("sablelunch", "Sable Skillet Workshop", "food", 90),
    SyntheticActivity("sunthread", "Sunthread Mosaic Walk", "sightseeing", 60),
    SyntheticActivity("mistorchard", "Mistorchard Nature Path", "outdoors", 75),
    SyntheticActivity("tamarindmic", "Tamarind Microphone Club", "nightlife", 90),
    SyntheticActivity("ravencart", "Raven Cart Design Market", "shopping", 60),
    SyntheticActivity("saffronink", "Saffron Ink Illustration Hall", "culture", 75),
    SyntheticActivity("stonecoil", "Stonecoil Orienteering Course", "adventure", 120),
    SyntheticActivity("cloudniche", "Cloud Niche Reflecting Court", "relaxation", 45),
    SyntheticActivity("sugarthimble", "Sugar Thimble Dessert Studio", "food", 60),
    SyntheticActivity("moonobelisk", "Moonseed Obelisk Plaza", "sightseeing", 45),
    SyntheticActivity("aldershade", "Aldershade Bird Hide", "outdoors", 60),
    SyntheticActivity("indigogig", "Indigo Plover Performance Loft", "nightlife", 90),
    SyntheticActivity("walnutstamp", "Walnut Stamp Stationers", "shopping", 45),
    SyntheticActivity("minnowpress", "Minnow Press Lettering Museum", "culture", 60),
    SyntheticActivity("sparrowzip", "Sparrow Spindle Zip Course", "adventure", 90),
    SyntheticActivity("echopool", "Echo Paper Meditation Garden", "relaxation", 45),
)
