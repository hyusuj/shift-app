"""Shared application options and Japanese conversion choices."""

TONES = {
    "unspecified": "指定なし",
    "polite": "丁寧で自然な敬語",
    "casual": "親しみやすいカジュアルな口調",
    "business": "簡潔で失礼のないビジネス文書の表現",
    "concise": "意味を保った、簡潔で分かりやすい表現",
}

AUDIENCES = {
    "unspecified": "指定なし",
    "boss_teacher": "上司・先生",
    "friend": "友人",
    "client": "取引先",
    "job_hunting": "就職活動",
    "school": "学校生活",
    "business": "ビジネス",
}

AUDIENCE_GUIDANCE = {
    "unspecified": "相手や目的の指定はありません。",
    "boss_teacher": "敬意が伝わる表現にしてください。",
    "friend": "親しみやすく、相手との距離が近い表現にしてください。",
    "client": "礼儀と信頼感が伝わる表現にしてください。",
    "job_hunting": "就職活動に合う前向きで礼儀正しい表現にしてください。",
    "school": "学校生活で伝わりやすい表現にしてください。",
    "business": "仕事の目的や要点が伝わる表現にしてください。",
}

MAX_TEXT_LENGTH = 300
MAX_INSTRUCTION_LENGTH = 200
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_REQUEST_BYTES = 11 * 1024 * 1024
HISTORY_PAGE_SIZE = 30
HISTORY_SCREEN_SIZE = 100
