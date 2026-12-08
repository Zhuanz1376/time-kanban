"""把 App 名归到四个分类。用户手动指定的分类优先于内置规则。"""

CATEGORY_ORDER = ("work", "study", "entertainment", "other")

CATEGORY_META = {
    "work": {"label": "工作", "color": "#2f5bd0"},
    "study": {"label": "学习", "color": "#0e8a74"},
    "entertainment": {"label": "娱乐", "color": "#c47a14"},
    "other": {"label": "其他", "color": "#7c7590"},
    "unknown": {"label": "未知", "color": "#8d8a82"},
}

# 过短的名字只允许整词相等，避免 "code" 命中 Encoder、"mail" 命中 Blackmail。
EXACT_ONLY = {"code", "mail", "tv", "word", "vlc", "iina", "warp", "zoom", "anki"}

RULES = (
    (
        "work",
        (
            "cursor",
            "visual studio code",
            "code",
            "terminal",
            "iterm",
            "warp",
            "slack",
            "zoom",
            "xcode",
            "microsoft word",
            "excel",
            "powerpoint",
            "keynote",
            "pages",
            "numbers",
            "notion",
            "figma",
            "pycharm",
            "intellij",
            "webstorm",
            "goland",
            "datagrip",
            "android studio",
            "outlook",
            "microsoft teams",
            "飞书",
            "钉钉",
            "dingtalk",
            "wecom",
            "企业微信",
            "sublime text",
            "github desktop",
            "obsidian",
            "tableplus",
            "linear",
            "mail",
            "gmail",
        ),
    ),
    (
        "study",
        (
            "books",
            "kindle",
            "anki",
            "duolingo",
            "goodnotes",
            "notability",
            "欧路词典",
            "有道词典",
        ),
    ),
    (
        "entertainment",
        (
            "music",
            "spotify",
            "steam",
            "photos",
            "iina",
            "vlc",
            "netflix",
            "网易云音乐",
            "qq音乐",
            "discord",
            "quicktime",
            "tv",
        ),
    ),
)


def _matches(app_name, needle):
    folded = app_name.casefold()
    token = needle.casefold()
    if token in EXACT_ONLY or len(token) < 4:
        return folded == token
    return token in folded


def default_category(app_name):
    for category, needles in RULES:
        for needle in needles:
            if _matches(app_name, needle):
                return category
    return "other"


def resolve_category(app_name, override, known=None):
    allowed = CATEGORY_META if known is None else known
    if override in allowed:
        return override
    return default_category(app_name)


def resolve_site_category(override, known=None):
    """站点先保持未知。只有已经保存的人工或模型分类才覆盖，不在这里猜测。"""
    allowed = CATEGORY_META if known is None else known
    if override in allowed and override != "unknown":
        return override
    return "unknown"
