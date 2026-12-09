"""Stand-in for the dbt_utils macros used in models, for sqlfluff's jinja templater only.

sqlfluff renders models without dbt (fast, no database), so package macros are unknown
to it. Each function returns SQL shaped like the real macro output, so the rendered
model parses. dbt itself always uses the real package (transform/dbt_packages).
"""


def generate_surrogate_key(field_list: list[str]) -> str:
    """Same shape as dbt_utils: md5 of the fields cast to text and joined with '-'."""
    fields = ", ".join(f"coalesce(cast({field} as varchar), '')" for field in field_list)
    return f"md5(concat_ws('-', {fields}))"
