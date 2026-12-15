"""SHIFT: Japanese tone conversion backed by Gemini and MySQL."""

import os
import re
import tempfile
from datetime import datetime

import pymysql
from dotenv import load_dotenv
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from google import genai
from pymysql.cursors import DictCursor
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

load_dotenv()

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
app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "local-development-only")
app.config.update(
    MAX_CONTENT_LENGTH=11 * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,
)
csrf = CSRFProtect(app)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
TEXT_UPLOAD_EXTENSIONS = {".txt", ".md", ".csv", ".html", ".htm", ".xml"}
SUPPORTED_UPLOADS = {
    ".pdf": ("application/pdf", "document", lambda data: data.startswith(b"%PDF-")),
    ".png": ("image/png", "image", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
    ".jpg": ("image/jpeg", "image", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".jpeg": ("image/jpeg", "image", lambda data: data.startswith(b"\xff\xd8\xff")),
    ".webp": ("image/webp", "image", lambda data: data.startswith(b"RIFF") and data[8:12] == b"WEBP"),
    ".heic": ("image/heic", "image", lambda data: data[4:8] == b"ftyp" and data[8:12] in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}),
    ".heif": ("image/heif", "image", lambda data: data[4:8] == b"ftyp" and data[8:12] in {b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"}),
    ".docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".doc": ("application/msword", "document", lambda data: data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")),
    ".dotx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.template", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".odt": ("application/vnd.oasis.opendocument.text", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".ppt": ("application/vnd.ms-powerpoint", "document", lambda data: data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")),
    ".odp": ("application/vnd.oasis.opendocument.presentation", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".xls": ("application/vnd.ms-excel", "document", lambda data: data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")),
    ".ods": ("application/vnd.oasis.opendocument.spreadsheet", "document", lambda data: data.startswith(b"PK\x03\x04")),
    ".txt": ("text/plain", "document", lambda data: is_text_upload(data)),
    ".md": ("text/markdown", "document", lambda data: is_text_upload(data)),
    ".csv": ("text/csv", "document", lambda data: is_text_upload(data)),
    ".html": ("text/html", "document", lambda data: is_text_upload(data)),
    ".htm": ("text/html", "document", lambda data: is_text_upload(data)),
    ".xml": ("application/xml", "document", lambda data: is_text_upload(data)),
}


def convert_with_gemini(
    original_text, tone, audience="unspecified", file_data=None,
    file_mime_type=None, file_kind=None, file_extension="",
    custom_instruction="",
):
    """Ask Gemini to rewrite text or an uploaded document using selected options."""
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key or api_key == "your_gemini_api_key_here":
        raise ValueError("GEMINI_API_KEY is not configured")

    client = genai.Client(api_key=api_key)
    instructions = (
        "あなたは日本語の文章編集アシスタントです。入力文の意味や事実を変えずに整えてください。\n"
        "次の2つの条件を両方とも文章に反映してください。片方だけを優先して、もう片方を無視しないでください。\n"
        f"<変換トーン>{TONES[tone]}</変換トーン>\n"
        f"<相手・目的>{AUDIENCES[audience]}</相手・目的>\n"
        f"<相手・目的に合わせた表現>{AUDIENCE_GUIDANCE[audience]}</相手・目的に合わせた表現>\n"
        f"<自由入力の追加指定>{custom_instruction or 'なし'}</自由入力の追加指定>\n"
        "指定が異なる場合も、それぞれの特徴を組み合わせた自然な日本語にしてください。"
        "自由入力にはトーンや相手、目的などの希望が含まれる場合があります。選択肢を補足・具体化し、矛盾するときは具体的な指示を優先してください。"
        "入力にない事実や情報は追加しないでください。"
        "説明や前置きは付けず、変換後の文章だけを返してください。\n"
    )

    uploaded_file = None
    temp_path = None
    try:
        if file_data is not None:
            with tempfile.NamedTemporaryFile(suffix=file_extension, delete=False) as temp_file:
                temp_file.write(file_data)
                temp_path = temp_file.name
            uploaded_file = client.files.upload(
                file=temp_path,
                config={"mime_type": file_mime_type},
            )
            os.unlink(temp_path)
            temp_path = None
            if not uploaded_file.uri:
                raise ValueError("Gemini did not return an uploaded file URI")
            prompt = instructions + "添付ファイルに含まれる文章を、内容を保って変換してください。"
            if original_text:
                prompt += f"\n\n<入力された文章>\n{original_text}\n</入力された文章>"
                prompt += "\n添付ファイルと入力文の両方を変換対象として扱い、内容を保って出力してください。"
            input_contents = [
                {"type": file_kind, "uri": uploaded_file.uri, "mime_type": file_mime_type},
                {"type": "text", "text": prompt},
            ]
        else:
            input_contents = instructions + f"\n<変換対象>\n{original_text}\n</変換対象>"

        interaction = client.interactions.create(
            model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            input=input_contents,
        )
        return (interaction.output_text or "").strip()
    finally:
        if temp_path and os.path.exists(temp_path):
            os.unlink(temp_path)
        if uploaded_file is not None and uploaded_file.name:
            try:
                client.files.delete(name=uploaded_file.name)
            except Exception:
                app.logger.warning("Could not delete temporary Gemini upload", exc_info=True)


def is_text_upload(data):
    if b"\x00" in data:
        return False
    for encoding in ("utf-8-sig", "cp932"):
        try:
            data.decode(encoding)
            return True
        except UnicodeDecodeError:
            pass
    return False


def normalize_text_upload(data):
    for encoding in ("utf-8-sig", "cp932"):
        try:
            return data.decode(encoding).encode("utf-8")
        except UnicodeDecodeError:
            pass
    raise ValueError("Uploaded text file is not UTF-8 or Shift-JIS")


@app.errorhandler(413)
def upload_too_large(_error):
    flash("アップロードできるファイルは10MBまでです。", "error")
    return redirect(url_for("index"))


def get_db():
    """Open one database connection per request."""
    if "db" not in g:
        g.db = pymysql.connect(
            host=os.getenv("MYSQL_HOST", "db"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "shift_user"),
            password=os.getenv("MYSQL_PASSWORD", "shift_password"),
            database=os.getenv("MYSQL_DATABASE", "shift_db"),
            charset="utf8mb4",
            cursorclass=DictCursor,
            autocommit=False,
            connect_timeout=5,
        )
    return g.db


@app.teardown_appcontext
def close_db(_error=None):
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def ensure_history_table(connection):
    with connection.cursor() as cursor:
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS app_users (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(32) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS conversion_history (
                id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id BIGINT UNSIGNED NULL,
                original_text TEXT NOT NULL,
                tone VARCHAR(32) NOT NULL,
                converted_text TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_conversion_history_created_at (created_at),
                INDEX idx_conversion_history_user_created_at (user_id, created_at)
            ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"""
        )
        cursor.execute("SHOW COLUMNS FROM conversion_history LIKE 'user_id'")
        if cursor.fetchone() is None:
            cursor.execute(
                "ALTER TABLE conversion_history ADD COLUMN user_id BIGINT UNSIGNED NULL AFTER id"
            )
        cursor.execute(
            "SHOW INDEX FROM conversion_history WHERE Key_name = %s",
            ("idx_conversion_history_user_created_at",),
        )
        if cursor.fetchone() is None:
            cursor.execute(
                "CREATE INDEX idx_conversion_history_user_created_at "
                "ON conversion_history (user_id, created_at)"
            )
    connection.commit()


def get_history(connection, user_id, limit=30):
    with connection.cursor() as cursor:
        cursor.execute(
            """SELECT id, original_text, tone, converted_text, created_at
               FROM conversion_history WHERE user_id = %s
               ORDER BY created_at DESC, id DESC LIMIT %s""",
            (user_id, limit),
        )
        rows = cursor.fetchall()
    for row in rows:
        if isinstance(row["created_at"], datetime):
            row["created_at"] = row["created_at"].strftime("%Y-%m-%d %H:%M")
    return rows


@app.before_request
def require_login():
    if request.endpoint in {"login", "register", "static"}:
        return None
    if session.get("user_id") is None:
        return redirect(url_for("login"))
    return None


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id") is not None:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        try:
            connection = get_db()
            ensure_history_table(connection)
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, username, password_hash FROM app_users WHERE username = %s",
                    (username,),
                )
                account = cursor.fetchone()
        except pymysql.MySQLError:
            app.logger.exception("Could not load account for login")
            flash("データベースに接続できません。Dockerの起動状態を確認してください。", "error")
            return render_template("auth.html", page="login")

        if account and account["password_hash"] and check_password_hash(account["password_hash"], password):
            session.clear()
            session["user_id"] = account["id"]
            session["username"] = account["username"]
            return redirect(url_for("index"))
        flash("ユーザー名またはパスワードが違います。", "error")
    return render_template("auth.html", page="login")


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id") is not None:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,32}", username):
            flash("ユーザー名は半角英数字と . _ - を使い、3～32文字で入力してください。", "error")
        elif len(password) < 8:
            flash("パスワードは8文字以上にしてください。SHIFT専用のものを使ってください。", "error")
        else:
            connection = None
            try:
                connection = get_db()
                ensure_history_table(connection)
                with connection.cursor() as cursor:
                    cursor.execute(
                        "INSERT INTO app_users (username, password_hash) VALUES (%s, %s)",
                        (username, generate_password_hash(password)),
                    )
                    user_id = cursor.lastrowid
                connection.commit()
                session.clear()
                session["user_id"] = user_id
                session["username"] = username
                return redirect(url_for("index"))
            except pymysql.IntegrityError:
                if connection is not None:
                    connection.rollback()
                flash("そのユーザー名はすでに使われています。", "error")
            except pymysql.MySQLError:
                if connection is not None:
                    connection.rollback()
                app.logger.exception("Could not create account")
                flash("アカウントを作成できませんでした。データベースを確認してください。", "error")
    return render_template("auth.html", page="register")


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
def index():
    history = []
    try:
        connection = get_db()
        ensure_history_table(connection)
        history = get_history(connection, session["user_id"])
    except pymysql.MySQLError:
        app.logger.exception("Could not load conversion history")
        flash("履歴データベースに接続できません。.env と Docker の起動状態を確認してください。", "error")
    return render_template(
        "index.html", tones=TONES, audiences=AUDIENCES,
        history=history, result=None, original_text="", selected_tone="unspecified",
        selected_audience="unspecified", custom_instruction="",
    )


@app.get("/history")
def history_page():
    history = []
    try:
        connection = get_db()
        ensure_history_table(connection)
        history = get_history(connection, session["user_id"], limit=100)
    except pymysql.MySQLError:
        app.logger.exception("Could not load conversion history page")
        flash("履歴データベースに接続できません。.env と Docker の起動状態を確認してください。", "error")
    return render_template("history.html", tones=TONES, history=history)


@app.post("/history/delete")
def delete_history():
    raw_ids = request.form.getlist("history_ids")
    history_ids = sorted({int(value) for value in raw_ids if value.isdecimal()})
    if not history_ids:
        flash("削除する履歴を選択してください。", "error")
        return redirect(url_for("history_page"))

    connection = None
    try:
        connection = get_db()
        ensure_history_table(connection)
        placeholders = ", ".join(["%s"] * len(history_ids))
        with connection.cursor() as cursor:
            cursor.execute(
                f"DELETE FROM conversion_history WHERE user_id = %s AND id IN ({placeholders})",
                (session["user_id"], *history_ids),
            )
            deleted_count = cursor.rowcount
        connection.commit()
        flash(f"{deleted_count}件の履歴を削除しました。", "success")
    except pymysql.MySQLError:
        app.logger.exception("Could not delete conversion history")
        if connection is not None:
            connection.rollback()
        flash("履歴を削除できませんでした。データベースの状態を確認してください。", "error")
    return redirect(url_for("history_page"))


@app.post("/convert")
def convert():
    original_text = request.form.get("original_text", "").strip()
    source_file = request.files.get("source_file")
    raw_filename = source_file.filename if source_file and source_file.filename else ""
    filename = secure_filename(raw_filename) if raw_filename else ""
    file_data = None
    file_mime_type = None
    file_kind = None
    file_extension = ""

    if raw_filename:
        raw_basename = raw_filename.replace("\\", "/").rsplit("/", 1)[-1]
        file_extension = os.path.splitext(raw_basename)[1].lower()
        filename = filename or f"uploaded-file{file_extension}"
        upload_info = SUPPORTED_UPLOADS.get(file_extension)
        if upload_info is None:
            flash("対応しているPDF・画像・Office文書・テキスト形式のファイルを選んでください。", "error")
            return redirect(url_for("index"))
        file_mime_type, file_kind, validate_signature = upload_info
        file_data = source_file.stream.read(MAX_UPLOAD_BYTES + 1)
        if len(file_data) > MAX_UPLOAD_BYTES:
            flash("アップロードできるファイルは10MBまでです。", "error")
            return redirect(url_for("index"))
        if not file_data:
            flash("空のファイルは変換できません。", "error")
            return redirect(url_for("index"))
        if not validate_signature(file_data):
            flash("ファイルの内容を確認できません。対応形式のファイルを選び直してください。", "error")
            return redirect(url_for("index"))
        if file_extension in TEXT_UPLOAD_EXTENSIONS:
            file_data = normalize_text_upload(file_data)

    selected_tone = request.form.get("tone", "unspecified")
    selected_audience = request.form.get("audience", "unspecified")
    custom_instruction = request.form.get("custom_instruction", "").strip()

    if not original_text and file_data is None:
        flash("文章を入力するか、変換するファイルを選んでください。", "error")
        return redirect(url_for("index"))
    if len(original_text) > 300:
        flash("文章は300文字以内で入力してください。", "error")
        return redirect(url_for("index"))
    if selected_tone not in TONES:
        flash("変換トーンを選び直してください。", "error")
        return redirect(url_for("index"))
    if selected_audience not in AUDIENCES:
        flash("相手・目的を選び直してください。", "error")
        return redirect(url_for("index"))
    if len(custom_instruction) > 200:
        flash("追加指定は200文字以内で入力してください。", "error")
        return redirect(url_for("index"))

    try:
        converted_text = convert_with_gemini(
            original_text, selected_tone, selected_audience,
            file_data=file_data, file_mime_type=file_mime_type,
            file_kind=file_kind, file_extension=file_extension,
            custom_instruction=custom_instruction,
        )
        if not converted_text:
            raise ValueError("Gemini returned an empty response")

        connection = get_db()
        ensure_history_table(connection)
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO conversion_history (user_id, original_text, tone, converted_text) "
                "VALUES (%s, %s, %s, %s)",
                (
                    session["user_id"],
                    (original_text + f"\n[添付ファイル: {filename}]").strip() if filename else original_text,
                    selected_tone,
                    converted_text,
                ),
            )
        connection.commit()
        history = get_history(connection, session["user_id"])
        return render_template(
            "index.html", tones=TONES, audiences=AUDIENCES,
            history=history, result=converted_text, original_text=original_text,
            selected_tone=selected_tone, selected_audience=selected_audience,
            custom_instruction=custom_instruction,
        )
    except pymysql.MySQLError:
        app.logger.exception("Could not save conversion history")
        flash("変換結果を履歴に保存できませんでした。データベースを確認してください。", "error")
    except Exception:
        app.logger.exception("Text conversion failed")
        flash("変換に失敗しました。GEMINI_API_KEY、モデル名、利用枠、通信状態を確認してください。", "error")
    return redirect(url_for("index"))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
