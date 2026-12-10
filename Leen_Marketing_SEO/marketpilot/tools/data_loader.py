import pandas as pd
from pathlib import Path

SOURCE_COLUMNS = [
    "التاريخ", "الوقت (عمّان)", "اليوم", "النوع", "الكابشن (مختصر، بدون حسابات)", "الهاشتاغات",
    "المشاهدات", "الوصول", "الإعجابات", "التعليقات", "الحفظ", "المشاركات",
    "معدل التفاعل % (من الوصول)", "الرابط",
]
POST_COLUMNS = ["date", "time", "day", "type", "caption", "hashtags",
                "views", "reach", "likes", "comments", "saves", "shares",
                "eng_rate", "url"]
COUNT_COLUMNS = ["views", "reach", "likes", "comments", "saves", "shares"]
TEXT_COLUMNS = ["day", "type"]


def load_posts(path):
    """Read 6a_posts_last_6_months.csv and give the columns short English names."""
    csv_path = Path(path).expanduser()
    if not csv_path.is_file():
        raise FileNotFoundError(
            f"posts CSV not found: {csv_path}. Set MARKETPILOT_POSTS_CSV to the local "
            "6a_posts_last_6_months.csv path or pass params.posts_csv_path."
        )
    try:
        df = pd.read_csv(csv_path)
    except (pd.errors.EmptyDataError, UnicodeDecodeError) as e:
        raise ValueError(f"could not read posts CSV: {e}") from e
    if df.empty:
        raise ValueError("posts CSV must contain at least one data row")
    if list(df.columns) != SOURCE_COLUMNS:
        raise ValueError("posts CSV columns do not match the expected 6a_posts_last_6_months.csv schema and order")
    df.columns = POST_COLUMNS

    required_text = ["date", "time", *TEXT_COLUMNS]
    for column in required_text:
        if df[column].isna().any() or df[column].astype(str).str.strip().eq("").any():
            raise ValueError(f"posts CSV column '{column}' contains missing values")

    parsed_datetime = pd.to_datetime(df["date"].astype(str) + " " + df["time"].astype(str), errors="coerce")
    if parsed_datetime.isna().any():
        raise ValueError("posts CSV contains an invalid date or time")

    numeric_columns = [*COUNT_COLUMNS, "eng_rate"]
    for column in numeric_columns:
        converted = pd.to_numeric(df[column], errors="coerce")
        if converted.isna().any() or not converted.map(lambda value: pd.notna(value) and abs(value) != float("inf")).all():
            raise ValueError(f"posts CSV column '{column}' must contain finite numeric values")
        df[column] = converted
    for column in COUNT_COLUMNS:
        if (df[column] < 0).any() or (df[column] % 1 != 0).any():
            raise ValueError(f"posts CSV column '{column}' must contain non-negative whole numbers")
    if (df["eng_rate"] < 0).any() or (df["eng_rate"] > 100).any():
        raise ValueError("posts CSV column 'eng_rate' must be between 0 and 100")

    day_names = {0: "الاثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة", 5: "السبت", 6: "الأحد"}
    expected_days = parsed_datetime.dt.weekday.map(day_names)
    if not df["day"].astype(str).eq(expected_days).all():
        raise ValueError("posts CSV 'day' values do not match their dates")

    # Missing captions/hashtags are valid in the source export and count as empty text.
    for column in ["caption", "hashtags"]:
        df[column] = df[column].fillna("").astype(str)
    return df
