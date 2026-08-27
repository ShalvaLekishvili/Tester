KOKORO_LANGUAGES = {
    "a": {"id": "en-US", "name": "American English", "flag": "🇺🇸"},
    "b": {"id": "en-GB", "name": "British English", "flag": "🇬🇧"},
    "e": {"id": "es-ES", "name": "Spanish", "flag": "🇪🇸"},
    "f": {"id": "fr-FR", "name": "French", "flag": "🇫🇷"},
    "h": {"id": "hi-IN", "name": "Hindi", "flag": "🇮🇳"},
    "i": {"id": "it-IT", "name": "Italian", "flag": "🇮🇹"},
    "j": {"id": "ja-JP", "name": "Japanese", "flag": "🇯🇵"},
    "p": {"id": "pt-BR", "name": "Brazilian Portuguese", "flag": "🇧🇷"},
    "z": {"id": "zh-CN", "name": "Mandarin Chinese", "flag": "🇨🇳"},
}

KOKORO_VOICES = {
    "a": [
        "af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica",
        "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
        "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam",
        "am_michael", "am_onyx", "am_puck", "am_santa",
    ],
    "b": [
        "bf_alice", "bf_emma", "bf_isabella", "bf_lily",
        "bm_daniel", "bm_fable", "bm_george", "bm_lewis",
    ],
    "e": ["ef_dora", "em_alex", "em_santa"],
    "f": ["ff_siwis"],
    "h": ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"],
    "i": ["if_sara", "im_nicola"],
    "j": ["jf_alpha", "jf_gongitsune", "jf_nezumi", "jf_tebukuro", "jm_kumo"],
    "p": ["pf_dora", "pm_alex", "pm_santa"],
    "z": [
        "zf_xiaobei", "zf_xiaoni", "zf_xiaoxiao", "zf_xiaoyi",
        "zm_yunjian", "zm_yunxi", "zm_yunxia", "zm_yunyang",
    ],
}

VOICE_TO_LANG = {
    voice: lang
    for lang, voices in KOKORO_VOICES.items()
    for voice in voices
}

VOICE_LABELS = {
    "af_heart": "Heart — Female · Natural",
    "af_bella": "Bella — Female · Expressive",
    "af_nicole": "Nicole — Female · Clear",
    "am_michael": "Michael — Male · Natural",
    "am_adam": "Adam — Male · Deep",
    "bf_emma": "Emma — Female · British",
    "bm_daniel": "Daniel — Male · British",
    "ff_siwis": "Siwis — Female · French",
}

GEORGIAN_LANGUAGE = {
    "id": "ka-GE",
    "name": "ქართული — Georgian",
    "flag": "🇬🇪",
}

# These are Local Voice Studio presets, not pretrained named speakers.
# Each preset maps to OmniVoice's documented voice-design `instruct` string.
GEORGIAN_PRESETS = {
    "ka_male_professional": {
        "label": "Giorgi — Male · Professional",
        "gender": "male",
        "style": "professional",
        # OmniVoice only accepts documented categorical attributes.
        "instruct": "male, middle-aged, moderate pitch",
    },
    "ka_male_narrator": {
        "label": "Dato — Male · Deep Narrator",
        "gender": "male",
        "style": "narrator",
        "instruct": "male, middle-aged, low pitch",
    },
    "ka_male_friendly": {
        "label": "Luka — Male · Friendly",
        "gender": "male",
        "style": "friendly",
        "instruct": "male, young adult, moderate pitch",
    },
    "ka_female_professional": {
        "label": "Nino — Female · Professional",
        "gender": "female",
        "style": "professional",
        "instruct": "female, middle-aged, moderate pitch",
    },
    "ka_female_warm": {
        "label": "Mariam — Female · Warm",
        "gender": "female",
        "style": "warm",
        "instruct": "female, young adult, moderate pitch",
    },
    "ka_female_educational": {
        "label": "Ana — Female · Educational",
        "gender": "female",
        "style": "educational",
        "instruct": "female, middle-aged, low pitch",
    },
}

# Exact English Voice Design vocabulary accepted by current OmniVoice.
OMNIVOICE_INSTRUCT_CATEGORIES = {
    "gender": {"male", "female"},
    "age": {"child", "teenager", "young adult", "middle-aged", "elderly"},
    "pitch": {"very low pitch", "low pitch", "moderate pitch", "high pitch", "very high pitch"},
    "style": {"whisper"},
    "accent": {
        "american accent", "australian accent", "british accent", "canadian accent",
        "chinese accent", "indian accent", "japanese accent", "korean accent",
        "portuguese accent", "russian accent",
    },
}

OMNIVOICE_ALLOWED_INSTRUCT = {
    item
    for values in OMNIVOICE_INSTRUCT_CATEGORIES.values()
    for item in values
}


def validate_omnivoice_instruct(value: str) -> tuple[str, list[str]]:
    """Normalize and validate an English OmniVoice Voice Design instruction."""
    items = [part.strip().lower() for part in value.split(",") if part.strip()]
    if not items:
        return "", []

    errors = []
    seen_categories = {}
    for item in items:
        if item not in OMNIVOICE_ALLOWED_INSTRUCT:
            errors.append(f"Unsupported OmniVoice attribute: {item!r}")
            continue
        category = next(
            name for name, values in OMNIVOICE_INSTRUCT_CATEGORIES.items() if item in values
        )
        if category in seen_categories:
            errors.append(
                f"Only one {category} attribute is allowed: "
                f"{seen_categories[category]!r} and {item!r}"
            )
        else:
            seen_categories[category] = item

    return ", ".join(items), errors


PIPER_GEORGIAN_VOICE = {
    "id": "ka_GE-natia-medium",
    "label": "Natia — Female · Lightweight",
    "gender": "female",
}
