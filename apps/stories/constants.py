DEFAULT_PREVIEW_TITLE = "Towncrier — Living Digital Archive of Real History"
DEFAULT_PREVIEW_DESCRIPTION = (
    "Real events, people and places turned into stories you step inside. "
    "Less reading. More feeling. Starting in Nigeria, heading everywhere."
)
DEFAULT_PREVIEW_IMAGE_PATH = "/og-preview.jpg"

_GROUNDNUT_PYRAMIDS = {
    "title": "The Groundnut Pyramids of Kano — Towncrier",
    "description": "When towering pyramids of 100,000+ sacks of groundnuts rose like monuments across Northern Nigeria.",
    "image": "/images/stories/kano-groundnut-pyramids.jpg",
}

STATIC_STORY_META = {
    "night-nigeria-became-independent": {
        "title": "The Night Nigeria Became Independent (1960) — Towncrier",
        "description": (
            "Step inside Lagos Racecourse at midnight on October 1, 1960 "
            "as the green-white-green flag rose for the first time."
        ),
        "image": "/images/independence/lagos-celebrates-1960.jpg",
    },
    "festac-77": {
        "title": "FESTAC ’77: When the Black World Came Home to Lagos — Towncrier",
        "description": (
            "For 29 days in 1977, 16,000 artists from 59 nations turned Lagos "
            "into the capital of the Black and African world."
        ),
        "image": "/images/festac/festac-durbar-hero.jpg",
    },
    "aba-womens-war": {
        "title": "The Aba Women’s War of 1929 — Towncrier",
        "description": (
            "How tens of thousands of Igbo, Ibibio, and Opobo women organized "
            "one of the fiercest anti-colonial uprisings in African history."
        ),
        "image": "/images/aba/aba-women-procession.jpg",
    },
    "how-nollywood-began": {
        "title": "How Nollywood Began with a Stack of Blank VHS Tapes (1992) — Towncrier",
        "description": (
            "The true story of Living in Bondage, Okechukwu Ogunjiofor, "
            "and the birth of a global film revolution in Lagos."
        ),
        "image": "/images/nollywood/living-in-bondage-vhs.jpg",
    },
    "story-of-lagos": {
        "title": "The Story of Lagos: From Lagoon Island to Megacity — Towncrier",
        "description": (
            "Five centuries of Eko — from Awori fishermen and Oba’s palaces "
            "to bridges, yellow danfos, and 20 million dreamers."
        ),
        "image": "/images/lagos/lagos-danfo-bus.jpg",
    },
    "mansa-musa-pilgrimage": {
        "title": "Mansa Musa’s 1324 Pilgrimage of Gold — Towncrier",
        "description": (
            "How the Emperor of Mali crossed the Sahara with 60,000 people "
            "and enough gold to shake the Mediterranean economy for a decade."
        ),
        "image": "/images/stories/mansa-caravan.jpg",
    },
    "dancing-plague-1518": {
        "title": "The Dancing Plague of 1518 — Towncrier",
        "description": "In July 1518, hundreds of citizens in Strasbourg began dancing uncontrollably in the streets for weeks.",
        "image": "/images/stories/dancing-plague-1518.jpg",
    },
    "great-emu-war": {
        "title": "The Great Emu War of 1932 — Towncrier",
        "description": (
            "When Australia deployed Royal Australian Artillery soldiers armed with "
            "Lewis machine guns against 20,000 flightless birds—and lost."
        ),
        "image": "/images/stories/emu-desert-flock.jpg",
    },
    "groundnut-pyramids": _GROUNDNUT_PYRAMIDS,
    "kano-groundnut-pyramids": _GROUNDNUT_PYRAMIDS,
    "nigeria-switched-right-1972": {
        "title": "The Morning Nigeria Switched to the Right Side of the Road (1972) — Towncrier",
        "description": (
            "At 6:00 AM on April 2, 1972, an entire nation moved every steering wheel, "
            "bus stop, and highway lane from left to right."
        ),
        "image": "/images/stories/keep-right-poster.jpg",
    },
}

SITEMAP_LASTMOD = "2025-05-01"

SITEMAP_STATIC_ROUTES = [
    {"path": "/", "changefreq": "daily", "priority": "1.0"},
    {"path": "/studio", "changefreq": "weekly", "priority": "0.9"},
    {"path": "/request", "changefreq": "weekly", "priority": "0.8"},
    {"path": "/support", "changefreq": "monthly", "priority": "0.8"},
    {"path": "/brand", "changefreq": "monthly", "priority": "0.7"},
    {"path": "/privacy", "changefreq": "monthly", "priority": "0.5"},
    {"path": "/terms", "changefreq": "monthly", "priority": "0.5"},
    {"path": "/refund-policy", "changefreq": "monthly", "priority": "0.5"},
]

SITEMAP_DEFAULT_STORY_SLUGS = [
    "night-nigeria-became-independent",
    "festac-77",
    "aba-womens-war",
    "how-nollywood-began",
    "story-of-lagos",
    "mansa-musa-pilgrimage",
    "dancing-plague-1518",
    "great-emu-war",
    "kano-groundnut-pyramids",
    "nigeria-switched-right-1972",
]

STORY_ARCHETYPES = (
    "geography_nature",
    "biography_pioneer",
    "movement_revolution",
    "cultural_renaissance",
    "ancient_empire",
    "civic_epoch",
    "sports_epic",
    "bizarre_spectacle",
)
DEFAULT_ARCHETYPE = "biography_pioneer"

ARCHETYPE_ACCENTS = {
    "geography_nature": "sun",
    "cultural_renaissance": "sun",
    "movement_revolution": "tomato",
    "sports_epic": "volt",
    "bizarre_spectacle": "lilac",
}
DEFAULT_ACCENT = "crier"

ARCHETYPE_SOUNDSCAPES = {
    "geography_nature": "river-bend",
    "cultural_renaissance": "festival",
    "ancient_empire": "ancient-temple",
    "movement_revolution": "epic-march",
    "sports_epic": "drum-circle",
    "bizarre_spectacle": "projector",
    "civic_epoch": "library-archive",
    "biography_pioneer": "acoustic-echo",
}
SOLEMN_SOUNDSCAPE = "solemn"

ARCHETYPE_CATEGORIES = {
    "cultural_renaissance": ["Culture", "Events", "History"],
    "bizarre_spectacle": ["Weird", "History"],
}
DEFAULT_CATEGORIES = ["History", "People", "Events"]

STORY_THEME = {
    "bg": "#0a0d16",
    "fg": "#f1f2f4",
    "accent": "#9db4f0",
    "muted": "#737c90",
    "surface": "#141a2a",
    "onAccent": "#0a0d16",
}

# Only a literal multi-stop trek gets a route map.
EXPEDITION_PATTERN = (
    r"expedition|pilgrimage|migration|caravan|trek|route from|journey to|traveled from|travelled from"
    r"|across the sahara|voyage"
)

PHOTO_MIME_TYPES = ("image/jpeg", "image/png", "image/webp")
PHOTO_FILE_TYPES = ("jpg", "jpeg", "png", "webp")
OPENVERSE_LICENSE_NAMES = {"cc0": "CC0 1.0", "pdm": "Public Domain Mark"}
EUROPEANA_LICENSE_NAMES = {
    "http://creativecommons.org/publicdomain/zero/1.0/": "CC0 1.0",
    "http://creativecommons.org/publicdomain/mark/1.0/": "Public Domain Mark",
}
UNSPLASH_LICENSE = "Unsplash License"
UNSPLASH_LICENSE_URL = "https://unsplash.com/license"
COMMONS_FILE_URL = "https://commons.wikimedia.org/wiki/File:"
WIKIMEDIA_COMMONS_PATH = "/wikipedia/commons/"

# What the public sees of a story announced as coming soon: a card and a "still digging" page, never the text.
COMING_SOON_TEASER_FIELDS = (
    "slug",
    "title",
    "hook",
    "summary",
    "period",
    "year",
    "categories",
    "region",
    "image",
    "imageAlt",
    "status",
    "readMinutes",
    "formats",
    "theme",
    "soundscape",
    "chapters",
    "isEditorial",
    "isUserStory",
    "authorName",
    "authorAvatar",
)

# The "status" the frontend reads inside a story. In-research is what its coming-soon page is called.
STORY_STATUS_LABELS = {"draft": "draft", "coming-soon": "in-research", "published": "published"}

MB = 1024 * 1024
# What an admin may upload as story media: folder, extension and largest size per content type.
MEDIA_UPLOAD_TYPES = {
    "image/jpeg": ("images", "jpg", 5 * MB),
    "image/png": ("images", "png", 5 * MB),
    "image/webp": ("images", "webp", 5 * MB),
    "video/mp4": ("videos", "mp4", 25 * MB),
}
# Upload names are never reused, so a file can be cached for good.
MEDIA_UPLOAD_CACHE_CONTROL = "public, max-age=31536000, immutable"
